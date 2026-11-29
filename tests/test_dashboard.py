"""Dashboard: endpoints, SSE stream, path containment, approval flow."""
import json

import pytest

from cartpilot.dashboard.server import _safe_child, create_app
from cartpilot.safety.audit import verify


@pytest.fixture()
def dash_root(tmp_path):
    (tmp_path / "approvals").mkdir()
    (tmp_path / "approvals" / "r_0001.json").write_text(json.dumps({
        "run": "r_0001", "job": "j", "status": "pending",
        "product": "USB-C cable 2m", "quantity": 20, "winner": "shop-a",
        "landed_per_unit": 4.125, "total": 82.5, "cart_verified": True,
        "note": "n"}))
    (tmp_path / "screenshots").mkdir()
    (tmp_path / "screenshots" / "r_0001_001.png").write_bytes(b"\x89PNG")
    (tmp_path / "secret.txt").write_text("do not serve me")
    return tmp_path


@pytest.fixture()
def client(dash_root):
    return create_app(dash_root).test_client()


def test_state_and_pages(client):
    assert client.get("/").status_code == 200
    assert client.get("/replay").status_code == 200
    state = client.get("/api/state").get_json()
    assert state["approvals"][0]["run"] == "r_0001"
    assert client.get("/api/runs").status_code == 200


def test_sse_stream_content_type_and_first_event(client):
    resp = client.get("/api/stream", buffered=False)
    try:
        assert resp.mimetype == "text/event-stream"
        chunk = next(resp.iter_encoded())
        assert chunk.startswith(b"data: ")
        assert b"r_0001" in chunk
    finally:
        resp.close()


def test_screenshot_served_and_traversal_blocked(client, dash_root):
    assert client.get("/screenshots/r_0001_001.png").status_code == 200
    for path in ("/screenshots/../secret.txt",
                 "/screenshots/%2e%2e%2fsecret.txt",
                 "/screenshots/..%2fsecret.txt"):
        resp = client.get(path)
        assert resp.status_code in (400, 404), path
        assert b"do not serve me" not in resp.data
    assert _safe_child(dash_root / "screenshots", "../secret.txt") is None
    assert _safe_child(dash_root / "screenshots", "r_0001_001.png") is not None


def test_approval_flow_audited_and_terminal(client, dash_root):
    resp = client.post("/approvals/r_0001/approved")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "approved"
    # The decision is in the hash-chained audit log (M2a).
    audit_path = dash_root / "audit" / "audit.jsonl"
    lines = audit_path.read_text().splitlines()
    assert any('"action": "approval"' in l and "approved" in l
               for l in lines)
    ok, _, _ = verify(audit_path)
    assert ok
    # Terminal: a second decision is refused.
    resp = client.post("/approvals/r_0001/rejected")
    assert resp.status_code == 409
    record = json.loads((dash_root / "approvals" / "r_0001.json").read_text())
    assert record["status"] == "approved"


def test_approval_bad_inputs(client):
    assert client.post("/approvals/r_0001/maybe").status_code == 400
    assert client.post("/approvals/nope/approved").status_code == 404
    assert client.post("/approvals/bad%20id/approved").status_code == 400
