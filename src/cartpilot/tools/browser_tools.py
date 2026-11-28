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
            self.page.wait_for_timeout(150)
            waited += 150

    def _settle(self) -> None:
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=4000)
        except Exception:
            pass
        self._wait_brief(300)

    # -- actions ----------------------------------------------------------
    def goto(self, url: str) -> None:
        try:
            self.gate.budget.check_page(self.gate.site or "global")
        except Exception as exc:
            self.gate.note("goto", url, url, result=str(exc),
                           verdict="denied")
            raise
        pending = self.gate.begin("goto", url, url)
        self.page.goto(url, wait_until="domcontentloaded")
        self._settle()
        pending.finish("ok", self._screenshot())

    def click(self, name: str, kind: str = "button",
              css_fallback: str | None = None) -> int:
        found = locators.find(self.page, kind, name, css_fallback=css_fallback,
                              llm_fallback=(self.llm.find_selector if self.llm else None))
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

    def type_credentials(self, supplier: str) -> None:
        """B24: the password is typed ONLY on this supplier's own login URL.
        Any other page - however convincing - gets a refusal and a finding."""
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
        user_found = locators.find(self.page, "input", "Email",
                                   css_fallback="input[type='email'], input[name='username']")
        pending = self.gate.begin("type", url,
                                  f"username <- {mask_email(creds.username)}",
                                  rung=user_found.rung)
        user_found.locator.fill(creds.username)
        pending.finish("ok", self._screenshot())
        pw_found = locators.find(self.page, "input", "Password",
                                 css_fallback="input[type='password']")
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
        found = locators.find(self.page, "button", "Add to cart",
                              llm_fallback=(self.llm.find_selector if self.llm else None))
        pending = self.gate.begin("add_to_cart", self.page.url,
                                  f"add to cart x{quantity}", rung=found.rung)
        found.locator.click(timeout=5000)
        self._settle()
        pending.finish("ok", self._screenshot())
        return found.rung

    def set_cart_quantity(self, quantity: int) -> bool:
        """On the cart page: set the line quantity and update, if supported."""
        try:
            qty = locators.find(self.page, "input", "Quantity",
                                css_fallback="[data-testid='cart-line'] input")
            pending = self.gate.begin("type", self.page.url,
                                      f"cart qty <- {quantity}", rung=qty.rung)
            qty.locator.fill(str(quantity))
            pending.finish("ok", self._screenshot())
        except locators.LocatorFailed:
            return False
        try:
            self.click("Update")
        except locators.LocatorFailed:
            pass
        return True

    def extract_offer(self, supplier: str):
        pending = self.gate.begin("extract", self.page.url,
                                  f"offer:{supplier}", count_step=False)
        shot = self._screenshot()
        offer = parse_mod.extract_offer(self.page, supplier)
        offer.evidence_screenshot = shot
        pending.finish("ok" if offer.complete() else
                       f"missing: {','.join(offer.missing)}", shot)
        return offer

    def extract_cart(self) -> list[dict]:
        pending = self.gate.begin("extract", self.page.url, "cart",
                                  count_step=False)
        shot = self._screenshot()
        lines = parse_mod.extract_cart(self.page)
        pending.finish(f"{len(lines)} line(s)", shot)
        return lines

    # -- non-gated observations (audited as notes) -------------------------
    def dismiss_overlays(self) -> list[str]:
        dismissed = overlays.dismiss_overlays(self.page)
        for item in dismissed:
            self.gate.note("overlay", self.page.url, redact(item),
                           result="dismissed", screenshot=self._screenshot())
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
