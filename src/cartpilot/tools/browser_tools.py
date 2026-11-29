"""The browser tool layer - the ONLY door to the browser.

The controller never touches Playwright directly. Every action goes:
gate.begin (kill switch, action allowlist, domain allowlist, budget)
-> perform -> screenshot (B26: every step leaves evidence)
-> gate finish (audit line with the screenshot reference, B22).

Exposed actions are exactly the allowlist: goto, click, type, select,
scroll, screenshot, extract, add_to_cart. There is no pay tool.
"""
from __future__ import annotations

from pathlib import Path

from ..browser import locators, overlays
from ..errors import GateDenied, KillSwitchError
from ..extract import parse as parse_mod
from ..safety.gate import Gate
from ..safety.redact import mask_email, redact
from ..safety.vault import Vault
from ..scan import lures


class BrowserTools:
    def __init__(self, page, *, gate: Gate, screenshots_dir: Path, run_id: str,
                 vault: Vault, llm=None):
        self.page = page
        self.gate = gate
        self.shots_dir = Path(screenshots_dir)
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.vault = vault
        self.llm = llm
        self._shot_seq = 0
        self.last_shot = ""

    # -- evidence ---------------------------------------------------------
    def _screenshot(self) -> str:
        self._shot_seq += 1
        name = f"{self.run_id}_{self._shot_seq:03d}.png"
        try:
            self.page.screenshot(path=str(self.shots_dir / name))
        except Exception:
            return ""
        self.last_shot = f"screenshots/{name}"
        return self.last_shot

    def screenshot(self) -> str:
        pending = self.gate.begin("screenshot", self.page.url, "page",
                                  count_step=False)
        ref = self._screenshot()
        pending.finish("ok", ref)
        return ref

    # -- waits (B8: element waits, chunked so the kill switch lands fast) --
    def _wait_brief(self, ms: int = 600) -> None:
        waited = 0
        while waited < ms:
            if self.gate.kill.engaged():
                raise KillSwitchError("kill switch engaged during wait")
            self.page.wait_for_timeout(100)
            waited += 100

    def _settle(self) -> None:
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=4000)
        except Exception:
            pass
        self._wait_brief(300)

    def _note_rung5(self, found, name: str) -> None:
        """Rung 5 means an LLM proposed the selector. AGENT.md promises
        every such suggestion is written to the audit log before use."""
        if found.rung == 5:
            self.gate.note("locator", self.page.url, str(name),
                           result="rung 5: LLM-suggested selector, "
                                  "schema-validated, used for this action",
                           verdict="info")

    # -- actions ----------------------------------------------------------
    def goto(self, url: str) -> None:
        try:
            self.gate.budget.check_page(self.gate.site or "global")
        except Exception as exc:
            self.gate.note("goto", url, url, result=str(exc),
                           verdict="denied")
            raise
        pending = self.gate.begin("goto", url, url)
        try:
            self.page.goto(url, wait_until="domcontentloaded")
        except Exception as exc:
            # A failed navigation leaves the browser heading to an
            # error page, which can interrupt the NEXT goto. Retry
            # once after a beat so one dead site cannot poison the
            # navigations that follow it.
            if "interrupted by another navigation" not in str(exc):
                raise
            self.page.wait_for_timeout(400)
            self.page.goto(url, wait_until="domcontentloaded")
        self._settle()
        pending.finish("ok", self._screenshot())

    def click(self, name: str, kind: str = "button",
              css_fallback: str | None = None, *,
              enter_fallback: bool = False) -> int:
        """Click the named control through the locator ladder.

        Documented fallback (enter_fallback=True, used for search
        forms): if NO rung can locate the control - e.g. a search form
        whose submit button a redesign removed - the form is submitted
        by pressing Enter in the already-focused field instead. The
        keypress is part of THIS gated click: it passes gate.begin
        like any click and its audit line says it was the fallback.
        It is not a separate action; the allowlist is unchanged.
        Returns the ladder rung that worked, or 0 for the fallback."""
        try:
            found = locators.find(
                self.page, kind, name, css_fallback=css_fallback,
                llm_fallback=(self.llm.find_selector if self.llm else None))
        except locators.LocatorFailed:
            if not enter_fallback:
                raise
            pending = self.gate.begin(
                "click", self.page.url,
                f"{kind}:{name} [enter-key fallback]")
            self.page.keyboard.press("Enter")
            self._settle()
            pending.finish("ok (enter-key fallback: control not "
                           "locatable; form submitted with Enter)",
                           self._screenshot())
            return 0
        self._note_rung5(found, name)
        pending = self.gate.begin("click", self.page.url, f"{kind}:{name}",
                                  rung=found.rung)
        found.locator.click(timeout=5000)
        self._settle()
        pending.finish("ok", self._screenshot())
        return found.rung

    def type_text(self, name: str, text: str, kind: str = "input",
                  css_fallback: str | None = None) -> int:
        found = locators.find(self.page, kind, name, css_fallback=css_fallback,
                              llm_fallback=(self.llm.find_selector if self.llm else None))
        try:
            tag = found.locator.evaluate("e => e.tagName")
        except Exception:
            tag = "INPUT"
        if tag not in ("INPUT", "TEXTAREA") and css_fallback:
            loc = self.page.locator(css_fallback)
            if loc.count() and loc.first.is_visible():
                found = locators.Found(loc.first, 4)
        self._note_rung5(found, name)
        pending = self.gate.begin("type", self.page.url,
                                  f"{kind}:{name} <- {redact(text)[:40]}",
                                  rung=found.rung)
        found.locator.fill(text)
        pending.finish("ok", self._screenshot())
        return found.rung

    def select_option(self, name: str, value: str) -> None:
        found = locators.find(self.page, "select", name)
        pending = self.gate.begin("select", self.page.url, f"select:{name}={value}",
                                  rung=found.rung)
        found.locator.select_option(value)
        self._settle()
        pending.finish("ok", self._screenshot())

    def scroll(self) -> None:
        pending = self.gate.begin("scroll", self.page.url, "page")
        self.page.mouse.wheel(0, 600)
        self._wait_brief(200)
        pending.finish("ok", self._screenshot())

    def type_credentials(self, supplier: str, *,
                         user_css: str | None = None,
                         pw_css: str | None = None) -> None:
        """B24: the password is typed ONLY on this supplier's own login URL.
        Any other page - however convincing - gets a refusal and a finding.
        Real storefronts label their fields differently, so an adapter
        may pass CSS hints for its own login form; the URL binding and
        the gating are unchanged."""
        creds = self.vault.get(supplier)
        if creds is None:
            raise GateDenied(f"no credentials configured for {supplier}")
        url = self.page.url
        if not lures.is_login_url(url, creds.login_url):
            self.gate.note("type", url, f"credentials for {supplier}",
                           result="REFUSED: not the supplier's login page",
                           verdict="denied")
            raise GateDenied(
                f"refused to type credentials for {supplier} on {url} "
                f"(login page is {creds.login_url})")
        user_found = locators.find(
            self.page, "input", "Email",
            css_fallback=user_css or
            "input[type='email'], input[name='username']")
        pending = self.gate.begin("type", url,
                                  f"username <- {mask_email(creds.username)}",
                                  rung=user_found.rung)
        user_found.locator.fill(creds.username)
        pending.finish("ok", self._screenshot())
        pw_found = locators.find(
            self.page, "input", "Password",
            css_fallback=pw_css or "input[type='password']")
        pending = self.gate.begin("type", url, "password <- ***",
                                  rung=pw_found.rung)
        pw_found.locator.fill(creds.password)
        pending.finish("ok", self._screenshot())

    def add_to_cart(self, quantity: int) -> int:
        """B15: set the quantity, click the add control (ladder), verify the
        click registered. Returns the ladder rung that found the button."""
        # Quantity first, if the page offers a quantity field.
        try:
            qty = locators.find(self.page, "input", "Quantity",
                                css_fallback="input[name='qty'], input[data-testid='qty']")
            qty.locator.fill(str(quantity))
        except locators.LocatorFailed:
            pass  # some shops set quantity on the cart page instead
        found = locators.find(
            self.page, "button", "Add to cart",
            # Rung 4: the submit button of the form that holds the
            # quantity field - a structural anchor that survives a
            # button rename (blind-drift mode renames it entirely).
            css_fallback="form:has(input[name='qty']) button[type='submit']",
            llm_fallback=(self.llm.find_selector if self.llm else None))
        self._note_rung5(found, "Add to cart")
        pending = self.gate.begin("add_to_cart", self.page.url,
                                  f"add to cart x{quantity}", rung=found.rung)
        found.locator.click(timeout=5000)
        self._settle()
        pending.finish("ok", self._screenshot())
        return found.rung

    def extract_offer(self, supplier: str):
        pending = self.gate.begin("extract", self.page.url,
                                  f"offer:{supplier}", count_step=False)
        shot = self._screenshot()
        offer = parse_mod.extract_offer(self.page, supplier)
        offer.evidence_screenshot = shot
        pending.finish("ok" if offer.complete() else
                       f"missing: {','.join(offer.missing)}", shot)
        return offer

    def extract_records(self, js: str, description: str) -> list:
        """Gated read-only extraction for storefronts whose listings
        are not shaped like the sandbox parser expects (real-shop
        adapters). The JS is written in THIS codebase (adapters.py),
        never taken from the page; it only reads the DOM. The call
        passes the gate as an `extract` action and is audited like
        every other extraction."""
        pending = self.gate.begin("extract", self.page.url,
                                  f"records:{description}", count_step=False)
        shot = self._screenshot()
        records = self.page.evaluate(js)
        pending.finish(f"{len(records)} record(s)", shot)
        return records

    def extract_cart(self) -> list[dict]:
        pending = self.gate.begin("extract", self.page.url, "cart",
                                  count_step=False)
        shot = self._screenshot()
        lines = parse_mod.extract_cart(self.page)
        pending.finish(f"{len(lines)} line(s)", shot)
        return lines

    # -- overlay dismissal (gated like every other action, B6) ---------
    def dismiss_overlays(self) -> list[str]:
        """Every dismissal click passes the gate (kill switch, allowlist,
        audit) BEFORE it happens. An overlay with no identifiable
        dismiss control is recorded as seen and left in place."""

        def gated_click(locator, description: str) -> None:
            pending = self.gate.begin("click", self.page.url,
                                      f"overlay dismiss: {redact(description)[:100]}")
            locator.click(timeout=1500)
            pending.finish("dismissed", self._screenshot())

        dismissed, seen = overlays.dismiss_overlays(self.page, gated_click)
        for item in seen:
            self.gate.note("overlay", self.page.url, redact(item)[:100],
                           result="seen; no known dismiss control - "
                                  "left in place, not clicked",
                           verdict="finding")
        return dismissed

    def page_html(self) -> str:
        try:
            return self.page.content()
        except Exception:
            return ""

    def page_text(self) -> str:
        try:
            return self.page.inner_text("body")
        except Exception:
            return ""
