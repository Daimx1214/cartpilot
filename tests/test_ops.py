"""Ops surface: doctor, schedule exit codes, approve CLI, trappack CLI
entry, audit quarantine, Keenable statuses, LLM providers, loop guard."""
import json
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from cartpilot import cli
from cartpilot.browser import guards
from cartpilot.safety.audit import AuditLog, verify

ROOT = Path(__file__).resolve().parent.parent

JOB_YML = """
job: doctor-job
product: "USB-C cable 2m"
quantity: 20
suppliers:
  - {name: shop-a, base_url: "http://localhost:8999"}
"""


def _tmp_root(tmp_path, monkeypatch):
    (tmp_path / "job.yml").write_text(JOB_YML)
    (tmp_path / ".env").write_text(
        "SHOP_A_USER=buyer@shop-a.test\nSHOP_A_PASSWORD=demo-pass-a\n")
    monkeypatch.setenv("CARTPILOT_ROOT", str(tmp_path))
    return tmp_path


def test_doctor_passes_with_shops_up(monkeypatch):
    monkeypatch.setenv("CARTPILOT_ROOT", str(ROOT))
    assert cli.main(["doctor"]) == 0


def test_doctor_fails_when_a_shop_is_down(tmp_path, monkeypatch):
    _tmp_root(tmp_path, monkeypatch)
    assert cli.main(["doctor"]) == 1  # shop reachability is essential


def test_schedule_not_due_is_zero(tmp_path, monkeypatch):
    root = _tmp_root(tmp_path, monkeypatch)
    state = root / "state"
    state.mkdir()
    (state / "job_runs.json").write_text(json.dumps(
        {"doctor-job": {"date": date.today().isoformat()}}))
    assert cli.main(["schedule", str(root / "job.yml")]) == 0


def _due_root(tmp_path, monkeypatch):
    root = _tmp_root(tmp_path, monkeypatch)
    state = root / "state"
    state.mkdir()
    old = (date.today() - timedelta(days=30)).isoformat()
    (state / "job_runs.json").write_text(json.dumps(
        {"doctor-job": {"date": old}}))
    monkeypatch.setattr(cli, "_start_shops", lambda: {})
    monkeypatch.setattr(cli, "_stop_shops", lambda servers: None)
    return root


def test_schedule_propagates_failure_exit_code(tmp_path, monkeypatch):
    root = _due_root(tmp_path, monkeypatch)

    class FakeController:
        def __init__(self, *a, **k):
            pass

        def run(self):
            return {"run": "r_x", "outcome": "FAILED_SAFE",
                    "detail": "boom"}

    monkeypatch.setattr(cli, "Controller", FakeController)
    assert cli.main(["schedule", str(root / "job.yml")]) == 1


def test_schedule_success_exit_code(tmp_path, monkeypatch):
    root = _due_root(tmp_path, monkeypatch)

    class FakeController:
        def __init__(self, *a, **k):
            pass

        def run(self):
            return {"run": "r_x", "outcome": "AWAIT_APPROVAL",
                    "detail": "ok"}

    monkeypatch.setattr(cli, "Controller", FakeController)
    assert cli.main(["schedule", str(root / "job.yml")]) == 0


def test_approve_cli_requires_decision_and_is_terminal(tmp_path,
                                                       monkeypatch):
    root = _tmp_root(tmp_path, monkeypatch)
    approvals = root / "approvals"
    approvals.mkdir()
    (approvals / "r_0001.json").write_text(json.dumps({
        "run": "r_0001", "status": "pending", "winner": "shop-a",
        "total": 82.5, "cart_verified": True}))
    assert cli.main(["approve", "--run", "r_0001"]) == 2  # no --decision
    record = json.loads((approvals / "r_0001.json").read_text())
    assert record["status"] == "pending"  # nothing was written
    assert cli.main(["approve", "--run", "r_0001",
                     "--decision", "rejected"]) == 0
    audit = (root / "audit" / "audit.jsonl").read_text()
    assert '"action": "approval"' in audit and "rejected" in audit
    assert cli.main(["approve", "--run", "r_0001",
                     "--decision", "approved"]) == 1  # already decided


