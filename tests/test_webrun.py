"""Web-run: dashboard Run button, sandbox-only enforcement, reset.

The runner is injected with a fake run function - these tests pin the
HTTP contract and the safety guard, never a real browser. The real
end-to-end path is the CLI demo / live instance.
"""
import json
import threading
import time
from pathlib import Path

import pytest
import yaml

from cartpilot.config import load_job
from cartpilot.dashboard.server import create_app
from cartpilot.safety.killswitch import KillSwitch
from cartpilot.webrun import DemoRunner, assert_sandbox_job


@pytest.fixture()
def web_root(tmp_path):
    (tmp_path / "approvals").mkdir()
    (tmp_path / "screenshots").mkdir()
    return tmp_path


def _wait_done(runner, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not runner.status()["running"]:
            return runner.status()
        time.sleep(0.02)
    raise AssertionError("runner did not finish")


def test_run_endpoints_disabled_by_default(web_root, monkeypatch):
    monkeypatch.delenv("CARTPILOT_WEB_RUN", raising=False)
    client = create_app(web_root).test_client()
    assert client.post("/api/run").status_code == 403
    assert client.get("/api/run/status").status_code == 403
    assert client.post("/api/reset-kill").status_code == 403
    state = client.get("/api/state").get_json()
    assert state["web_run"] is False
    assert state["run_status"] is None


def test_env_flag_enables_web_run(web_root, monkeypatch):
    monkeypatch.setenv("CARTPILOT_WEB_RUN", "1")
    client = create_app(web_root).test_client()
    assert client.get("/api/state").get_json()["web_run"] is True


def test_web_run_flow_and_single_flight(web_root):
    gate = threading.Event()

    def fake_run(root):
        gate.wait(5)
        return {"run": "r_9999", "outcome": "AWAIT_APPROVAL",
                "detail": "stopped at checkout on shop-a; NOT PAID"}

    runner = DemoRunner(web_root, run_fn=fake_run)
    client = create_app(web_root, web_run=True,
                        runner=runner).test_client()

    resp = client.post("/api/run")
    assert resp.status_code == 202
    assert resp.get_json()["started"] is True
    # A second start while one is in flight is refused, not queued.
    assert client.post("/api/run").status_code == 409
    assert client.get("/api/run/status").get_json()["running"] is True

    gate.set()
    status = _wait_done(runner)
    assert status["run"] == "r_9999"
    assert status["outcome"] == "AWAIT_APPROVAL"
    assert "NOT PAID" in status["detail"]
    state = client.get("/api/state").get_json()
    assert state["run_status"]["outcome"] == "AWAIT_APPROVAL"
    # And once finished, a new run may start again.
    assert client.post("/api/run").status_code == 202
    _wait_done(runner)


def test_web_run_error_is_surfaced(web_root):
    def boom(root):
        raise RuntimeError("shops did not come up")

    runner = DemoRunner(web_root, run_fn=boom)
    client = create_app(web_root, web_run=True,
                        runner=runner).test_client()
    assert client.post("/api/run").status_code == 202
    status = _wait_done(runner)
    assert status["running"] is False
    assert "shops did not come up" in status["error"]


def test_reset_kill_is_explicit_and_web_only(web_root):
    KillSwitch(web_root).engage()
    runner = DemoRunner(web_root, run_fn=lambda root: {})
    client = create_app(web_root, web_run=True,
                        runner=runner).test_client()
    assert client.get("/api/state").get_json()["kill_engaged"] is True
    assert client.post("/api/reset-kill").status_code == 200
    assert not KillSwitch(web_root).engaged()
    assert client.get("/api/state").get_json()["kill_engaged"] is False


def _job_file(tmp_path, suppliers, domains):
    data = {
        "job": "web-test", "product": "USB-C cable 2m", "quantity": 1,
        "suppliers": suppliers,
        "safety": {"allow_domains": domains},
    }
    path = tmp_path / "job.yml"
    path.write_text(yaml.safe_dump(data))
    return load_job(path)


def test_assert_sandbox_job_accepts_shipped_demo():
    from pathlib import Path
    job = load_job(Path(__file__).resolve().parents[1] / "job.yml")
    assert_sandbox_job(job)  # must not raise


def test_assert_sandbox_job_refuses_real_shops(tmp_path):
    job = _job_file(tmp_path,
                    [{"name": "saucedemo",
                      "base_url": "https://www.saucedemo.com"}],
                    ["saucedemo.com"])
    with pytest.raises(ValueError, match="sandbox-only"):
        assert_sandbox_job(job)


def test_assert_sandbox_job_refuses_localhost_with_open_domains(tmp_path):
    job = _job_file(tmp_path,
                    [{"name": "shop-a", "base_url": "http://localhost:8101"}],
                    ["localhost", "evil.example"])
    with pytest.raises(ValueError, match="sandbox-only"):
        assert_sandbox_job(job)


def test_index_has_run_controls(web_root):
    body = create_app(web_root, web_run=True).test_client().get("/").data
    assert b'id="runBtn"' in body
    assert b"/api/run" in body
    assert b'href="/replay"' in body


# -- typed shopping lists (master prompt chat workflow) --------------------

def test_api_run_rejects_unreadable_list_before_starting(web_root):
    runner = DemoRunner(web_root, run_fn=lambda root: {})
    client = create_app(web_root, web_run=True,
                        runner=runner).test_client()
    resp = client.post("/api/run", json={"list_text": "HDMI cable"})
    assert resp.status_code == 400
    body = resp.get_json()
    assert body["errors"] and "HDMI cable" in body["errors"][0]
    # Nothing started: the runner is still idle.
    assert runner.status()["running"] is False
    assert runner.status()["started_at"] is None


def test_api_run_passes_list_text_to_the_runner(web_root):
    seen = {}

    def fake_run(root, list_text=None):
        seen["list_text"] = list_text
        return {"run": "r_9998", "outcome": "AWAIT_APPROVAL",
                "detail": "stopped"}

    runner = DemoRunner(web_root, run_fn=fake_run)
    client = create_app(web_root, web_run=True,
                        runner=runner).test_client()
    resp = client.post(
        "/api/run",
        json={"list_text": "20 USB-C cable 2m, 10 HDMI cable 2m"})
    assert resp.status_code == 202
    _wait_done(runner)
    assert seen["list_text"] == "20 USB-C cable 2m, 10 HDMI cable 2m"


def test_history_endpoint_merges_traces_and_approvals(web_root):
    (web_root / "traces").mkdir(exist_ok=True)
    (web_root / "traces" / "r_0007.json").write_text(json.dumps({
        "run": "r_0007", "job": "web-shopping",
        "outcome": "AWAIT_APPROVAL",
        "events": [{"state": "INIT", "text": "x"}], "findings": []}))
    (web_root / "approvals").mkdir(exist_ok=True)
    (web_root / "approvals" / "r_0007.json").write_text(json.dumps({
        "run": "r_0007", "job": "web-shopping", "status": "approved",
        "winner": "shop-a", "total": 146.0, "product": "Basket (2 items)",
        "quantity": 30,
        "items": [{"product": "USB-C cable 2m", "quantity": 20,
                   "unit_price": 3.4, "subtotal": 68.0}],
        "subtotal": 117.0, "shipping": 29.0,
        "completion": {"status": "completed",
                       "order_id": "shop-a-ord-0001"}}))
    client = create_app(web_root, web_run=True).test_client()
    history = client.get("/api/history").get_json()["history"]
    assert len(history) == 1
    entry = history[0]
    assert entry["outcome"] == "AWAIT_APPROVAL"
    assert entry["approval"]["status"] == "approved"
    assert entry["approval"]["items"][0]["quantity"] == 20
    assert entry["completion"]["order_id"] == "shop-a-ord-0001"


def test_complete_endpoint_guards(web_root):
    (web_root / "approvals").mkdir(exist_ok=True)
    (web_root / "approvals" / "r_0003.json").write_text(json.dumps({
        "run": "r_0003", "job": "j", "status": "pending",
        "winner": "shop-a", "total": 82.5}))
    # The endpoint loads the sandbox job template from the root,
    # like the deployed instance has on disk.
    import shutil
    shutil.copy(Path(__file__).resolve().parent.parent / "job.yml",
                web_root / "job.yml")
    # Web completion off -> 403, like every other web action.
    off = create_app(web_root, web_run=False).test_client()
    assert off.post("/api/complete/r_0003").status_code == 403
    # On, but the run is only pending -> the fence refuses with 400.
    on = create_app(web_root, web_run=True).test_client()
    resp = on.post("/api/complete/r_0003")
    assert resp.status_code == 400
    assert "not approved" in resp.get_json()["error"]
    assert on.get("/api/complete/status").status_code == 200


def test_runner_survives_systemexit_from_run_fn(web_root):
    """Regression: werkzeug's make_server answers a busy port with
    SystemExit (a BaseException). A runner thread that lets it
    escape dies silently and leaves status stuck at running=True -
    every later run is then refused forever. The runner must
    surface it as an error and free the slot."""
    def sys_exit_run(root):
        raise SystemExit("Address already in use")

    runner = DemoRunner(web_root, run_fn=sys_exit_run)
    assert runner.start() is True
    status = _wait_done(runner)
    assert status["running"] is False
    assert "SystemExit" in status["error"]
    # The slot is free again: a new start is accepted.
    assert runner.start() is True
    _wait_done(runner)


def test_run_sandbox_demo_with_shops_already_up(tmp_path):
    """The session shops are already running (as on the live
    instance after a completion started its own): a web run must
    reuse them, not die binding the ports, and must not stop
    shops it does not own."""
    import shutil
    from cartpilot.webrun import run_sandbox_demo
    repo = Path(__file__).resolve().parent.parent
    shutil.copy(repo / "job.yml", tmp_path / "job.yml")
    result = run_sandbox_demo(tmp_path)
    assert result["outcome"] == "AWAIT_APPROVAL"
    # Shops still answer afterwards (not stopped by the run).
    import urllib.request
    with urllib.request.urlopen("http://127.0.0.1:8101/",
                                timeout=5) as resp:
        assert resp.status == 200
