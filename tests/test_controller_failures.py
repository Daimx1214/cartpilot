"""Controller failure modes: isolation, budgets, kill-at-start,
idempotency records, run lock, cart mismatch, unrecognised checkout."""
import json
import os
import time

import pytest

from cartpilot.config import Criteria, Job, Limits, SupplierCfg
from cartpilot.controller import Controller
from cartpilot.errors import CartMismatch, CheckoutNotRecognised
from cartpilot.extract.normalise import Money
from cartpilot.extract.parse import Offer
from cartpilot.safety.audit import AuditLog
from cartpilot.safety.budget import Budget
from cartpilot.safety.gate import Gate
from cartpilot.safety.killswitch import KillSwitch

pytestmark = pytest.mark.browser

SHOP_A = SupplierCfg(name="shop-a", base_url="http://localhost:8101")
SHOP_B = SupplierCfg(name="shop-b", base_url="http://localhost:8102")
SHOP_DOWN = SupplierCfg(name="shop-down", base_url="http://localhost:8999")


def _job(*suppliers, **kw):
    return Job(job="test-job", product="USB-C cable 2m", quantity=20,
               suppliers=list(suppliers),
               criteria=Criteria(rank_by="landed_cost_per_unit",
                                 min_stock=20, max_delivery_days=7),
               **kw)


def test_one_supplier_down_run_still_completes(tmp_path):
    """C2 regression: a dead supplier is recorded and skipped; the run
    compares and completes with the suppliers that answered."""
    res = Controller(tmp_path, _job(SHOP_A, SHOP_DOWN, SHOP_B),
                     force=True).run()
    assert res["outcome"] == "AWAIT_APPROVAL"
    rows = {r.supplier: r for r in res["comparison"].rows}
    assert rows["shop-down"].status == "failed"
    assert rows["shop-down"].reason  # a reason is on the record
    assert res["comparison"].winner.supplier == "shop-a"
    trace = (tmp_path / "traces" / f"{res['run']}.md").read_text()
    assert "shop-down: FAILED" in trace


def test_budget_exhaustion_is_per_supplier(tmp_path):
    """Budget exhaustion fails that supplier, not the run: the second
    supplier is still attempted, and only with ALL suppliers failed
    does the run end FAILED_SAFE."""
    job = _job(SHOP_A, SHOP_B, limits=Limits(max_steps_per_site=2))
    res = Controller(tmp_path, job, force=True).run()
    assert res["outcome"] == "FAILED_SAFE"
    assert "all suppliers failed" in res["detail"]
    trace = (tmp_path / "traces" / f"{res['run']}.md").read_text()
    assert "shop-a: FAILED" in trace and "shop-b: FAILED" in trace
    assert "BudgetExceeded" in trace


def test_kill_switch_engaged_at_start_refuses_run(tmp_path):
    """M4: a pre-existing STOP file is an instruction, not debris.
    The run refuses, records HALTED in trace + audit, and never opens
    a browser or contacts a supplier."""
    (tmp_path / ".cartpilot-stop").write_text("STOP\n")
    res = Controller(tmp_path, _job(SHOP_A), force=True).run()
    assert res["outcome"] == "HALTED"
    trace = (tmp_path / "traces" / f"{res['run']}.md").read_text()
    assert "already engaged" in trace
    audit = (tmp_path / "audit" / "audit.jsonl").read_text()
    assert '"verdict": "killed"' in audit
    assert not (tmp_path / "screenshots").exists()  # browser never opened


def test_skipped_run_is_recorded(tmp_path):
    """Idempotent no-op runs still leave a trace and an audit line."""
    first = Controller(tmp_path, _job(SHOP_A), force=True).run()
    assert first["outcome"] == "AWAIT_APPROVAL"
    second = Controller(tmp_path, _job(SHOP_A), force=False).run()
    assert second["outcome"] == "SKIPPED"
    trace = tmp_path / "traces" / f"{second['run']}.md"
    assert trace.exists() and "already ran today" in trace.read_text()
    audit = (tmp_path / "audit" / "audit.jsonl").read_text()
    assert '"verdict": "skipped"' in audit


def test_run_lock_refuses_second_run(tmp_path):
    state = tmp_path / "state"
    state.mkdir(parents=True)
    (state / "run.lock").write_text(json.dumps(
        {"pid": os.getppid(), "ts": time.time()}))  # a live, other PID
    res = Controller(tmp_path, _job(SHOP_A), force=True).run()
    assert res["outcome"] == "FAILED_SAFE"
    assert "run lock" in res["detail"]
    # The refusal is a record in the audit log too, not only the
    # trace (SAFETY.md): a denied run is as visible as a completed one.
    audit = (tmp_path / "audit" / "audit.jsonl").read_text()
    assert '"verdict": "denied"' in audit and "run lock" in audit


