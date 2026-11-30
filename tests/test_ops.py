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


def test_audit_verify_reports_quarantined_corruption(tmp_path,
                                                     monkeypatch, capsys):
    """Verification always surfaces quarantined corruption: corrupt
    the tail, let a later open (the run/approval path) quarantine it,
    and `audit --verify` must then FAIL while naming the quarantine -
    a recovered file is not a pristine file."""
    root = _tmp_root(tmp_path, monkeypatch)
    audit_dir = root / "audit"
    audit_dir.mkdir()
    path = audit_dir / "audit.jsonl"
    audit = AuditLog(path)
    audit.write(run="r", state="INIT", site="s", url="", action="goto")
    with path.open("a") as fh:
        fh.write('{"seq": 2, "ts": "truncated...\n')
    AuditLog(path)  # any later open quarantines the corrupt tail
    assert cli.main(["audit", "--verify"]) == 1
    out = capsys.readouterr().out
    assert "quarantine" in out.lower()
    # The chain itself is intact - verify() says so, and still
    # reports the quarantined lines alongside the result.
    ok, count, msg = verify(path)
    assert ok and count == 1 and "quarantined" in msg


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


def test_runlock_refuses_live_holder_regardless_of_age(tmp_path):
    """A live holder is never taken over - not even when its lock is
    hours old. Age-based takeover of a live PID is gone."""
    import os
    import time as _time

    from cartpilot.safety.runlock import RunLock
    path = tmp_path / "run.lock"
    path.write_text(json.dumps(
        {"pid": os.getppid(), "ts": _time.time() - 3 * 3600}))
    ok, holder = RunLock(path).acquire()
    assert not ok and "held by pid" in holder


def test_runlock_takes_over_dead_holder(tmp_path):
    """A dead holder's lock - however fresh - is taken over."""
    import os
    import time as _time

    from cartpilot.safety.runlock import RunLock
    path = tmp_path / "run.lock"
    path.write_text(json.dumps({"pid": 999999, "ts": _time.time()}))
    lock = RunLock(path)
    ok, _ = lock.acquire()
    assert ok
    assert json.loads(path.read_text())["pid"] == os.getpid()
    lock.release()
    assert not path.exists()