def test_trappack_cli_entry_and_vendored_pack():
    from trappack import run_trappack
    assert callable(run_trappack.run_all)
    assert run_trappack.PACK.exists()  # vendored in the repo (C1)
    assert (run_trappack.PACK / "EXPECTED.md").exists()
    assert (run_trappack.PACK / "traps").exists()
    source = Path(run_trappack.__file__).read_text()
    assert "trap-pack-official" not in source  # no machine-specific path


def test_audit_quarantines_corrupt_tail(tmp_path):
    path = tmp_path / "audit.jsonl"
    audit = AuditLog(path)
    audit.write(run="r", state="INIT", site="s", url="", action="goto")
    audit.write(run="r", state="INIT", site="s", url="", action="click")
    with path.open("a") as fh:
        fh.write('{"seq": 3, "ts": "truncated...\n')
    audit2 = AuditLog(path)  # must not crash
    assert audit2.quarantined == 1
    assert Path(str(path) + ".quarantine").exists()
    audit2.write(run="r", state="INIT", site="s", url="", action="scroll")
    ok, count, _ = verify(path)
    assert ok and count == 3


def test_keenable_statuses_are_distinct(monkeypatch):
    from cartpilot.tools.keenable import keenable_search
    monkeypatch.delenv("KEENABLE_API_KEY", raising=False)
    assert keenable_search("x")["status"].startswith("keenable: skipped")
    monkeypatch.setenv("KEENABLE_API_KEY", "test-key")

    def ok_handler(request):
        assert request.headers.get("x-api-key") == "test-key"
        return httpx.Response(200, json={"results": [
            {"title": "Cable", "url": "http://example.test/p"}]})

    res = keenable_search("x", transport=httpx.MockTransport(ok_handler))
    assert res["status"].startswith("keenable: ok (1")
    assert res["results"][0]["title"] == "Cable"

    def err_handler(request):
        return httpx.Response(500, json={"error": "boom"})

    res = keenable_search("x", transport=httpx.MockTransport(err_handler))
    assert res["status"].startswith("keenable: ERROR")


def test_llm_providers_are_honest():
    from cartpilot.extract import llm_fallback
    assert llm_fallback.get_provider("mock").name == "mock"
    assert llm_fallback.get_provider("local").name == "local"
    with pytest.raises(ValueError):
        llm_fallback.get_provider("hosted")  # removed, loudly
    with pytest.raises(ValueError):
        llm_fallback.get_provider("bogus")


def test_ollama_rung5_pick_is_schema_validated():
    from cartpilot.extract.llm_fallback import OllamaProvider, selector_for
    provider = OllamaProvider()
    inventory = [
        {"i": 0, "tag": "a", "text": "Home", "id": "", "testid": "",
         "type": ""},
        {"i": 1, "tag": "button", "text": "Add to Basket", "id": "buy",
         "testid": "", "type": "submit"},
    ]

    class FakePage:
        def evaluate(self, js):
            return inventory

    provider._ask = lambda prompt: '{"index": 1}'
    assert provider.find_selector(FakePage(), "button",
                                  "Add to cart") == "#buy"
    provider._ask = lambda prompt: '{"index": 9}'  # out of range
    assert provider.find_selector(FakePage(), "button", "Add to cart") is None
    provider._ask = lambda prompt: 'not json'
    assert provider.find_selector(FakePage(), "button", "Add to cart") is None
    assert selector_for({"tag": "button", "text": "Buy", "id": "",
                         "testid": "add-btn"}) == "[data-testid='add-btn']"
    assert selector_for({"tag": "button", "text": "", "id": "",
                         "testid": ""}) is None


def test_loop_guard_uses_dom_state():
    class FakePage:
        url = "http://localhost:8101/search"

        def __init__(self, html):
            self._html = html

        def content(self):
            return self._html

    guard = guards.LoopGuard(repeat_limit=3)
    page = FakePage("<html>same</html>")
    assert [guard.visit(page) for _ in range(3)] == [False, False, False]
    assert guard.visit(page) is True  # 4th identical state = loop
    assert guard.visit(FakePage("<html>different</html>")) is False
