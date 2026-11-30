"""Phase 3 database: SQLite read-model behind the dashboard.

Pins: schema creation, the file->DB sync (which is also the
migration path for an existing instance's history), idempotency,
history served from SQL even after the source files disappear,
the settings endpoint, and the web input validation limits.
"""
import json

import pytest

from cartpilot import db as dbmod
from cartpilot.dashboard.server import create_app


@pytest.fixture()
def root(tmp_path):
    (tmp_path / "traces").mkdir()
    (tmp_path / "approvals").mkdir()
    return tmp_path


def _trace(root, run, outcome="AWAIT_APPROVAL", events=2):
    (root / "traces" / f"{run}.json").write_text(json.dumps({
        "run": run, "job": "web-shopping", "outcome": outcome,
        "events": [{"state": "INIT", "text": f"event {i}"}
                   for i in range(events)],
        "findings": []}))


def _approval(root, run, status="approved", completion=None):
    rec = {"run": run, "job": "web-shopping", "status": status,
           "winner": "shop-a", "total": 146.0,
           "product": "Basket (2 items)", "quantity": 30,
           "items": [{"product": "USB-C cable 2m", "quantity": 20,
                      "unit_price": 3.4, "subtotal": 68.0}],
           "subtotal": 117.0, "shipping": 29.0}
    if completion is not None:
        rec["completion"] = completion
    (root / "approvals" / f"{run}.json").write_text(json.dumps(rec))


COMPLETED = {"status": "completed", "order_id": "shop-a-ord-0001",
             "supplier": "shop-a", "total": 146.0,
             "store_probe_confirmed": True,
             "payment": "sandbox fake test card"}


def test_schema_and_settings_seed(root):
    conn = dbmod.connect(root)
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"runs", "approvals", "orders", "events",
            "settings"} <= tables
    settings = dbmod.get_settings(conn)
    assert settings["instance_name"] == "CartPilot"


def test_sync_migrates_history_and_orders(root):
    _trace(root, "r_0001")
    _approval(root, "r_0001", completion=COMPLETED)
    _trace(root, "r_0002", outcome="FAILED_SAFE")
    conn = dbmod.connect(root)
    imported = dbmod.sync_from_files(root, conn)
    assert imported == {"runs": 2, "approvals": 1, "orders": 1}
    counts = dbmod.counts_from_db(conn)
    assert counts["runs"] == 2 and counts["orders"] == 1
    assert counts["events"] == 4
    history = dbmod.history_from_db(conn)
    assert [h["run"] for h in history] == ["r_0002", "r_0001"]
    first = history[1]
    assert first["approval"]["status"] == "approved"
    assert first["completion"]["order_id"] == "shop-a-ord-0001"
    order = conn.execute("SELECT * FROM orders").fetchone()
    assert order["run"] == "r_0001"
    assert order["store_probe_confirmed"] == 1


def test_sync_is_idempotent(root):
    _trace(root, "r_0001")
    _approval(root, "r_0001", completion=COMPLETED)
    conn = dbmod.connect(root)
    dbmod.sync_from_files(root, conn)
    again = dbmod.sync_from_files(root, conn)
    assert again == {"runs": 0, "approvals": 0, "orders": 0}
    assert dbmod.counts_from_db(conn)["events"] == 2


def test_history_endpoint_is_served_from_db(root):
    _trace(root, "r_0009")
    _approval(root, "r_0009", status="pending")
    client = create_app(root, web_run=True).test_client()
    history = client.get("/api/history").get_json()["history"]
    assert len(history) == 1
    # Remove the engine's files: the database keeps the history.
    (root / "traces" / "r_0009.json").unlink()
    (root / "approvals" / "r_0009.json").unlink()
    history = client.get("/api/history").get_json()["history"]
    assert len(history) == 1
    assert history[0]["approval"]["status"] == "pending"
    assert client.get("/api/runs").get_json() == ["r_0009"]


def test_settings_endpoint(root):
    client = create_app(root, web_run=True).test_client()
    body = client.get("/api/settings").get_json()
    assert body["settings"]["instance_name"] == "CartPilot"
    assert body["counts"]["runs"] == 0


def test_run_input_validation(root):
    client = create_app(root, web_run=True).test_client()
    # Oversized list text -> clean 400 JSON, never a 500.
    resp = client.post("/api/run", json={"list_text": "x" * 2001})
    assert resp.status_code == 400
    assert "too long" in resp.get_json()["error"]
    # Non-string list_text -> 400.
    resp = client.post("/api/run", json={"list_text": ["20 cables"]})
    assert resp.status_code == 400
    # Unreadable list -> the parser's named validation errors.
    resp = client.post("/api/run", json={"list_text": "some cables"})
    assert resp.status_code == 400
    assert resp.get_json()["errors"]
    # API 404s are JSON too.
    resp = client.get("/api/nope")
    assert resp.status_code == 404
    assert resp.get_json()["error"]