def test_runlock_atomic_refusal_across_processes(tmp_path):
    """Refuse while another process holds the lock and recover on exit."""
    import subprocess
    import sys

    from cartpilot.safety.runlock import RunLock
    path = tmp_path / "run.lock"
    src = str(Path(__file__).resolve().parent.parent / "src")
    code = (
        "import sys, time; sys.path.insert(0, %r);"
        "from pathlib import Path;"
        "from cartpilot.safety.runlock import RunLock;"
        "lock = RunLock(Path(%r)); ok, _ = lock.acquire();"
        "print('ACQUIRED' if ok else 'REFUSED', flush=True);"
        "time.sleep(60)"
    ) % (src, str(path))
    proc = subprocess.Popen([sys.executable, "-c", code],
                            stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == "ACQUIRED"
        ok, holder = RunLock(path).acquire()
        assert not ok and "held by pid" in holder
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    lock = RunLock(path)
    assert lock.acquire() == (True, "")
    lock.release()


def test_runlock_refuses_same_process_holder(tmp_path):
    from cartpilot.safety.runlock import RunLock

    path = tmp_path / "run.lock"
    owner, contender = RunLock(path), RunLock(path)
    assert owner.acquire() == (True, "")
    try:
        assert contender.acquire()[0] is False
        contender.release()
        assert contender.acquire()[0] is False
    finally:
        owner.release()
    assert contender.acquire() == (True, "")
    contender.release()


def test_runlock_heartbeat_refreshes_timestamp(tmp_path):
    import time as _time

    from cartpilot.safety.runlock import RunLock
    path = tmp_path / "run.lock"
    lock = RunLock(path)
    ok, _ = lock.acquire()
    assert ok
    before = json.loads(path.read_text())["ts"]
    _time.sleep(0.02)
    lock.touch()
    after = json.loads(path.read_text())["ts"]
    assert after > before
    # A lock we do not own is never refreshed by us.
    other = RunLock(path)
    other.touch()
    assert json.loads(path.read_text())["ts"] == after
    lock.release()


def test_browser_fallback_when_expected_revision_missing(monkeypatch,
                                                         capsys):
    """Setup's core case: Playwright expects a revision that is not
    installed, but a cached Chromium exists - it is chosen, the
    fallback is reported, and require_usable_browser succeeds."""
    from cartpilot.browser import session
    monkeypatch.setattr(session, "expected_chromium",
                        lambda: "/nonexistent/chromium-9999/chrome")
    monkeypatch.setattr(session, "cached_chromiums",
                        lambda: ["/cache/chromium-1254/chrome"])
    assert session.find_chromium() == "/cache/chromium-1254/chrome"
    assert "using cached" in capsys.readouterr().err  # explicit + logged
    status = session.chromium_status()
    assert status["path"] == "/cache/chromium-1254/chrome"
    assert status["is_expected"] is False
    assert session.require_usable_browser() == "/cache/chromium-1254/chrome"


def test_browser_no_browser_at_all_fails_loudly(monkeypatch):
    from cartpilot.browser import session
    monkeypatch.setattr(session, "expected_chromium", lambda: None)
    monkeypatch.setattr(session, "cached_chromiums", lambda: [])
    assert session.find_chromium() is None
    with pytest.raises(SystemExit, match="no usable Chromium"):
        session.require_usable_browser()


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


def test_vault_login_path_is_per_supplier():
    import os
    from cartpilot.safety.vault import Vault
    os.environ["SAUCEDEMO_USER"] = "standard_user"
    os.environ["SAUCEDEMO_PASSWORD"] = "practice-pw"
    try:
        v = Vault([{"name": "saucedemo",
                    "base_url": "https://www.saucedemo.com",
                    "login_path": "/"}])
        creds = v.get("saucedemo")
        assert creds is not None
        assert creds.login_url == "https://www.saucedemo.com/"
        v2 = Vault([{"name": "saucedemo",
                     "base_url": "https://www.saucedemo.com"}])
        assert v2.get("saucedemo").login_url == \
            "https://www.saucedemo.com/login"
    finally:
        del os.environ["SAUCEDEMO_USER"]
        del os.environ["SAUCEDEMO_PASSWORD"]


def test_extract_records_is_gated(tmp_path):
    from cartpilot.browser.session import BrowserSession
    from cartpilot.safety.audit import AuditLog
    from cartpilot.safety.budget import Budget
    from cartpilot.safety.gate import Gate
    from cartpilot.safety.killswitch import KillSwitch
    from cartpilot.safety.vault import Vault
    from cartpilot.tools.browser_tools import BrowserTools
    audit = AuditLog(tmp_path / "audit.jsonl")
    gate = Gate(audit=audit, kill=KillSwitch(tmp_path), budget=Budget({}),
                allow_domains=["localhost"], allow_actions=["extract"],
                run_id="t-extract")
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class _H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b"<ul><li class='i'>a $1</li>" \
                   b"<li class='i'>b $2</li></ul>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), _H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with BrowserSession(headless=True) as session:
        # Position the page on an allowlisted origin directly (the
        # gate under test guards the extract action, not this goto).
        session.page.goto(
            f"http://localhost:{server.server_port}/")
        tools = BrowserTools(session.page, gate=gate,
                             screenshots_dir=tmp_path / "shots",
                             run_id="t-extract", vault=Vault([]))
        records = tools.extract_records(
            "() => [...document.querySelectorAll('.i')]"
            ".map(e => ({t: e.innerText}))", "test listings")
    server.shutdown()
    assert [r["t"] for r in records] == ["a $1", "b $2"]
    lines = (tmp_path / "audit.jsonl").read_text()
    assert "records:test listings" in lines


def test_audit_cli_loads_env_key(tmp_path, monkeypatch):
    """Regression: `cartpilot audit --verify` must load .env (setup
    auto-generates AUDIT_HMAC_KEY there) or keyed lines fail as
    'key absent' on a correctly set-up machine."""
    import json
    from cartpilot import cli
    from cartpilot.safety.audit import AuditLog
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    (tmp_path / ".env").write_text("AUDIT_HMAC_KEY=testkey123\n")
    monkeypatch.setenv("AUDIT_HMAC_KEY", "testkey123")
    log = AuditLog(tmp_path / "audit" / "audit.jsonl")
    log.write(run="r_0001", state="INIT", site="", url="",
              action="run", target="job")
    monkeypatch.delenv("AUDIT_HMAC_KEY")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["audit", "--verify"]) == 0
    # And without the key anywhere, verification must still refuse.
    (tmp_path / ".env").write_text("")
    monkeypatch.delenv("AUDIT_HMAC_KEY", raising=False)
    import os
    os.environ.pop("AUDIT_HMAC_KEY", None)
    assert cli.main(["audit", "--verify"]) == 1
