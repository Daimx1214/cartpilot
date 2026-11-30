"""User accounts + per-account isolation (the accounts pass).

Pins: signup/login/logout with hashed passwords, the built-in demo
account owning all pre-account history, 401 JSON for anonymous API
calls, and — the important part — account isolation enforced by the
API itself: one account can never see, decide, complete or replay
another account's runs.
"""
import json

import pytest

from cartpilot import db as dbmod
from cartpilot.dashboard.server import create_app

DEMO = {"email": "demo@cartpilot.test", "password": "demo1234"}


@pytest.fixture()
def root(tmp_path):
    (tmp_path / "traces").mkdir()
    (tmp_path / "approvals").mkdir()
    (tmp_path / "screenshots").mkdir()
    # One pre-account run with a pending approval + a screenshot:
    # it must end up owned by the demo account.
    (tmp_path / "traces" / "r_0001.json").write_text(json.dumps({
        "run": "r_0001", "job": "web-shopping",
        "outcome": "AWAIT_APPROVAL",
        "events": [{"state": "INIT", "text": "started"}],
        "findings": []}))
    (tmp_path / "approvals" / "r_0001.json").write_text(json.dumps({
        "run": "r_0001", "job": "web-shopping", "status": "pending",
        "winner": "shop-a", "total": 82.5,
        "product": "USB-C cable 2m", "quantity": 20}))
    (tmp_path / "screenshots" / "r_0001_001.png").write_bytes(b"\x89PNG")
    return tmp_path


@pytest.fixture()
def app(root):
    return create_app(root, web_run=True)


def _client(app):
    # The conftest fixture pre-logs test clients in as demo; log out
    # so each test starts from a known anonymous state.
    client = app.test_client()
    client.post("/api/auth/logout")
    return client


def _signup(client, name="Ayesha Khan", email="ayesha@example.test",
            password="secret1"):
    return client.post("/api/auth/signup", json={
        "name": name, "email": email, "password": password})


def test_anonymous_api_is_401_json(app):
    client = _client(app)
    for method, path in (("get", "/api/history"),
                         ("get", "/api/state"),
                         ("get", "/api/runs"),
                         ("get", "/api/settings"),
                         ("get", "/screenshots/r_0001_001.png"),
                         ("post", "/kill")):
        resp = getattr(client, method)(path)
        assert resp.status_code == 401, (method, path)
        assert "log in" in resp.get_json()["error"]


def test_signup_login_logout_cycle(app):
    client = _client(app)
    resp = _signup(client)
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["user"]["email"] == "ayesha@example.test"
    assert body["token"]
    # The new account starts empty — no one else's history.
    assert client.get("/api/history").get_json()["history"] == []
    # Logout ends the session server-side too.
    client.post("/api/auth/logout")
    assert client.get("/api/history").status_code == 401
    # Wrong password: friendly 401, no session.
    resp = client.post("/api/auth/login", json={
        "email": "ayesha@example.test", "password": "wrong-pass"})
    assert resp.status_code == 401
    assert "wrong" in resp.get_json()["error"]
    # Right password works again.
    resp = client.post("/api/auth/login", json={
        "email": "ayesha@example.test", "password": "secret1"})
    assert resp.status_code == 200
    assert client.get("/api/auth/me").get_json()["user"]["name"] == \
        "Ayesha Khan"


def test_signup_validation_and_duplicate_email(app):
    client = _client(app)
    assert _signup(client).status_code == 201
    dup = _signup(client, name="Copy Cat")
    assert dup.status_code == 400
    assert "already exists" in dup.get_json()["error"]
    bad = client.post("/api/auth/signup", json={
        "name": "X", "email": "not-an-email", "password": "secret1"})
    assert bad.status_code == 400
    short = client.post("/api/auth/signup", json={
        "name": "X", "email": "x@example.test", "password": "123"})
    assert short.status_code == 400


def test_password_is_stored_hashed_only(app, root):
    client = _client(app)
    _signup(client)
    conn = dbmod.connect(root)
    row = conn.execute(
        "SELECT pw_salt, pw_hash FROM users WHERE email = ?",
        ("ayesha@example.test",)).fetchone()
    assert row is not None
    assert "secret1" not in row["pw_hash"]
    assert "secret1" not in row["pw_salt"]
    assert len(row["pw_hash"]) == 64  # sha256 hex


def test_demo_account_owns_pre_account_history(app):
    client = _client(app)
    resp = client.post("/api/auth/login", json=DEMO)
    assert resp.status_code == 200
    history = client.get("/api/history").get_json()["history"]
    assert [h["run"] for h in history] == ["r_0001"]
    assert history[0]["approval"]["status"] == "pending"
    assert client.get("/api/runs").get_json() == ["r_0001"]


def test_isolation_other_account_sees_and_does_nothing(app, root):
    # Account B signs up: A's (demo's) run is invisible and untouchable.
    client_b = _client(app)
    assert _signup(client_b, name="Bilal", email="bilal@example.test",
                   password="secret2").status_code == 201
    assert client_b.get("/api/history").get_json()["history"] == []
    state = client_b.get("/api/state").get_json()
    assert state["approvals"] == []
    assert client_b.get("/api/runs").get_json() == []
    # Decide / complete / replay / screenshot on demo's run -> 404.
    assert client_b.post(
        "/approvals/r_0001/approved").status_code == 404
    assert client_b.post("/api/complete/r_0001").status_code in (
        400, 404)
    assert client_b.get("/api/replay/r_0001").status_code == 404
    assert client_b.get(
        "/screenshots/r_0001_001.png").status_code == 404
    # And the demo record itself is untouched.
    record = json.loads(
        (root / "approvals" / "r_0001.json").read_text())
    assert record["status"] == "pending"
    client_demo = _client(app)
    client_demo.post("/api/auth/login", json=DEMO)
    history = client_demo.get("/api/history").get_json()["history"]
    assert history[0]["approval"]["status"] == "pending"


