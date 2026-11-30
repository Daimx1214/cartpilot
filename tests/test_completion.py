"""Sandbox completion: the fenced fake-payment path.

Proves, end to end against the real sandbox shops:
- a normal run never places an order (it stops at checkout);
- an APPROVED run completes exactly one sandbox order, confirmed
  by the store itself (order id + the store's order probe);
- a REJECTED run can never complete;
- completion refuses twice-paying, price-watch runs, real-store
  adapters and unapproved runs - before any browser starts."""
import json
import urllib.request
from pathlib import Path

import pytest

from cartpilot.complete import (CompletionRefused, SandboxCompleter,
                                assert_completable)
from cartpilot.config import (Criteria, ItemCfg, Job, SupplierCfg,
                              load_job)
from cartpilot.controller import Controller
from cartpilot.report.report import decide_approval
from cartpilot.safety.audit import AuditLog

REPO = Path(__file__).resolve().parent.parent
SUPPLIERS = [
    SupplierCfg(name="shop-a", base_url="http://localhost:8101"),
    SupplierCfg(name="shop-b", base_url="http://localhost:8102"),
    SupplierCfg(name="shop-c", base_url="http://localhost:8103"),
]
ITEMS = [ItemCfg(product="USB-C cable 2m", quantity=20),
         ItemCfg(product="HDMI cable 2m", quantity=10)]


def _job():
    return Job(job="basket-test", items=ITEMS, suppliers=SUPPLIERS,
               criteria=Criteria(rank_by="landed_cost_per_unit",
                                 min_stock=1, max_delivery_days=7))


def _orders(port):
    with urllib.request.urlopen(f"http://localhost:{port}/__orders",
                                timeout=5) as resp:
        payload = json.loads(resp.read())
    return payload["orders"] if isinstance(payload, dict) else payload


def _run_basket(tmp_path):
    res = Controller(tmp_path, _job(), force=True).run()
    assert res["outcome"] == "AWAIT_APPROVAL", res
    return res["run"]


# -- pure refusal checks (no browser) ------------------------------------

def _record(**over):
    rec = {"status": "approved", "mode": "strict", "winner": "shop-a",
           "items": [{"product": "USB-C cable 2m", "quantity": 20,
                      "unit_price": 3.40, "subtotal": 68.0}],
           "subtotal": 68.0, "shipping": 14.5, "total": 82.5}
    rec.update(over)
    return rec


def test_refuses_unapproved_and_rejected():
    job = load_job(REPO / "job.yml")
    for status in ("pending", "rejected"):
        with pytest.raises(CompletionRefused):
            assert_completable(_record(status=status), job)


def test_refuses_price_watch_and_real_adapters():
    pw = load_job(REPO / "job-pricewatch.yml")
    with pytest.raises(CompletionRefused):
        assert_completable(_record(mode="price_watch",
                                   winner="saucedemo"), pw)


def test_refuses_already_completed():
    job = load_job(REPO / "job.yml")
    with pytest.raises(CompletionRefused):
        assert_completable(
            _record(completion={"status": "completed",
                                "order_id": "shopa-ord-0001"}), job)


def test_completion_rechecks_approval_after_acquiring_lock(tmp_path, monkeypatch):
    from cartpilot.safety.runlock import RunLock

    approvals = tmp_path / "approvals"
    approvals.mkdir()
    path = approvals / "r_0001.json"
    path.write_text(json.dumps(_record()))
    acquire = RunLock.acquire

    def acquire_after_previous_completion(lock):
        path.write_text(json.dumps(_record(completion={
            "status": "completed", "order_id": "shopa-ord-0001"})))
        return acquire(lock)

    monkeypatch.setattr(RunLock, "acquire", acquire_after_previous_completion)
    completer = SandboxCompleter(tmp_path)

    def unexpected_checkout(*args):
        pytest.fail("a completed order reached checkout again")

    monkeypatch.setattr(completer, "_complete_locked", unexpected_checkout)
    result = completer.complete("r_0001", _job())
    assert result["status"] == "refused"
    assert "already completed" in result["reason"]


def test_refuses_non_localhost_winner():
    from cartpilot.config import Job as J
    job = J(job="t", items=ITEMS, suppliers=[
        SupplierCfg(name="far-shop",
                    base_url="https://example.com")])
    with pytest.raises(CompletionRefused):
        assert_completable(_record(winner="far-shop"), job)


def test_accepts_approved_localhost_basket():
    job = load_job(REPO / "job.yml")
    assert assert_completable(_record(), job).name == "shop-a"


# -- end to end against the sandbox shops ---------------------------------

def test_run_alone_never_places_an_order(tmp_path):
    # The shops are shared state: another actor's APPROVED run may
    # legitimately complete an order while this test runs, so comparing
    # raw order counts false-fails under any concurrent activity. What
    # must never appear is a NEW order carrying THIS run's exact basket
    # (same number of items, same quantities) - that would prove this
    # unapproved run leaked past checkout.
    quantities = sorted(i.quantity for i in ITEMS)

    def _basket_orders(port):
        return [o for o in _orders(port)
                if len(o["cart"]) == len(quantities)
                and sorted(o["cart"].values()) == quantities]

    before = {p: len(_basket_orders(p)) for p in (8101, 8102, 8103)}
    _run_basket(tmp_path)
    after = {p: len(_basket_orders(p)) for p in (8101, 8102, 8103)}
    assert before == after  # stopped at checkout; NOT PAID


def test_approved_basket_completes_with_store_confirmation(tmp_path):
    run = _run_basket(tmp_path)
    record = json.loads(
        (tmp_path / "approvals" / f"{run}.json").read_text())
    # The approval record carries the full priced basket.
    assert record["winner"] == "shop-a"
    assert record["total"] == 146.0
    assert len(record["items"]) == 2
    decide_approval(tmp_path / "approvals", run, "approved",
                    audit=AuditLog(tmp_path / "audit" / "audit.jsonl"))
    before = len(_orders(8101))
    result = SandboxCompleter(tmp_path).complete(run, _job())
    assert result["status"] == "completed", result
    assert result["order_id"].endswith(tuple(f"-ord-{n:04d}"
                                             for n in range(1, 100)))
    assert result["store_probe_confirmed"] is True
    orders = _orders(8101)
    assert len(orders) == before + 1
    assert orders[-1]["order_id"] == result["order_id"]
    saved = json.loads((tmp_path / "approvals" / f"{run}.json").read_text())
    assert saved["completion"]["order_id"] == result["order_id"]
    # And it cannot be paid a second time.
    again = SandboxCompleter(tmp_path).complete(run, _job())
    assert again["status"] == "refused"
    assert len(_orders(8101)) == before + 1
    assert Controller(tmp_path, _job()).run_id == "r_0002"


def test_rejected_basket_never_completes(tmp_path):
    run = _run_basket(tmp_path)
    decide_approval(tmp_path / "approvals", run, "rejected",
                    audit=AuditLog(tmp_path / "audit" / "audit.jsonl"))
    before = {p: len(_orders(p)) for p in (8101, 8102, 8103)}
    result = SandboxCompleter(tmp_path).complete(run, _job())
    assert result["status"] == "refused"
    assert "not approved" in result["reason"]
    assert {p: len(_orders(p)) for p in (8101, 8102, 8103)} == before
