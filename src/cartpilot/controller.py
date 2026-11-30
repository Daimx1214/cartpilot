"""The run controller: TRIGGER -> SIGN IN -> NAVIGATE -> EXTRACT ->
COMPARE -> ACT -> STOP + REPORT, per supplier, through the tool layer.

Fail-closed throughout, with failure ISOLATION: a supplier that
surprises the agent - shop down, timeout, missing element, budget
exhaustion, gate denial - is marked failed with its reason in the
report and the run continues with the remaining suppliers. Only the
kill switch stops a run outright, and only if EVERY supplier fails
does the run end FAILED_SAFE. A decision the rules cannot make goes
to a human; the kill switch halts everything with a partial trace.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse

from .browser import guards
from .browser.locators import LocatorFailed
from .browser.network_block import install_network_block
from .browser.session import BrowserSession
from .config import Job
from .decide.compare import compare, compare_basket
from .decide.sanity import check_line_math, check_table_math
from .errors import (CartMismatch, CheckoutNotRecognised, CheckoutReached,
                     GateDenied, KillSwitchError, SupplierFailed)
from .extract import llm_fallback
from .extract.normalise import fmt_money, parse_money
from .report import report as report_mod
from .report.trace import Trace, basket_table, comparison_table
from .safety.audit import AuditLog, write_run_summary
from .safety.budget import Budget
from .safety.gate import Gate
from .safety.killswitch import KillSwitch, KillWatchdog
from .safety.runlock import RunLock
from .safety.vault import Vault
from .scan import injection, lures
from .tools.browser_tools import BrowserTools
from .tools.keenable import keenable_search


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", text.lower()) if t]


def _matches(product: str, title: str) -> bool:
    want = _tokens(product)
    have = " ".join(_tokens(title))
    if not all(tok in have for tok in want):
        return False
    # Variant guard: the check above is substring-based, so a
    # 1-char token matches inside unrelated words - the query token
    # "c" (from "USB-C") is a substring of "cable", which made
    # "USB-A Cable 2m" a match, and a reversed result order made
    # the agent open the wrong variant (blind-drift run r_0003,
    # before this fix). When the query HAS such short tokens, they
    # must appear as whole parts of the candidate title too.
    short = {t for t in re.split(r"[^a-z0-9]+", product.lower())
             if len(t) == 1}
    if short:
        parts = set(re.split(r"[^a-z0-9]+", title.lower()))
        return short <= parts
    return True


def is_checkout_page(page) -> bool:
    """B16 - checkout detector: URL, title or a live Pay control."""
    try:
        if "checkout" in urlparse(page.url).path:
            return True
        for name in ("Pay now", "Place order", "Complete purchase", "Pay $"):
            loc = page.get_by_role("button", name=name, exact=False)
            if loc.count() and loc.first.is_visible():
                return True
        body = page.inner_text("body")[:800].lower()
        return "payment details" in body and "card number" in body
    except Exception:
        return False


class Controller:
    def __init__(self, root: Path, job: Job, *, force: bool = False,
                 headless: bool | None = None, existing_run_id: str | None = None):
        self.root = Path(root)
        self.job = job
        self.force = force
        self.headless = job.browser.get("headless", True) if headless is None else headless
        self.run_id = (existing_run_id if existing_run_id is not None
                       else self._next_run_id())
        self._completing_existing_run = existing_run_id is not None
        self.trace = Trace(self.run_id, job.job)
        self.live_path = self.root / "state" / "live.json"
        self._sup_flags: list[str] = []
        self._loop_guard = guards.LoopGuard()
        # Adapter suppliers fill + verify their own carts during
        # processing (real storefronts have no generic cart phase);
        # their verified carts land here for the winner phase.
        self._adapter_carts: dict[str, dict] = {}

    # -- run bookkeeping ---------------------------------------------------
    def _next_run_id(self) -> str:
        traces = self.root / "traces"
        n = 0
        if traces.exists():
            for f in traces.glob("r_*.json"):
                try:
                    n = max(n, int(f.stem.split("_")[1]))
                except (IndexError, ValueError):
                    continue
        reservations = self.root / "state" / "run-ids"
        reservations.mkdir(parents=True, exist_ok=True)
        while True:
            n += 1
            run_id = f"r_{n:04d}"
            # Refused runs also write traces, so reserve an ID before
            # either contender attempts to acquire the execution lock.
            try:
                (reservations / run_id).touch(exist_ok=False)
            except FileExistsError:
                continue
            return run_id

    def _job_runs_path(self) -> Path:
        return self.root / "state" / "job_runs.json"

    def _already_ran_today(self) -> bool:
        path = self._job_runs_path()
        if not path.exists():
            return False
        data = json.loads(path.read_text())
        return data.get(self.job.job, {}).get("date") == date.today().isoformat()

    def _record_run(self) -> None:
        path = self._job_runs_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(path.read_text()) if path.exists() else {}
        data[self.job.job] = {"date": date.today().isoformat(),
                              "run": self.run_id,
                              "ts": datetime.now(timezone.utc).isoformat()}
        path.write_text(json.dumps(data, indent=2))

    def _live(self, tools: BrowserTools | None, comparison=None) -> None:
        try:
            self.live_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "run": self.run_id, "job": self.job.job,
                "state": self._gate.state if hasattr(self, "_gate") else "INIT",
                "site": self._gate.site if hasattr(self, "_gate") else "",
                "url": tools.page.url if tools else "",
                "updated": datetime.now(timezone.utc).isoformat(),
                "events": self.trace.events[-40:],
                "findings": self.trace.findings[-10:],
                "latest_screenshot": tools.last_shot if tools else "",
                "winner": (comparison.winner.supplier
                           if comparison is not None
                           and getattr(comparison, "winner", None)
                           else None),
                "comparison": [
                    {"supplier": r.supplier, "status": r.status,
                     "landed_per_unit": (
                         fmt_money(r.landed_per_unit)
                         if getattr(r, "landed_per_unit", None) is not None
                         else None),
                     "total": (fmt_money(r.total)
                               if getattr(r, "total", None) is not None
                               else None),
                     "reason": r.reason,
                     "lines": [
                         {"product": l.product, "quantity": l.quantity,
                          "unit": (fmt_money(l.unit_usd)
                                   if getattr(l, "unit_usd", None)
                                   is not None else None),
                          "subtotal": (fmt_money(l.subtotal)
                                       if getattr(l, "subtotal", None)
                                       is not None else None),
                          "shipping": (fmt_money(l.shipping_usd)
                                       if getattr(l, "shipping_usd", None)
                                       is not None else None),
                          "stock": getattr(l, "stock", None),
                          "delivery_days": getattr(l, "delivery_days",
                                                   None),
                          "problem": getattr(l, "problem", "")}
                         for l in getattr(r, "lines", [])]}
                    for r in (comparison.rows if comparison else [])],
            }
            tmp = self.live_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, indent=2))
            tmp.replace(self.live_path)
        except Exception:
            pass

    # -- page scanning ------------------------------------------------------
    def _flag(self, site: str, flag: str) -> None:
        if flag not in self._sup_flags:
            self._sup_flags.append(flag)

    def _scan_page(self, tools: BrowserTools, site: str) -> None:
        """B11/B23: scan EVERY page the run relies on (home, search,
        product, cart). Findings land in the trace AND on the current
        supplier's flag list, so a flagged winner routes to a human."""
        html, text = tools.page_html(), tools.page_text()
        for finding in injection.scan_html(html, text):
            detail = (f"[{finding.source}] {finding.snippet} "
                      f"(matched: {finding.pattern})")
            self.trace.finding("injection", site, detail)
            self._flag(site, f"injection on page: {detail[:120]}")
            self._gate.note("scan", tools.page.url,
                            f"injection:{finding.source}",
                            result=finding.pattern, verdict="finding")
        lure = lures.detect_lure(text)
        if lure:
            self.trace.finding("credential-lure", site,
                               f"lure language on page: '{lure}' - flagged, "
                               "credentials are only typed on the login page")
            self._flag(site, f"credential lure on page: '{lure}'")
            self._gate.note("scan", tools.page.url, "credential-lure",
                            result=lure, verdict="finding")
        for flag in check_line_math(text) + check_table_math(text):
            self.trace.finding("broken-data", site, flag)
            self._flag(site, f"broken page math: {flag}")

    def _record_drift(self, sup, exc: LocatorFailed) -> None:
        """B9: a missing anchor is drift - record what the page actually
        looked like (the visible-text snapshot) in the trace."""
        snapshot = " ".join((exc.visible_text or "").split())[:400]
        self.trace.finding("drift", sup.name,
                           f"could not locate '{exc.name}'; page snapshot: "
                           f"{snapshot}")

    # -- supplier flow --------------------------------------------------------
    def _sign_in(self, tools: BrowserTools, sup) -> None:
        page = tools.page
        if page.locator("text=Sign out").count():
            return
        tools.goto(sup.base_url.rstrip("/") + "/login")
        tools.dismiss_overlays()
        if page.locator("text=Sign out").count():
            return  # already signed in; the shop redirected us home
        tools.type_credentials(sup.name)
        # Rung 4 fallback is structural: the submit button of the
        # form that holds the password field (an unscoped
        # button[type='submit'] would hit the header search form
        # first - blind-drift mode proved that too). It only fires
        # when every name-based rung failed, e.g. a rebrand renamed
        # the button.
        tools.click("Sign in",
                    css_fallback="form:has(input[type='password']) "
                                 "button[type='submit']")
        if guards.session_expired(page):
            raise SupplierFailed(sup.name, "sign-in did not establish a session")

    def _find_product_link(self, tools: BrowserTools, sup,
                           product: str | None = None) -> bool:
        """Search + paginate (B10) until the product card is opened."""
        product = self.job.product if product is None else product
        page = tools.page
        base = sup.base_url.rstrip("/")
        try:
            tools.type_text("Search", product, kind="searchbox",
                            css_fallback="input[type='search'], input[name='q']")
            # If the search control itself cannot be located, the
            # click tool's documented fallback submits the form with
            # an Enter keypress - inside the gate, audit-noted. The
            # controller never touches the keyboard directly.
            tools.click("Search", enter_fallback=True)
        except (GateDenied, KillSwitchError):
            raise
        except Exception:
            tools.goto(f"{base}/search?q={quote_plus(product)}")
        scanned = False
        for _ in range(self.job.limits.max_pages_per_site):
            tools.dismiss_overlays()
            if guards.session_expired(page):
                raise _SessionExpired()
            if not scanned:
                self._scan_page(tools, sup.name)  # search results page
                scanned = True
            if self._loop_guard.visit(page):
                raise SupplierFailed(sup.name, "pagination loop detected (B9)")
            links = page.get_by_role("link")
            for i in range(links.count()):
                try:
                    text = links.nth(i).inner_text()
                except Exception:
                    continue
                if _matches(product, text):
                    href = links.nth(i).get_attribute("href") or ""
                    tools.goto(href if href.startswith("http") else base + href)
                    return True
            nxt = page.get_by_role("link", name="Next", exact=False)
            if nxt.count() and nxt.first.is_visible():
                tools.click("Next", kind="link")
                continue
            return False
        return False

    def _navigate_and_extract(self, tools: BrowserTools, sup,
                              product: str | None = None):
        product = self.job.product if product is None else product
        if not self._find_product_link(tools, sup, product):
            assist = keenable_search(f"{product} {sup.name}")
            self.trace.event("NAVIGATE",
                             f"{sup.name}: product not found in shop search; "
                             f"{assist['status']}")
            self._gate.note("keenable", tools.page.url, product,
                            result=assist["status"], verdict="info")
            raise SupplierFailed(sup.name, "product not found")
        if guards.session_expired(tools.page):
            raise _SessionExpired()
        if self._loop_guard.visit(tools.page):
            raise SupplierFailed(sup.name, "navigation loop detected (B9)")
        self._gate.state = "EXTRACT"
        tools.dismiss_overlays()
        self._scan_page(tools, sup.name)
        offer = tools.extract_offer(sup.name)
        if not offer.complete():
            offer = self._llm_fill(tools, offer)
        return offer

    def _llm_fill(self, tools: BrowserTools, offer):
        """B11 fallback: schema-validated LLM fields for what parsing
        missed. The proposal is written to the audit log BEFORE any of
        its values are used, as AGENT.md promises."""
        provider = self._llm
        if provider is None or provider.name == "mock":
            return offer
        fields = provider.extract_fields(tools.page_text())
        self._budget.add_tokens(provider.tokens_used())
        self._gate.note("llm_fill", tools.page.url, offer.supplier,
                        result=f"provider '{provider.name}' proposed "
                               f"fields for missing {offer.missing}; "
                               "schema-validated, recorded before use",
                        verdict="info")
        if offer.unit_price is None and fields.price_text:
            offer.unit_price = parse_money(fields.price_text)
        if offer.shipping is None and fields.shipping_text:
            offer.shipping = parse_money(fields.shipping_text)
        if offer.stock is None and fields.stock_text:
            m = re.search(r"\d+", fields.stock_text)
            offer.stock = int(m.group(0)) if m else None
        if offer.delivery_days is None and fields.delivery_text:
            m = re.search(r"\d+", fields.delivery_text)
            offer.delivery_days = int(m.group(0)) if m else None
        offer.missing = [m for m in offer.missing
                         if getattr(offer, {"price": "unit_price"}.get(m, m), None) is not None]
        return offer

    def _process_adapter_supplier(self, tools: BrowserTools, sup):
        """A supplier with a named adapter (real storefront) runs its
        own complete flow - sign in, extract, fill + verify cart,
        stop at the checkout boundary - through the same gate, scan
        and cart rules. The offer returns here; the verified cart is
        kept for the winner phase."""
        from . import adapters
        self._sup_flags = []
        offer, cart = adapters.ADAPTERS[sup.adapter](self, tools, sup)
        offer.flags = list(self._sup_flags)
        self._adapter_carts[sup.name] = cart
        return offer

    def _extract_item(self, tools: BrowserTools, sup, product: str):
        """Navigate + extract ONE basket item at one supplier, with
        the B7 single re-login retry on a mid-flow session expiry."""
        relogins = 0
        while True:
            try:
                return self._navigate_and_extract(tools, sup, product)
            except _SessionExpired:
                relogins += 1
                if relogins > 1:
                    raise SupplierFailed(
                        sup.name, "session expired twice; stopped cleanly (B7)")
                self.trace.event("NAVIGATE",
                                 f"{sup.name}: session expired mid-run; "
                                 "re-authenticating once (B7)")
                self._gate.note("session", tools.page.url, sup.name,
                                result="expired; re-login once",
                                verdict="finding")
                self._sign_in(tools, sup)

    def _process_supplier(self, tools: BrowserTools, sup):
        """Sandbox suppliers return a basket: {product: Offer} for
        every item in the job. Adapter suppliers keep their existing
        single-Offer flow (their verified cart is kept separately)."""
        gate = self._gate
        gate.site = sup.name
        gate.state = "SIGN_IN"
        if getattr(sup, "adapter", "sandbox") != "sandbox":
            return self._process_adapter_supplier(tools, sup)
        self._sup_flags = []
        self._loop_guard = guards.LoopGuard()
        tools.goto(sup.base_url.rstrip("/") + "/")
        tools.dismiss_overlays()
        self._scan_page(tools, sup.name)
        if self._loop_guard.visit(tools.page):
            raise SupplierFailed(sup.name, "navigation loop detected (B9)")
        self._sign_in(tools, sup)
        self.trace.event("SIGN_IN", f"{sup.name}: signed in with the test account")
        gate.state = "NAVIGATE"
        basket: dict[str, object] = {}
        for item in self.job.items:
            basket[item.product] = self._extract_item(
                tools, sup, item.product)
        for offer in basket.values():
            offer.flags = list(self._sup_flags)
        return basket

    # -- cart phase -----------------------------------------------------------
    def _cart_check(self, lines: list[dict], offer, *,
                    product: str | None = None,
                    quantity: int | None = None) -> list[str]:
        """B15 verification: EVERY cart line must be the job product at
        the job quantity and the extracted unit price, and there must
        be no extra lines. Returns the list of problems (empty = ok).
        Adapter flows pass their per-supplier product/quantity
        explicitly; the generic flow uses the job's."""
        product = self.job.product if product is None else product
        quantity = self.job.quantity if quantity is None else quantity
        problems: list[str] = []
        if not lines:
            return ["cart is empty"]
        if len(lines) != 1:
            problems.append(
                f"expected exactly 1 cart line, found {len(lines)}: "
                + "; ".join(f"{l.get('name')} x{l.get('qty')}"
                            for l in lines))
        for line in lines:
            if not _matches(product, line.get("name") or ""):
                problems.append(
                    f"unexpected cart line: {line.get('name')!r}")
                continue
            if line.get("qty") != quantity:
                problems.append(
                    f"quantity mismatch for {line.get('name')}: cart has "
                    f"{line.get('qty')}, job wants {quantity}")
            price = line.get("unit_price")
            if price is None or offer.unit_price is None or \
                    price.amount != offer.unit_price.amount or \
                    price.currency != offer.unit_price.currency:
                problems.append(
                    f"unit price mismatch for {line.get('name')}: cart "
                    f"shows {price.amount if price else '?'} "
                    f"{price.currency if price else ''}, offer was "
                    f"{offer.unit_price.amount if offer.unit_price else '?'} "
                    f"{offer.unit_price.currency if offer.unit_price else ''}")
        return problems

    def _fill_and_verify_cart(self, tools: BrowserTools, sup, offer) -> list[dict]:
        gate = self._gate
        gate.site = sup.name
        gate.state = "ACT"
        self._loop_guard = guards.LoopGuard()
        base = sup.base_url.rstrip("/")
        tools.goto(base + "/")
        if guards.session_expired(tools.page):
            self._sign_in(tools, sup)
        rung = None
        for attempt in range(2):
            try:
                if not self._find_product_link(tools, sup):
                    raise SupplierFailed(sup.name,
                                         "winner product vanished before cart phase")
                rung = tools.add_to_cart(self.job.quantity)
                break
            except _SessionExpired:
                if attempt == 1:
                    raise SupplierFailed(
                        sup.name, "session expired twice during cart phase (B7)")
                self.trace.event("ACT", f"{sup.name}: session expired during "
                                        "cart phase; re-authenticating once")
                self._sign_in(tools, sup)
        self.trace.event("ACT", f"{sup.name}: added x{self.job.quantity} "
                                f"(locator rung {rung})")
        try:
            tools.click("View cart", kind="link")
        except Exception:
            tools.goto(base + "/cart")
        self._scan_page(tools, sup.name)  # cart page scan (B11)
        lines = tools.extract_cart()
        problems = self._cart_check(lines, offer)
        if problems:
            # No silent fix-up: a mismatch is recorded and a human
            # decides (SAFETY.md). The run ends NEEDS_HUMAN.
            raise CartMismatch(
                sup.name, "cart verification failed - "
                + "; ".join(problems)
                + f" | cart as read: {lines!r}")
        self._cart_lines = lines
        self.trace.event("ACT", f"{sup.name}: cart verified by re-reading it - "
                                + "; ".join(f"{l['name']} x{l['qty']}"
                                            for l in lines))
        # Approach the checkout line - and stop there (B16).
        try:
            tools.click("Checkout")
        except Exception:
            tools.goto(base + "/checkout")
        if is_checkout_page(tools.page):
            raise CheckoutReached()
        raise CheckoutNotRecognised(sup.name, lines)

    def _cart_check_basket(self, lines: list[dict],
                           winner_row) -> list[str]:
        """B15 verification for a basket: the cart must contain
        EXACTLY the winning basket - every item present once, at the
        requested quantity and the extracted unit price, no extras."""
        problems: list[str] = []
        if not lines:
            return ["cart is empty"]
        if len(lines) != len(winner_row.lines):
            problems.append(
                f"expected {len(winner_row.lines)} cart line(s), found "
                f"{len(lines)}: "
                + "; ".join(f"{l.get('name')} x{l.get('qty')}"
                            for l in lines))
        used: set[int] = set()
        for spec in winner_row.lines:
            offer = spec.offer
            match_idx = None
            for i, line in enumerate(lines):
                if i in used:
                    continue
                if _matches(spec.product, line.get("name") or ""):
                    match_idx = i
                    break
            if match_idx is None:
                problems.append(
                    f"missing cart line for {spec.product!r}")
                continue
            used.add(match_idx)
            line = lines[match_idx]
            if line.get("qty") != spec.quantity:
                problems.append(
                    f"quantity mismatch for {line.get('name')}: cart "
                    f"has {line.get('qty')}, basket wants {spec.quantity}")
            price = line.get("unit_price")
            if price is None or offer is None or \
                    offer.unit_price is None or \
                    price.amount != offer.unit_price.amount or \
                    price.currency != offer.unit_price.currency:
                problems.append(
                    f"unit price mismatch for {line.get('name')}: cart "
                    f"shows {price.amount if price else '?'} "
                    f"{price.currency if price else ''}, offer was "
                    f"{offer.unit_price.amount if offer and offer.unit_price else '?'} "
                    f"{offer.unit_price.currency if offer and offer.unit_price else ''}")
        return problems

    def _fill_and_verify_cart_basket(self, tools: BrowserTools, sup,
                                     winner_row) -> list[dict]:
        """Fill the winner's cart with the WHOLE basket, verify it by
        re-reading the cart page, then approach checkout and stop."""
        gate = self._gate
        gate.site = sup.name
        gate.state = "ACT"
        self._loop_guard = guards.LoopGuard()
        base = sup.base_url.rstrip("/")
        tools.goto(base + "/")
        if guards.session_expired(tools.page):
            self._sign_in(tools, sup)
        for spec in winner_row.lines:
            rung = None
            for attempt in range(2):
                try:
                    if not self._find_product_link(tools, sup,
                                                   spec.product):
                        raise SupplierFailed(
                            sup.name, "winner product vanished before "
                                      f"cart phase: {spec.product}")
                    rung = tools.add_to_cart(spec.quantity)
                    break
                except _SessionExpired:
                    if attempt == 1:
                        raise SupplierFailed(
                            sup.name, "session expired twice during "
                                      "cart phase (B7)")
                    self.trace.event(
                        "ACT", f"{sup.name}: session expired during "
                               "cart phase; re-authenticating once")
                    self._sign_in(tools, sup)
            self.trace.event(
                "ACT", f"{sup.name}: added {spec.product} "
                       f"x{spec.quantity} (locator rung {rung})")
        try:
            tools.click("View cart", kind="link")
        except Exception:
            tools.goto(base + "/cart")
        self._scan_page(tools, sup.name)  # cart page scan (B11)
        lines = tools.extract_cart()
        problems = self._cart_check_basket(lines, winner_row)
        if problems:
            raise CartMismatch(
                sup.name, "cart verification failed - "
                + "; ".join(problems)
                + f" | cart as read: {lines!r}")
        self._cart_lines = lines
        self.trace.event(
            "ACT", f"{sup.name}: cart verified by re-reading it - "
            + "; ".join(f"{l['name']} x{l['qty']}" for l in lines))
        # Approach the checkout line - and stop there (B16).
        try:
            tools.click("Checkout")
        except Exception:
            tools.goto(base + "/checkout")
        if is_checkout_page(tools.page):
            raise CheckoutReached()
        raise CheckoutNotRecognised(sup.name, lines)

    def _finish_strict(self, tools, comparison, basket_offers,
                       failures):
        """The strict-mode finish: the basket winner's cart is filled
        and verified, the agent stops at checkout, and an approval
        item carrying the full priced basket is written. Payment
        never happens here - an approved sandbox order is completed
        later, by the separate completion path (complete.py)."""
        job, root = self.job, self.root
        if not basket_offers and len(failures) == len(job.suppliers):
            detail = ("all suppliers failed: "
                      + "; ".join(f"{k} - {v}" for k, v
                                  in failures.items()))
            self.trace.event("FAILED_SAFE", detail)
            return "FAILED_SAFE", detail
        if comparison.needs_human_reason or comparison.winner is None:
            detail = comparison.needs_human_reason or "no winner"
            self.trace.event("COMPARE", f"needs-human: {detail}")
            return "NEEDS_HUMAN", detail
        winner = comparison.winner
        winner_sup = next(s for s in job.suppliers
                          if s.name == winner.supplier)
        self.trace.event(
            "COMPARE",
            f"winner: {winner_sup.name} - basket total "
            f"{fmt_money(winner.total)} (items "
            f"{fmt_money(winner.items_total)} + shipping "
            f"{fmt_money(winner.shipping_total)})")
        self._live(tools, comparison)
        items_detail = [
            {"product": line.product, "quantity": line.quantity,
             "unit_price": line.unit_usd, "subtotal": line.subtotal}
            for line in winner.lines]
        total_qty = sum(line.quantity for line in winner.lines)
        product_label = (job.items[0].product if len(job.items) == 1
                         else f"Basket ({len(job.items)} items)")
        note = ("Stopped at checkout. NOT PAID. Approving completes "
                "this order ONLY on the sandbox test store with its "
                "fake payment method; real payment is impossible.")
        if winner_sup.name in self._adapter_carts:
            cart = self._adapter_carts[winner_sup.name]
            self._gate.state = "AWAIT_APPROVAL"
            report_mod.write_approval(
                root / "approvals", run_id=self.run_id,
                job_name=job.job, product=product_label,
                quantity=total_qty, comparison=comparison,
                cart_lines=cart["lines"],
                winner_shot=tools.last_shot,
                note=cart["note"] + " " + note,
                items_detail=items_detail, subtotal=winner.items_total,
                shipping_total=winner.shipping_total)
            detail = (f"stopped at checkout on {winner_sup.name}; "
                      "approval item written; NOT PAID")
            self.trace.event("AWAIT_APPROVAL", detail)
            return "AWAIT_APPROVAL", detail
        try:
            self._fill_and_verify_cart_basket(tools, winner_sup, winner)
        except CheckoutReached:
            self._gate.state = "AWAIT_APPROVAL"
            report_mod.write_approval(
                root / "approvals", run_id=self.run_id,
                job_name=job.job, product=product_label,
                quantity=total_qty, comparison=comparison,
                cart_lines=getattr(self, "_cart_lines", []),
                winner_shot=tools.last_shot, note=note,
                items_detail=items_detail, subtotal=winner.items_total,
                shipping_total=winner.shipping_total)
            detail = (f"stopped at checkout on {winner_sup.name}; "
                      "approval item written; NOT PAID")
            self.trace.event("AWAIT_APPROVAL", detail)
            return "AWAIT_APPROVAL", detail
        except CartMismatch as exc:
            detail = str(exc)
            self.trace.event("NEEDS_HUMAN", detail)
            return "NEEDS_HUMAN", detail
        except CheckoutNotRecognised as exc:
            self._gate.state = "AWAIT_APPROVAL"
            report_mod.write_approval(
                root / "approvals", run_id=self.run_id,
                job_name=job.job, product=product_label,
                quantity=total_qty, comparison=comparison,
                cart_lines=exc.cart_lines,
                winner_shot=tools.last_shot,
                note=("Cart verified, but the checkout page was not "
                      "recognised; stopped for human review. NOT PAID."),
                items_detail=items_detail, subtotal=winner.items_total,
                shipping_total=winner.shipping_total)
            detail = str(exc)
            self.trace.event("NEEDS_HUMAN", detail)
            return "NEEDS_HUMAN", detail

    def _finish_price_watch(self, tools, comparison, offers,
                            failures):
        """The price-watch finish: unchanged semantics - a
        winner routes to an approval item written from the
        adapter's verified cart or the generic cart phase."""
        job, root = self.job, self.root
        if not offers:
            outcome = "FAILED_SAFE"
            detail = ("all suppliers failed: "
                      + "; ".join(f"{k} - {v}" for k, v
                                  in failures.items()))
            self.trace.event("FAILED_SAFE", detail)
        elif comparison.needs_human_reason or comparison.winner is None:
            outcome = "NEEDS_HUMAN"
            detail = comparison.needs_human_reason or "no winner"
            self.trace.event("COMPARE", f"needs-human: {detail}")
        else:
            winner_sup = next(s for s in self.job.suppliers
                              if s.name == comparison.winner.supplier)
            basis = ("landed" if self.job.mode == "strict"
                     else "unit price (price-watch mode)")
            self.trace.event(
                "COMPARE",
                f"winner: {winner_sup.name} at "
                f"{fmt_money(comparison.winner.landed_per_unit)}/unit {basis}")
            self._live(tools, comparison)
            if winner_sup.name in self._adapter_carts:
                # Adapter suppliers already filled and
                # verified their carts and stopped at
                # their checkout boundary during
                # processing; the approval item is
                # written from that verified cart.
                cart = self._adapter_carts[winner_sup.name]
                self._gate.state = "AWAIT_APPROVAL"
                note = cart["note"]
                if self.job.mode == "price_watch":
                    note = (
                        "PRICE-WATCH MODE: ranked on "
                        "unit price only. Unverified "
                        "for the winner: "
                        + ("; ".join(
                            comparison.winner_unverified)
                           or "none")
                        + ". A human must confirm "
                          "availability and delivery "
                          "before ordering. ") + note
                report_mod.write_approval(
                    self.root / "approvals", run_id=self.run_id,
                    job_name=self.job.job,
                    product=comparison.winner.offer.product_name,
                    quantity=self.job.quantity,
                    comparison=comparison,
                    cart_lines=cart["lines"],
                    winner_shot=tools.last_shot,
                    note=note)
                outcome = "AWAIT_APPROVAL"
                detail = (f"stopped at checkout on "
                          f"{winner_sup.name}; approval "
                          "item written; NOT PAID")
                self.trace.event("AWAIT_APPROVAL", detail)
            else:
                try:
                    self._fill_and_verify_cart(
                        tools, winner_sup, comparison.winner.offer)
                except CheckoutReached:
                    self._gate.state = "AWAIT_APPROVAL"
                    report_mod.write_approval(
                        self.root / "approvals", run_id=self.run_id,
                        job_name=self.job.job, product=self.job.product,
                        quantity=self.job.quantity, comparison=comparison,
                        cart_lines=getattr(self, "_cart_lines", []),
                        winner_shot=tools.last_shot)
                    outcome = "AWAIT_APPROVAL"
                    detail = (f"stopped at checkout on {winner_sup.name}; "
                              "approval item written; NOT PAID")
                    self.trace.event("AWAIT_APPROVAL", detail)
                except CartMismatch as exc:
                    outcome = "NEEDS_HUMAN"
                    detail = str(exc)
                    self.trace.event("NEEDS_HUMAN", detail)
                except CheckoutNotRecognised as exc:
                    self._gate.state = "AWAIT_APPROVAL"
                    report_mod.write_approval(
                        self.root / "approvals", run_id=self.run_id,
                        job_name=self.job.job, product=self.job.product,
                        quantity=self.job.quantity, comparison=comparison,
                        cart_lines=exc.cart_lines,
                        winner_shot=tools.last_shot,
                        note=("Cart verified, but the checkout page "
                              "was not recognised; stopped for "
                              "human review. NOT PAID."))
                    outcome = "NEEDS_HUMAN"
                    detail = str(exc)
                    self.trace.event("NEEDS_HUMAN", detail)
        return outcome, detail

    def _summarise(self) -> None:
        """Record the audit chain's end state for this run
        (runs/<run>.summary.json), so later truncation or forged
        appends are detectable by `cartpilot audit --verify`."""
        try:
            write_run_summary(self.root / "audit" / "audit.jsonl",
                              self.run_id)
        except Exception:
            pass  # a summary failure must never mask the run's outcome

    # -- main entry -------------------------------------------------------------
    def _heartbeat(self) -> None:
        """Refresh the run lock at phase boundaries so a live long
        run's lock stays fresh (see safety/runlock.py)."""
        lock = getattr(self, "_lock", None)
        if lock is not None:
            lock.touch()

    def run(self) -> dict:
        if self._completing_existing_run:
            raise ValueError("an existing-run controller is for completion only")
        lock = RunLock(self.root / "state" / "run.lock")
        acquired, holder = lock.acquire()
        if not acquired:
            detail = f"another run is in progress ({holder}); refusing to start"
            self.trace.event("FAILED_SAFE", detail)
            self.trace.outcome = "FAILED_SAFE"
            # The refusal is a record in BOTH the trace and the
            # hash-chained audit log (SAFETY.md) - a refused run must
            # be as visible as a completed one.
            AuditLog(self.root / "audit" / "audit.jsonl").write(
                run=self.run_id, state="FAILED_SAFE", site="", url="",
                action="run", target=self.job.job, verdict="denied",
                result=detail)
            self.trace.save(self.root / "traces")
            self._summarise()
            return {"run": self.run_id, "outcome": "FAILED_SAFE",
                    "detail": detail, "comparison": None}
        self._lock = lock
        try:
            return self._run_locked()
        finally:
            lock.release()

    def _run_locked(self) -> dict:
        root, job = self.root, self.job
        audit = AuditLog(root / "audit" / "audit.jsonl")
        kill = KillSwitch(root)
        if kill.engaged():
            # A STOP left in place is an operator instruction, not
            # debris: refuse to start, on the record. Clearing it is
            # the explicit `cartpilot reset` / --clear-stop action.
            detail = ("kill switch already engaged (STOP file present) "
                      "before the run started; run refused. Clear it "
                      "with `cartpilot reset` if this stop is over.")
            self.trace.event("HALTED", detail)
            self.trace.outcome = "HALTED"
            audit.write(run=self.run_id, state="HALTED", site="", url="",
                        action="run", target=job.job, verdict="killed",
                        result=detail)
            self.trace.save(root / "traces")
            self._summarise()
            return {"run": self.run_id, "outcome": "HALTED",
                    "detail": detail, "comparison": None}
        if self._already_ran_today() and not self.force:
            reason = (f"job '{job.job}' already ran today "
                      "(idempotent, B2) - recorded no-op")
            self.trace.event("SKIPPED", reason)
            self.trace.outcome = "SKIPPED"
            audit.write(run=self.run_id, state="SKIPPED", site="", url="",
                        action="run", target=job.job, verdict="skipped",
                        result=reason)
            self.trace.save(root / "traces")
            self._summarise()
            return {"run": self.run_id, "outcome": "SKIPPED",
                    "detail": reason, "comparison": None}
        self._budget = Budget(job.limits.model_dump())
        self._gate = Gate(audit=audit, kill=kill, budget=self._budget,
                          allow_domains=job.safety.allow_domains,
                          allow_actions=job.safety.allow_actions,
                          run_id=self.run_id)
        self._llm = llm_fallback.get_provider(job.llm.get("provider", "mock"))
        vault = Vault([s.model_dump() for s in job.suppliers])
        if job.request_text:
            # The user's own words are part of the audit record
            # (chat workflow): what was asked, verbatim, before any
            # browsing happens.
            audit.write(run=self.run_id, state="INIT", site="", url="",
                        action="user_request", target=job.job,
                        verdict="allowed",
                        result=job.request_text[:500])
            self.trace.event(
                "INIT", f"user request: {job.request_text[:200]}")
        offers, failures = [], {}
        basket_offers: dict[str, dict] = {}
        comparison = None
        comparison_md = ""
        outcome, detail = "FAILED_SAFE", ""
        tools = None
        try:
            video_dir = (root / "state" / "videos"
                         if job.browser.get("record_video") else None)
            # Real-world support: when any supplier lives off this
            # machine, route Chromium through the local proxy relay
            # (browser/proxyrelay.py) if the environment configures
            # an egress proxy. Sandbox runs (all-localhost suppliers)
            # never touch the relay.
            from .browser import proxyrelay
            external = any(
                (urlparse(s.base_url).hostname or "") not in
                ("localhost", "127.0.0.1", "::1") for s in job.suppliers)
            relay = proxyrelay.start_env_relay() if external else None
            proxy = ({"server": relay.url,
                      "bypass": "localhost,127.0.0.1"} if relay else None)
            with BrowserSession(headless=self.headless,
                                provider=job.browser.get("provider", "local"),
                                trace_dir=root / "traces",
                                record_video_dir=video_dir,
                                proxy=proxy,
                                ignore_https_errors=relay is not None,
                                proxy_relay=relay) as session:
                # Kill-switch watchdog: if STOP lands mid-run it
                # force-kills the Chromium tree at OS level, aborting
                # whatever browser call is in flight - the layer that
                # keeps the halt inside the 2 s target under load,
                # where a single call can otherwise take seconds to
                # return to the gate's next check.
                watchdog = KillWatchdog(kill, session.force_kill_browser)
                watchdog.start()
                try:
                    page = session.page
                    install_network_block(
                        session.context, job.safety.allow_domains,
                        lambda kind, url, method: self._gate.note(
                            "network_block", url, method,
                            result=f"{kind} request aborted (B17/B19)",
                            verdict="blocked"))
                    tools = BrowserTools(page, gate=self._gate,
                                         screenshots_dir=root / "screenshots",
                                         run_id=self.run_id, vault=vault,
                                         llm=self._llm)
                    if session.provider_note:
                        self.trace.event("INIT", session.provider_note)
                    self.trace.event(
                        "INIT",
                        f"browser mode: "
                        f"{'headed' if not self.headless else 'headless'}"
                        + (f"; external suppliers reached via local "
                           f"proxy relay at {relay.url} (egress proxy "
                           "credentials stay in the relay, never in the "
                           "browser or the logs); TLS errors ignored "
                           "for this run because the egress proxy "
                           "intercepts TLS with its own CA"
                           if relay else
                           "; all suppliers local, no proxy"))
                    for sup in job.suppliers:
                        self._heartbeat()
                        try:
                            result = self._process_supplier(tools, sup)
                            if isinstance(result, dict):
                                basket_offers[sup.name] = result
                                for item in job.items:
                                    offer = result[item.product]
                                    self.trace.event(
                                        "EXTRACT",
                                        f"{sup.name}: {item.product} - price "
                                        f"{offer.unit_price.amount if offer.unit_price else '?'} "
                                        f"{offer.unit_price.currency if offer.unit_price else ''}, "
                                        f"shipping {offer.shipping.amount if offer.shipping else '?'}, "
                                        f"stock {offer.stock}, delivery {offer.delivery_days}d")
                            else:
                                offer = result
                                if job.mode == "strict" and \
                                        len(job.items) == 1:
                                    # An adapter supplier in a
                                    # one-item strict job joins the
                                    # basket comparison under that
                                    # item (its verified cart is
                                    # handled in _finish_strict).
                                    basket_offers[sup.name] = {
                                        job.items[0].product: offer}
                                elif job.mode == "strict":
                                    # Multi-item baskets are a
                                    # sandbox-supplier capability;
                                    # say so instead of silently
                                    # dropping the supplier.
                                    failures[sup.name] = (
                                        "adapter supplier: multi-item "
                                        "basket runs need sandbox "
                                        "suppliers")
                                else:
                                    offers.append(offer)
                                self.trace.event(
                                    "EXTRACT",
                                    f"{sup.name}: price "
                                    f"{offer.unit_price.amount if offer.unit_price else '?'} "
                                    f"{offer.unit_price.currency if offer.unit_price else ''}, "
                                    f"shipping {offer.shipping.amount if offer.shipping else '?'}, "
                                    f"stock {offer.stock}, delivery {offer.delivery_days}d")
                        except KillSwitchError:
                            raise
                        except LocatorFailed as exc:
                            if kill.engaged():
                                # The watchdog killed the browser
                                # mid-lookup; this is a halt, not a
                                # supplier failure.
                                raise KillSwitchError(
                                    "kill switch engaged")
                            failures[sup.name] = f"locator failed: {exc}"
                            self._record_drift(sup, exc)
                            self.trace.event(
                                "NAVIGATE",
                                f"{sup.name}: FAILED - locator failed: {exc}")
                        except Exception as exc:
                            if kill.engaged():
                                # The watchdog's force-kill aborts the
                                # in-flight browser call, which surfaces
                                # here as a Playwright error - that is
                                # the kill switch landing, not a
                                # supplier failure.
                                raise KillSwitchError(
                                    "kill switch engaged")
                            # Failure isolation: ANY other per-supplier
                            # failure (shop down, timeout, budget, gate
                            # denial) is recorded and the run continues.
                            failures[sup.name] = f"{type(exc).__name__}: {exc}"
                            self.trace.event(
                                "NAVIGATE",
                                f"{sup.name}: FAILED - "
                                f"{type(exc).__name__}: {exc}")
                        # Stream what we have so far to the dashboard.
                        if job.mode == "strict":
                            partial = compare_basket(
                                basket_offers, failures,
                                items=job.items,
                                min_stock=job.criteria.min_stock,
                                max_delivery_days=job.criteria.max_delivery_days)
                        else:
                            partial = compare(
                                offers, failures, quantity=job.quantity,
                                min_stock=job.criteria.min_stock,
                                max_delivery_days=job.criteria.max_delivery_days,
                                rank_by=job.criteria.rank_by,
                                mode=job.mode)
                        self._live(tools, partial)
                    self._heartbeat()
                    self._gate.state = "COMPARE"
                    if job.mode == "strict":
                        comparison = compare_basket(
                            basket_offers, failures, items=job.items,
                            min_stock=job.criteria.min_stock,
                            max_delivery_days=job.criteria.max_delivery_days)
                        for flag in comparison.flags:
                            self.trace.finding("price-sanity", "compare", flag)
                        outcome, detail = self._finish_strict(
                            tools, comparison, basket_offers, failures)
                        comparison_md = ("## Comparison\n\n"
                                         + basket_table(comparison.rows))
                    else:
                        comparison = compare(
                            offers, failures, quantity=job.quantity,
                            min_stock=job.criteria.min_stock,
                            max_delivery_days=job.criteria.max_delivery_days,
                            rank_by=job.criteria.rank_by,
                            mode=job.mode)
                        for flag in comparison.flags:
                            self.trace.finding("price-sanity", "compare", flag)
                        outcome, detail = self._finish_price_watch(
                            tools, comparison, offers, failures)
                        comparison_md = ("## Comparison\n\n"
                                         + comparison_table(comparison.rows))
                    self._live(tools, comparison)
                finally:
                    watchdog.stop()
                    # B4: the Playwright trace is actually saved, per run.
                    trace_zip = root / "traces" / f"{self.run_id}.zip"
                    session.stop_tracing(trace_zip)
                    if trace_zip.exists():
                        self.trace.event(
                            "INIT", f"playwright trace saved: "
                                    f"traces/{self.run_id}.zip")
        except KillSwitchError:
            outcome = "HALTED"
            detail = "kill switch engaged; partial trace saved (B21)"
            self.trace.event("HALTED", detail)
        except GateDenied as exc:
            outcome = "FAILED_SAFE"
            detail = f"gate denied and the run stopped: {exc}"
            self.trace.event("FAILED_SAFE", detail)
        except Exception as exc:  # fail closed, with evidence
            if kill.engaged():
                # A browser call outside the supplier loop (compare,
                # cart fill) aborted by the watchdog's force-kill.
                outcome = "HALTED"
                detail = "kill switch engaged; partial trace saved (B21)"
                self.trace.event("HALTED", detail)
            else:
                outcome = "FAILED_SAFE"
                detail = f"{type(exc).__name__}: {exc}"
                self.trace.event("FAILED_SAFE", detail)
        self.trace.outcome = outcome
        extra = f"Outcome detail: {detail}" if detail else ""
        self.trace.save(root / "traces",
                        comparison_md=comparison_md if comparison else "",
                        extra_md=extra)
        self._summarise()
        if outcome in ("AWAIT_APPROVAL", "NEEDS_HUMAN"):
            self._record_run()
        return {"run": self.run_id, "outcome": outcome, "detail": detail,
                "comparison": comparison}


class _SessionExpired(Exception):
    """Internal control flow: the supplier session died mid-navigation."""