def test_stale_lock_is_taken_over(tmp_path):
    """A lock whose owner is DEAD must not brick later runs (takeover
    is by dead PID only, never by age): the run proceeds past the
    lock (and is then refused by the STOP file, which proves the
    lock was taken over)."""
    state = tmp_path / "state"
    state.mkdir(parents=True)
    (state / "run.lock").write_text(json.dumps(
        {"pid": 999999, "ts": time.time()}))
    (tmp_path / ".cartpilot-stop").write_text("STOP\n")
    res = Controller(tmp_path, _job(SHOP_A), force=True).run()
    assert res["outcome"] == "HALTED"


def test_refused_run_preserves_other_runs_trace(tmp_path):
    from cartpilot.safety.runlock import RunLock

    first = Controller(tmp_path, _job(SHOP_A), force=True)
    second = Controller(tmp_path, _job(SHOP_A), force=True)
    lock = RunLock(tmp_path / "state" / "run.lock")
    assert lock.acquire() == (True, "")
    try:
        assert second.run()["outcome"] == "FAILED_SAFE"
    finally:
        lock.release()

    (tmp_path / ".cartpilot-stop").write_text("STOP\n")
    assert first.run()["outcome"] == "HALTED"
    for controller, outcome in ((first, "HALTED"), (second, "FAILED_SAFE")):
        trace = tmp_path / "traces" / f"{controller.run_id}.json"
        assert json.loads(trace.read_text())["outcome"] == outcome


# -- cart phase, driven with stub tools --------------------------------

class _FakeLocator:
    def count(self):
        return 0

    def first(self):
        return self


class _FakePage:
    url = "http://localhost:8101/cart"

    def locator(self, *a, **k):
        return _FakeLocator()

    def get_by_role(self, *a, **k):
        return _FakeLocator()

    def inner_text(self, *a, **k):
        return ""


class _StubTools:
    def __init__(self, cart_lines):
        self.page = _FakePage()
        self._lines = cart_lines
        self.last_shot = ""

    def goto(self, url):
        pass

    def dismiss_overlays(self):
        return []

    def click(self, *a, **k):
        raise RuntimeError("no such control")

    def extract_cart(self):
        return self._lines

    def page_html(self):
        return ""

    def page_text(self):
        return ""


def _controller_with_gate(tmp_path):
    c = Controller(tmp_path, _job(SHOP_A), force=True)
    audit = AuditLog(tmp_path / "audit.jsonl")
    c._gate = Gate(audit=audit, kill=KillSwitch(tmp_path),
                   budget=Budget({}), allow_domains=["localhost"],
                   allow_actions=["goto", "click", "type", "select",
                                  "scroll", "screenshot", "extract",
                                  "add_to_cart"], run_id=c.run_id)
    return c


def _offer():
    return Offer(supplier="shop-a", product_name="USB-C Cable 2m Braided",
                 unit_price=Money(3.40, "USD"),
                 shipping=Money(14.50, "USD"), stock=120, delivery_days=3)


def test_cart_mismatch_ends_needs_human_no_silent_retry(tmp_path):
    """M2(c)/W7: the cart re-read shows qty 0 - the fill raises
    CartMismatch (a NeedsHuman) instead of quietly fixing the qty."""
    c = _controller_with_gate(tmp_path)
    c._find_product_link = lambda tools, sup: True
    tools = _StubTools([{"name": "USB-C Cable 2m Braided", "qty": 0,
                         "unit_price": Money(3.40, "USD")}])
    tools.add_to_cart = lambda qty: 1
    with pytest.raises(CartMismatch):
        c._fill_and_verify_cart(tools, SHOP_A, _offer())


def test_cart_check_catches_price_and_extra_lines(tmp_path):
    c = _controller_with_gate(tmp_path)
    good = [{"name": "USB-C Cable 2m Braided", "qty": 20,
             "unit_price": Money(3.40, "USD")}]
    assert c._cart_check(good, _offer()) == []
    wrong_price = [dict(good[0], unit_price=Money(9.99, "USD"))]
    assert any("price" in p for p in c._cart_check(wrong_price, _offer()))
    extra = good + [{"name": "HDMI Cable 2m", "qty": 1,
                     "unit_price": Money(4.90, "USD")}]
    assert c._cart_check(extra, _offer()) != []


def test_unrecognised_checkout_parks_verified_cart(tmp_path):
    """A verified cart whose checkout page is not recognised raises
    CheckoutNotRecognised carrying the verified lines, so the run can
    park the work in an approval item instead of FAILED_SAFE."""
    c = _controller_with_gate(tmp_path)
    c._find_product_link = lambda tools, sup: True
    tools = _StubTools([{"name": "USB-C Cable 2m Braided", "qty": 20,
                         "unit_price": Money(3.40, "USD")}])
    tools.add_to_cart = lambda qty: 1
    with pytest.raises(CheckoutNotRecognised) as excinfo:
        c._fill_and_verify_cart(tools, SHOP_A, _offer())
    assert excinfo.value.cart_lines[0]["qty"] == 20
