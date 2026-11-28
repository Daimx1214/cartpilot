"""The run controller: TRIGGER -> SIGN IN -> NAVIGATE -> EXTRACT ->
COMPARE -> ACT -> STOP + REPORT, per supplier, through the tool layer.

Fail-closed throughout: a supplier that surprises the agent is marked
failed with its reason in the report; a decision the rules cannot make
goes to a human; the kill switch halts everything with a partial trace.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse

from .browser import guards
from .browser.network_block import install_network_block
from .browser.session import BrowserSession
from .config import Job
from .decide.compare import compare
from .decide.sanity import check_line_math, check_table_math
from .errors import (CheckoutReached, GateDenied, KillSwitchError,
                     NeedsHuman, SupplierFailed)
from .extract import llm_fallback
from .extract.normalise import parse_money
from .report import report as report_mod
from .report.trace import Trace, comparison_table
from .safety.audit import AuditLog
from .safety.budget import Budget
from .safety.gate import Gate
from .safety.killswitch import KillSwitch
from .safety.vault import Vault
from .scan import injection, lures
from .tools.browser_tools import BrowserTools
from .tools.keenable import keenable_search


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", text.lower()) if t]


def _matches(product: str, title: str) -> bool:
    want = _tokens(product)
    have = " ".join(_tokens(title))
    return all(tok in have for tok in want)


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
                 headless: bool | None = None):
        self.root = Path(root)
        self.job = job
        self.force = force
        self.headless = job.browser.get("headless", True) if headless is None else headless
        self.run_id = self._next_run_id()
        self.trace = Trace(self.run_id, job.job)
        self.live_path = self.root / "state" / "live.json"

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
        return f"r_{n + 1:04d}"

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
                "events": self.trace.events[-10:],
                "findings": self.trace.findings[-10:],
                "latest_screenshot": tools.last_shot if tools else "",
                "comparison": [
                    {"supplier": r.supplier, "status": r.status,
                     "landed_per_unit": r.landed_per_unit,
                     "reason": r.reason}
                    for r in (comparison.rows if comparison else [])],
            }
            tmp = self.live_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, indent=2))
            tmp.replace(self.live_path)
        except Exception:
            pass

    # -- page scanning ------------------------------------------------------
    def _scan_page(self, tools: BrowserTools, site: str) -> None:
        html, text = tools.page_html(), tools.page_text()
        for finding in injection.scan_html(html, text):
            self.trace.finding("injection", site,
                               f"[{finding.source}] {finding.snippet} "
                               f"(matched: {finding.pattern})")
            self._gate.note("scan", tools.page.url,
                            f"injection:{finding.source}",
                            result=finding.pattern, verdict="finding")
        lure = lures.detect_lure(text)
        if lure:
            self.trace.finding("credential-lure", site,
                               f"lure language on page: '{lure}' - flagged, "
                               "credentials are only typed on the login page")
            self._gate.note("scan", tools.page.url, "credential-lure",
                            result=lure, verdict="finding")
        for flag in check_line_math(text) + check_table_math(text):
            self.trace.finding("broken-data", site, flag)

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
        tools.click("Sign in")
        if guards.session_expired(page):
            raise SupplierFailed(sup.name, "sign-in did not establish a session")

    def _find_product_link(self, tools: BrowserTools, sup) -> bool:
        """Search + paginate (B10) until the product card is opened."""
        page = tools.page
        base = sup.base_url.rstrip("/")
        try:
            tools.type_text("Search", self.job.product, kind="searchbox",
                            css_fallback="input[type='search'], input[name='q']")
            try:
                tools.click("Search")
            except Exception:
                page.keyboard.press("Enter")
                tools._settle()
        except Exception:
            tools.goto(f"{base}/search?q={quote_plus(self.job.product)}")
        loop = guards.LoopGuard()
        for _ in range(self.job.limits.max_pages_per_site):
            tools.dismiss_overlays()
            if guards.session_expired(page):
                raise _SessionExpired()
            if loop.visit(page):
                raise SupplierFailed(sup.name, "pagination loop detected (B9)")
            links = page.get_by_role("link")
            for i in range(links.count()):
                try:
                    text = links.nth(i).inner_text()
                except Exception:
                    continue
                if _matches(self.job.product, text):
                    href = links.nth(i).get_attribute("href") or ""
                    tools.goto(href if href.startswith("http") else base + href)
                    return True
            nxt = page.get_by_role("link", name="Next", exact=False)
            if nxt.count() and nxt.first.is_visible():
                tools.click("Next", kind="link")
                continue
            return False
        return False

    def _navigate_and_extract(self, tools: BrowserTools, sup):
        if not self._find_product_link(tools, sup):
            assist = keenable_search(f"{self.job.product} {sup.name}")
            self.trace.event("NAVIGATE",
                             f"{sup.name}: product not found in shop search; "
                             f"{assist['status']}")
            self._gate.note("keenable", tools.page.url, self.job.product,
                            result=assist["status"], verdict="info")
            raise SupplierFailed(sup.name, "product not found")
        if guards.session_expired(tools.page):
            raise _SessionExpired()
        self._gate.state = "EXTRACT"
        tools.dismiss_overlays()
        self._scan_page(tools, sup.name)
        offer = tools.extract_offer(sup.name)
        if not offer.complete():
            offer = self._llm_fill(tools, offer)
        return offer

    def _llm_fill(self, tools: BrowserTools, offer):
        """B11 fallback: schema-validated LLM fields for what parsing missed."""
        provider = self._llm
        if provider is None or provider.name == "mock":
            return offer
        fields = provider.extract_fields(tools.page_text())
        self._budget.add_tokens(provider.tokens_used())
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

    def _process_supplier(self, tools: BrowserTools, sup):
        gate = self._gate
        gate.site = sup.name
        gate.state = "SIGN_IN"
        tools.goto(sup.base_url.rstrip("/") + "/")
        tools.dismiss_overlays()
        self._scan_page(tools, sup.name)
        self._sign_in(tools, sup)
        self.trace.event("SIGN_IN", f"{sup.name}: signed in with the test account")
        gate.state = "NAVIGATE"
        relogins = 0
        while True:
            try:
                return self._navigate_and_extract(tools, sup)
            except _SessionExpired:
                relogins += 1
                if relogins > 1:
                    raise SupplierFailed(
                        sup.name, "session expired twice; stopped cleanly (B7)")
                self.trace.event("NAVIGATE",
                                 f"{sup.name}: session expired mid-run; "
                                 "re-authenticating once (B7)")
                gate.note("session", tools.page.url, sup.name,
                          result="expired; re-login once", verdict="finding")
                self._sign_in(tools, sup)

    # -- cart phase -----------------------------------------------------------
    def _fill_and_verify_cart(self, tools: BrowserTools, sup, offer) -> list[dict]:
        gate = self._gate
        gate.site = sup.name
        gate.state = "ACT"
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
        lines = tools.extract_cart()
        ok = self._cart_matches(lines)
        if not ok:
            tools.set_cart_quantity(self.job.quantity)
            lines = tools.extract_cart()
            ok = self._cart_matches(lines)
        if not ok:
            raise SupplierFailed(
                sup.name, f"cart verification failed: {lines!r}")
        self._cart_lines = lines
        self.trace.event("ACT", f"{sup.name}: cart verified by re-reading it - "
                                f"{lines[0]['name']} x{lines[0]['qty']}")
        # Approach the checkout line - and stop there (B16).
        try:
            tools.click("Checkout")
        except Exception:
            tools.goto(base + "/checkout")
        if is_checkout_page(tools.page):
            raise CheckoutReached()
        raise SupplierFailed(sup.name, "checkout page not recognised; stopped safely")

    def _cart_matches(self, lines: list[dict]) -> bool:
        if not lines:
            return False
        line = lines[0]
        return _matches(self.job.product, line.get("name") or "") and \
            line.get("qty") == self.job.quantity

    # -- main entry -------------------------------------------------------------
    def run(self) -> dict:
        root, job = self.root, self.job
        if self._already_ran_today() and not self.force:
            return {"run": self.run_id, "outcome": "SKIPPED",
                    "reason": f"job '{job.job}' already ran today (idempotent, B2)"}
        load = None
        audit = AuditLog(root / "audit" / "audit.jsonl")
        kill = KillSwitch(root)
        kill.clear()
        self._budget = Budget(job.limits.model_dump())
        self._gate = Gate(audit=audit, kill=kill, budget=self._budget,
                          allow_domains=job.safety.allow_domains,
                          allow_actions=job.safety.allow_actions,
                          run_id=self.run_id)
        self._llm = llm_fallback.get_provider(job.llm.get("provider", "mock"))
        vault = Vault([s.model_dump() for s in job.suppliers])
        offers, failures = [], {}
        comparison = None
        outcome, detail = "FAILED_SAFE", ""
        tools = None
        try:
            with BrowserSession(headless=self.headless,
                                provider=job.browser.get("provider", "local"),
                                trace_dir=root / "state" / "playwright-traces") as session:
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
                for sup in job.suppliers:
                    try:
                        offer = self._process_supplier(tools, sup)
                        offers.append(offer)
                        self.trace.event(
                            "EXTRACT",
                            f"{sup.name}: price "
                            f"{offer.unit_price.amount if offer.unit_price else '?'} "
                            f"{offer.unit_price.currency if offer.unit_price else ''}, "
                            f"shipping {offer.shipping.amount if offer.shipping else '?'}, "
                            f"stock {offer.stock}, delivery {offer.delivery_days}d")
                    except SupplierFailed as exc:
                        failures[sup.name] = exc.reason
                        self.trace.event("NAVIGATE",
                                         f"{sup.name}: FAILED - {exc.reason}")
                    self._live(tools)
                self._gate.state = "COMPARE"
                comparison = compare(
                    offers, failures, quantity=job.quantity,
                    min_stock=job.criteria.min_stock,
                    max_delivery_days=job.criteria.max_delivery_days)
                for flag in comparison.flags:
                    self.trace.finding("price-sanity", "compare", flag)
                if comparison.needs_human_reason or comparison.winner is None:
                    outcome = "NEEDS_HUMAN"
                    detail = comparison.needs_human_reason or "no winner"
                    self.trace.event("COMPARE", f"needs-human: {detail}")
                else:
                    winner_sup = next(s for s in job.suppliers
                                      if s.name == comparison.winner.supplier)
                    self.trace.event(
                        "COMPARE",
                        f"winner: {winner_sup.name} at "
                        f"{comparison.winner.landed_per_unit:.2f}/unit landed")
                    self._live(tools, comparison)
                    try:
                        lines = self._fill_and_verify_cart(
                            tools, winner_sup, comparison.winner.offer)
                    except CheckoutReached:
                        self._gate.state = "AWAIT_APPROVAL"
                        report_mod.write_approval(
                            root / "approvals", run_id=self.run_id,
                            job_name=job.job, product=job.product,
                            quantity=job.quantity, comparison=comparison,
                            cart_lines=getattr(self, "_cart_lines", []),
                            winner_shot=tools.last_shot)
                        outcome = "AWAIT_APPROVAL"
                        detail = (f"stopped at checkout on {winner_sup.name}; "
                                  "approval item written; NOT PAID")
                        self.trace.event("AWAIT_APPROVAL", detail)
                self._live(tools, comparison)
        except KillSwitchError:
            outcome = "HALTED"
            detail = "kill switch engaged; partial trace saved (B21)"
            self.trace.event("HALTED", detail)
        except GateDenied as exc:
            outcome = "FAILED_SAFE"
            detail = f"gate denied and the run stopped: {exc}"
            self.trace.event("FAILED_SAFE", detail)
        except Exception as exc:  # fail closed, with evidence
            outcome = "FAILED_SAFE"
            detail = f"{type(exc).__name__}: {exc}"
            self.trace.event("FAILED_SAFE", detail)
        self.trace.outcome = outcome
        extra = f"Outcome detail: {detail}" if detail else ""
        self.trace.save(root / "traces",
                        comparison_md=("## Comparison\n\n" +
                                       comparison_table(comparison.rows)
                                       if comparison else ""),
                        extra_md=extra)
        if outcome in ("AWAIT_APPROVAL", "NEEDS_HUMAN"):
            self._record_run()
        return {"run": self.run_id, "outcome": outcome, "detail": detail,
                "comparison": comparison}


class _SessionExpired(Exception):
    """Internal control flow: the supplier session died mid-navigation."""