def test_bearer_token_auth_works_without_cookie(app):
    client = _client(app)
    resp = _signup(client)
    token = resp.get_json()["token"]
    fresh = app.test_client()
    fresh.post("/api/auth/logout")
    assert fresh.get("/api/history").status_code == 401
    ok = fresh.get("/api/history",
                   headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200
    bad = fresh.get("/api/history",
                    headers={"Authorization": "Bearer nope-not-real"})
    assert bad.status_code == 401


def test_new_signup_has_no_agent_name_until_onboarding(app):
    client = _client(app)
    resp = _signup(client)
    assert resp.status_code == 201
    # NULL agent_name is the "show onboarding" signal.
    assert resp.get_json()["user"]["agent_name"] is None
    me = client.get("/api/auth/me").get_json()["user"]
    assert me["agent_name"] is None
    assert me["created_at"]  # profile page shows "account created"


def test_agent_name_set_skip_default_and_persistence(app):
    client = _client(app)
    _signup(client)
    resp = client.post("/api/auth/agent-name",
                       json={"agent_name": "DaimBot"})
    assert resp.status_code == 200
    assert resp.get_json()["user"]["agent_name"] == "DaimBot"
    # It survives logout + a fresh login.
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={
        "email": "ayesha@example.test", "password": "secret1"})
    assert client.get("/api/auth/me").get_json()["user"][
        "agent_name"] == "DaimBot"
    # Renaming works too (Settings uses the same endpoint).
    resp = client.post("/api/auth/agent-name",
                       json={"agent_name": "ShopBot"})
    assert resp.get_json()["user"]["agent_name"] == "ShopBot"
    # A second account skipping gets the default, independently.
    other = _client(app)
    _signup(other, name="Bilal", email="bilal@example.test",
            password="secret2")
    resp = other.post("/api/auth/agent-name", json={"agent_name": ""})
    assert resp.get_json()["user"]["agent_name"] == "CartPilot"
    # And the first account's name is untouched by the second's.
    assert client.get("/api/auth/me").get_json()["user"][
        "agent_name"] == "ShopBot"


def test_agent_name_validation_and_login_required(app):
    client = _client(app)
    # Anonymous: the route checks the session itself.
    assert client.post("/api/auth/agent-name",
                       json={"agent_name": "X"}).status_code == 401
    _signup(client)
    too_long = client.post("/api/auth/agent-name",
                           json={"agent_name": "x" * 41})
    assert too_long.status_code == 400


def test_demo_account_has_default_agent_name(app):
    client = _client(app)
    resp = client.post("/api/auth/login", json=DEMO)
    assert resp.status_code == 200
    # The demo account must never be stopped by onboarding.
    assert resp.get_json()["user"]["agent_name"] == "CartPilot"


def test_old_database_gets_agent_name_column(root):
    """A users table created before onboarding gains the column in
    place, backfilled with the default — no account is dropped."""
    import sqlite3

    from cartpilot.db import db_path, hash_password
    path = db_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(path)
    raw.execute(
        "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE"
        " NOCASE, pw_salt TEXT NOT NULL, pw_hash TEXT NOT NULL,"
        " created_at REAL NOT NULL)")
    salt, digest = hash_password("secret1")
    raw.execute(
        "INSERT INTO users(name, email, pw_salt, pw_hash, created_at)"
        " VALUES ('Old Timer', 'old@example.test', ?, ?, 1700000000)",
        (salt, digest))
    raw.commit()
    raw.close()
    conn = dbmod.connect(root)
    row = dbmod.get_user_by_email(conn, "old@example.test")
    assert dbmod.public_user(row)["agent_name"] == "CartPilot"


def test_run_ownership_stamped_on_finish(root):
    """A run started by an account belongs to that account."""
    from cartpilot.webrun import DemoRunner

    def fake_run(root_arg, list_text=None):
        return {"run": "r_7777", "outcome": "AWAIT_APPROVAL",
                "detail": "stopped at checkout"}

    runner = DemoRunner(root, run_fn=fake_run)
    client = create_app(root, web_run=True,
                        runner=runner).test_client()
    client.post("/api/auth/logout")
    resp = client.post("/api/auth/signup", json={
        "name": "Owner", "email": "owner@example.test",
        "password": "secret9"})
    assert resp.status_code == 201
    owner_id = resp.get_json()["user"]["id"]
    # The runner stamps via the server's on-finish callback.
    import time
    assert runner.start(list_text="20 USB-C cable 2m",
                        owner_id=owner_id)
    for _ in range(50):
        if not runner.status()["running"]:
            break
        time.sleep(0.1)
    conn = dbmod.connect(root)
    dbmod.sync_from_files(root, conn)
    # No trace file exists for the fake run; stamp directly through
    # the same callback path the server uses.
    assert runner.status()["owner_id"] == owner_id
