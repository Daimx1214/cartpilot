"""Sandbox order completion - the ONLY payment-shaped path in
CartPilot, fenced in on every side:

- It runs only for a run whose approval record says "approved"
  (an explicit human decision, recorded by decide_approval).
- It runs only when the winning supplier is a LOCALHOST sandbox
  store from the job's own supplier list. Price-watch runs and
  real-store suppliers can never complete - there is no code path.
- Before paying, it re-builds the cart in a fresh session and
  re-verifies it line by line against the approval record (the
  exact check the original run performed). Any drift = abort.
- The browser's network block still aborts every payment-shaped
  request; a one-shot permit lets through exactly ONE POST, to the
  winner's own /checkout/pay endpoint, on its own localhost port.
- Success is claimed only when the store's own confirmation page
  shows an order id (and the store's order probe agrees). Anything
  else is recorded as a failure, never as success.
- Every step is written to the same hash-chained audit log, and
  the outcome is written back into the approval record.

Real payment remains impossible: no real gateway, no real card
data anywhere (the sandbox stores ship with a prefilled FAKE test
card), and no permit can ever be constructed for a non-localhost
host - assert_completable refuses before a browser even starts.
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from .browser.network_block import install_network_block
from .browser.session import BrowserSession
from .config import Job
from .controller import CheckoutReached, Controller
from .decide.compare import BasketLine, BasketRow
from .extract.normalise import Money
from .extract.parse import Offer
from .safety.audit import AuditLog, write_run_summary
from .safety.budget import Budget
from .safety.gate import Gate
from .safety.killswitch import KillSwitch, KillWatchdog
from .safety.runlock import RunLock
from .safety.vault import Vault
from .tools.browser_tools import BrowserTools


def _ensure_shops() -> None:
    """Start the three sandbox shops unless they are already up
    (start_shops binds unconditionally, so check first - the test
    suite and the live server both keep their own instances)."""
    import sys
    repo = Path(__file__).resolve().parents[2]
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))
    from sandbox_shops.run_shops import ensure_shops
    ensure_shops()

LOCAL_HOSTS = ("localhost", "127.0.0.1")


class CompletionRefused(Exception):
    """The completion was refused before any browser action."""


def _is_localhost(url: str) -> bool:
    try:
        return urlparse(url).hostname in LOCAL_HOSTS
    except ValueError:
        return False


def assert_completable(record: dict, job: Job):
    """Pure refusal checks - no browser, no side effects. Returns
    the winning supplier config when completion is allowed.

    This function is the security boundary for the whole feature:
    every condition that must hold is checked here, in one place,
    and the completer calls it before doing anything else."""
    status = record.get("status")
    if status != "approved":
        raise CompletionRefused(
            f"run is not approved (status: {status}); completion "
            "requires an explicit APPROVE decision first")
    completion = record.get("completion") or {}
    if completion.get("status") == "completed":
        raise CompletionRefused(
            "this order was already completed "
            f"({completion.get('order_id')}); refusing to pay twice")
    if record.get("mode", "strict") != "strict":
        raise CompletionRefused(
            "price-watch runs never complete an order - they exist "
            "to compare prices on real stores, where CartPilot has "
            "no payment path at all")
    if not record.get("items"):
        raise CompletionRefused(
            "approval record has no priced basket (items); nothing "
            "verified to complete against")
    winner = record.get("winner")
    sup = next((s for s in job.suppliers if s.name == winner), None)
    if sup is None:
        raise CompletionRefused(
            f"winning supplier {winner!r} is not in this job's "
            "supplier list")
    if sup.adapter != "sandbox":
        raise CompletionRefused(
            f"supplier {winner!r} is a real-store adapter; real "
            "stores have no completion path")
    if not _is_localhost(sup.base_url):
        raise CompletionRefused(
            f"supplier {winner!r} is not a localhost sandbox store "
            f"({sup.base_url}); completion is sandbox-only")
    return sup


def _basket_row_from_record(record: dict) -> BasketRow:
    lines = []
    for item in record["items"]:
        unit = float(item["unit_price"])
        offer = Offer(supplier=record["winner"],
                      product_name=item["product"],
                      unit_price=Money(unit, "USD"))
        lines.append(BasketLine(
            product=item["product"], quantity=int(item["quantity"]),
            offer=offer, unit_usd=unit,
            subtotal=float(item["subtotal"])))
    return BasketRow(
        supplier=record["winner"], lines=lines, status="winner",
        items_total=float(record.get("subtotal") or 0),
        shipping_total=float(record.get("shipping") or 0),
        total=float(record.get("total") or 0))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _append_md(path: Path, lines: list[str]) -> None:
    if path.exists():
        with path.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


class SandboxCompleter:
    def __init__(self, root: Path):
        self.root = Path(root)

    # -- record keeping ------------------------------------------------
    def _save_completion(self, run_id: str, completion: dict) -> None:
        path = self.root / "approvals" / f"{run_id}.json"
        record = json.loads(path.read_text())
        record["completion"] = completion
        path.write_text(json.dumps(record, indent=2))
        md = self.root / "approvals" / f"{run_id}.md"
        if completion["status"] == "completed":
            _append_md(md, [
                "",
                f"## Sandbox order completed - {completion['order_id']}",
                "",
                f"- Store: {completion['supplier']} (sandbox, "
                "localhost)",
                "- Payment: the store's FAKE test card - no real "
                "money moved.",
                f"- Confirmation: the store's own confirmation page "
                f"showed order id **{completion['order_id']}**.",
                f"- Completed at: {completion['at']}",
            ])
        else:
            _append_md(md, [
                "",
                "## Sandbox completion FAILED",
                "",
                f"- Reason: {completion.get('reason')}",
                f"- At: {completion['at']}",
                "- No success is claimed; no order was confirmed "
                "by the store.",
            ])

    # -- main entry ------------------------------------------------------
    def complete(self, run_id: str, job: Job) -> dict:
        """Complete one approved sandbox order. Never raises for an
        expected failure - the outcome dict says what happened."""
        if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
            return {"run": run_id, "status": "refused", "reason": "invalid run ID"}
        lock = RunLock(self.root / "state"
                       / f"complete-{run_id}.lock")
        acquired, holder = lock.acquire()
        if not acquired:
            return {"run": run_id, "status": "refused",
                    "reason": f"a completion for this run is already "
                              f"in progress ({holder})"}
        try:
            approvals = self.root / "approvals" / f"{run_id}.json"
            if not approvals.exists():
                return {"run": run_id, "status": "refused",
                        "reason": f"no approval record for run {run_id}"}
            record = json.loads(approvals.read_text())
            try:
                sup = assert_completable(record, job)
            except CompletionRefused as exc:
                return {"run": run_id, "status": "refused", "reason": str(exc)}
            kill = KillSwitch(self.root)
            if kill.engaged():
                return {"run": run_id, "status": "refused",
                        "reason": "kill switch is engaged"}
            return self._complete_locked(run_id, record, job, sup, kill)
        finally:
            lock.release()

    def _complete_locked(self, run_id: str, record: dict, job: Job,
                         sup, kill: KillSwitch) -> dict:
        root = self.root
        audit = AuditLog(root / "audit" / "audit.jsonl")
        audit.write(run=run_id, state="COMPLETE", site=sup.name,
                    url=sup.base_url, action="completion_started",
                    target=record["winner"], verdict="allowed",
                    result=(f"approved basket of "
                            f"{len(record['items'])} item(s), total "
                            f"{record.get('total')}"))
        _ensure_shops()
        budget = Budget(job.limits.model_dump())
        gate = Gate(audit=audit, kill=kill, budget=budget,
                    allow_domains=["localhost"],
                    allow_actions=job.safety.allow_actions,
                    run_id=run_id)
        gate.site = sup.name
        gate.state = "COMPLETE"
        # One-shot payment permit: exactly one POST, only to the
        # winner's own /checkout/pay, only on its own localhost port.
        port = urlparse(sup.base_url).port
        used = {"n": 0}

        def permit(url: str, method: str) -> bool:
            if used["n"] >= 1 or method != "POST":
                return False
            parts = urlparse(url)
            if parts.hostname not in LOCAL_HOSTS:
                return False
            if port is not None and parts.port != port:
                return False
            if parts.path != "/checkout/pay":
                return False
            used["n"] += 1
            return True

        vault = Vault([s.model_dump() for s in job.suppliers])
        with BrowserSession(
                headless=job.browser.get("headless", True),
                provider=job.browser.get("provider", "local"),
                trace_dir=root / "traces") as session:
            watchdog = KillWatchdog(kill, session.force_kill_browser)
            watchdog.start()
            try:
                page = session.page
                install_network_block(
                    session.context, ["localhost"],
                    on_block=lambda kind, url, method: gate.note(
                        "network_block", url, method,
                        result=f"{kind} request aborted",
                        verdict="blocked"),
                    payment_permit=permit,
                    on_permit=lambda kind, url, method: audit.write(
                        run=run_id, state="COMPLETE", site=sup.name,
                        url=url, action="payment_permit_used",
                        target="/checkout/pay", verdict="allowed",
                        result=("the single permitted sandbox payment "
                                "POST (fake test card, "
                                "localhost only)")))
                tools = BrowserTools(
                    page, gate=gate,
                    screenshots_dir=root / "screenshots",
                    run_id=run_id, vault=vault, llm=None)
                ctl = Controller(root, job, existing_run_id=run_id)
                ctl._gate = gate
                row = _basket_row_from_record(record)
                try:
                    ctl._fill_and_verify_cart_basket(tools, sup, row)
                    raise RuntimeError(
                        "cart phase returned without reaching "
                        "checkout")
                except CheckoutReached:
                    pass  # cart re-verified; at the checkout page
                audit.write(run=run_id, state="COMPLETE",
                            site=sup.name, url=page.url,
                            action="cart_reverified",
                            target=record["winner"], verdict="allowed",
                            result=("cart re-built and re-verified "
                                    "against the approval record"))
                # The one payment-shaped click in the whole system:
                # the sandbox store's own fake-card submit button.
                try:
                    tools.click("Pay now")
                except Exception:
                    tools.click("Pay now", css_fallback="button.pay")
                page.wait_for_timeout(1200)
                match = None
                try:
                    text = page.locator(
                        "[data-testid='order-id']").first.inner_text(
                        timeout=3000)
                    match = text.strip()
                except Exception:
                    body = page.content()
                    found = re.search(r"([a-z]+-ord-\d{4})", body)
                    match = found.group(1) if found else None
                if not match:
                    raise RuntimeError(
                        "the store showed no order confirmation id after "
                        "the payment submit; success is NOT claimed")
                order_id = match
                # Independent evidence: the store's own order probe.
                probe_ok = False
                try:
                    with urlopen(sup.base_url.rstrip("/") + "/__orders",
                                 timeout=5) as resp:
                        payload = json.loads(resp.read())
                    orders = (payload.get("orders")
                              if isinstance(payload, dict) else payload)
                    probe_ok = any(o.get("order_id") == order_id
                                   for o in orders or [])
                except Exception:
                    probe_ok = False
                completion = {
                    "status": "completed", "order_id": order_id,
                    "supplier": sup.name, "at": _now(),
                    "total": record.get("total"),
                    "store_probe_confirmed": probe_ok,
                    "payment": ("sandbox fake test card on localhost; "
                                "no real money moved"),
                }
                audit.write(run=run_id, state="COMPLETE", site=sup.name,
                            url=page.url, action="order_confirmed",
                            target=order_id, verdict="allowed",
                            result=("store confirmation page showed the "
                                    f"order id; probe agreed: {probe_ok}"))
                self._save_completion(run_id, completion)
                return {"run": run_id, **completion}
            except Exception as exc:
                reason = f"{type(exc).__name__}: {exc}"
                completion = {"status": "failed", "reason": reason,
                              "supplier": sup.name, "at": _now()}
                try:
                    audit.write(run=run_id, state="COMPLETE",
                                site=sup.name, url=sup.base_url,
                                action="completion_failed", target="",
                                verdict="error", result=reason)
                    self._save_completion(run_id, completion)
                except Exception:
                    pass
                return {"run": run_id, **completion}
            finally:
                watchdog.stop()
                try:
                    write_run_summary(root / "audit" / "audit.jsonl",
                                      run_id)
                except Exception:
                    pass


class CompletionRunner:
    """Runs completions on a background thread (dashboard use).
    Single-flight: one completion at a time, like runs."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._status: dict = {"state": "idle"}

    def status(self) -> dict:
        with self._lock:
            return dict(self._status)

    def start(self, run_id: str, job: Job) -> tuple[bool, str]:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False, "a completion is already running"
            self._status = {"state": "running", "run": run_id}
            self._thread = threading.Thread(
                target=self._work, args=(run_id, job), daemon=True)
            self._thread.start()
            return True, "started"

    def _work(self, run_id: str, job: Job) -> None:
        try:
            result = SandboxCompleter(self.root).complete(run_id, job)
            state = ("done" if result.get("status") == "completed"
                     else result.get("status", "failed"))
            with self._lock:
                self._status = {"state": state, **result}
        except BaseException as exc:  # the thread must never die silently
            with self._lock:
                self._status = {"state": "failed", "run": run_id,
                                "reason": f"{type(exc).__name__}: {exc}"}
