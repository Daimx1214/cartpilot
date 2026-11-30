"""Deep-check battery (Nov 30 QA phase): adversarial auth,
fence attacks on the accounts setup, hostile inputs. Every test
here is an attack that must fail safely - a friendly error, a
401/404, never a 500, never another account's data, never an
order that was not approved by its owner."""
import json
import time

import pytest

from cartpilot import db as dbmod
from cartpilot.dashboard.server import create_app


@pytest.fixture()
def root(tmp_path):
    (tmp_path / "approvals").mkdir()
    (tmp_path / "traces").mkdir()
    (tmp_path / "audit").mkdir()
    (tmp_path / "runs").mkdir()
    (tmp_path / "state").mkdir()
    rec = {"run": "r_0001", "status": "pending",
           "items": [{"product": "USB-C cable 2m", "quantity": 20,
                      "unit_price": 3.5, "line_total": 70.0}],
           "supplier": "shop-a", "total": 82.5}
    (tmp_path / "approvals" / "r_0001.json").write_text(
        json.dumps(rec))
    (tmp_path / "traces" / "r_0001.jsonl").write_text("{}\n")
    return tmp_path


@pytest.fixture()
def client(root):
    app = create_app(root, web_run=True)
    app.config.update(TESTING=True)
    return app.test_client()  # conftest logs this in as demo


def _signup(client, name, email, password="secret1"):
    client.post("/api/auth/logout")
    return client.post("/api/auth/signup",
                       json={"name": name, "email": email,
                             "password": password})


def _mkuser(client, name, email):
    r = _signup(client, name, email)
    assert r.status_code == 201, r.get_json()
    return r.get_json()["token"]


# ---------------- session attacks ----------------

def test_expired_session_token_is_rejected(root, client):
    token = _mkuser(client, "Old Session", "old@example.test")
    conn = dbmod.connect(root)
    conn.execute("UPDATE sessions SET expires_at = 0")
    conn.commit()
    conn.close()
    client.set_cookie("cp_session", "")
    r = client.get("/api/history",
                   headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_garbage_and_injection_tokens_are_401(client):
    for bad in ["", "x", "a" * 5000, "' OR '1'='1", "demo1234",
                "../state/cartpilot.db"]:
        r = client.get("/api/history",
                       headers={"Authorization": f"Bearer {bad}"})
        assert r.status_code == 401, bad[:30]


def test_logout_kills_only_its_own_session(root, client):
    t1 = _mkuser(client, "Two Sessions", "two@example.test")
    r = client.post("/api/auth/login",
                    json={"email": "two@example.test",
                          "password": "secret1"})
    t2 = r.get_json()["token"]
    assert t1 != t2
    client.post("/api/auth/logout",
                headers={"Authorization": f"Bearer {t1}"})
    assert client.get(
        "/api/history",
        headers={"Authorization": f"Bearer {t1}"}).status_code == 401
    assert client.get(
        "/api/history",
        headers={"Authorization": f"Bearer {t2}"}).status_code == 200


# ---------------- signup / login abuse ----------------

def test_signup_rejects_oversized_and_hostile_fields(client):
    r = _signup(client, "N" * 500, "big-name@example.test")
    assert r.status_code == 400
    r = _signup(client, "Ok Name", "big-pass@example.test",
                password="p" * 5000)
    assert r.status_code == 400
    r = _signup(client, "Ok Name", "e" * 5000 + "@example.test")
    assert r.status_code == 400
    r = _signup(client, "Ok Name", "' OR '1'='1")
    assert r.status_code == 400
    r = _signup(client, "Ok Name", "not-an-email")
    assert r.status_code == 400
    # Missing keys / wrong JSON types: friendly 400, never a 500.
    client.post("/api/auth/logout")
    assert client.post("/api/auth/signup",
                       json={}).status_code == 400
    assert client.post("/api/auth/signup",
                       json={"name": 5, "email": [],
                             "password": None}).status_code == 400
    assert client.post("/api/auth/login",
                       json={}).status_code in (400, 401)
    assert client.post("/api/auth/login",
                       data="not json",
                       content_type="application/json"
                       ).status_code in (400, 401)


def test_duplicate_email_any_case_is_rejected(client):
    _mkuser(client, "First", "Case@Test.dev")
    r = _signup(client, "Second", "case@test.DEV")
    assert r.status_code == 400
    assert "already exists" in r.get_json()["error"]


def test_html_in_name_is_stored_verbatim_not_executed(client):
    # The API stores the name as data; the page renders names via
    # textContent only, so markup in a name can never run. This
    # pins the API half: the value round-trips as a plain string.
    _mkuser(client, "<script>alert(1)</script>", "xss@example.test")
    me = client.get("/api/auth/me").get_json()["user"]
    assert me["name"] == "<script>alert(1)</script>"


# ---------------- fence attacks on the accounts setup -----------

def _approve(client, run="r_0001"):
    return client.post(f"/approvals/{run}/approved")


def test_complete_without_approval_is_refused(root, client):
    # demo owns the seeded pending run; the fence must refuse.
    r = client.post("/api/complete/r_0001")
    assert r.status_code == 400
    rec = json.loads((root / "approvals" / "r_0001.json").read_text())
    assert rec["status"] == "pending"  # untouched


def test_complete_after_reject_is_refused(root, client):
    assert client.post("/approvals/r_0001/rejected").status_code == 200
    r = client.post("/api/complete/r_0001")
    assert r.status_code == 400


def test_double_decision_is_refused(root, client):
    assert _approve(client).status_code == 200
    r = _approve(client)
    assert r.status_code == 409  # terminal: no second decision


def test_other_user_cannot_complete_an_approved_run(root, client):
    assert _approve(client).status_code == 200  # demo approves its own
    _mkuser(client, "Mallory", "mallory@example.test")
    r = client.post("/api/complete/r_0001")
    assert r.status_code == 404  # existence not leaked
    rec = json.loads((root / "approvals" / "r_0001.json").read_text())
    assert rec.get("completion") is None  # nothing was started


# ---------------- audit chain under two writers ----------------

def test_two_writers_one_audit_file_chain_survives(tmp_path):
    """Regression (found in the deep check, Nov 30): two processes
    sharing one root each cached the audit tail at open time, and
    their interleaved appends chained onto a stale prev_hash -
    the live chain broke at exactly such a race. Writers now
    re-adopt the on-disk tail under a file lock before appending."""
    from cartpilot.safety.audit import AuditLog, verify
    path = tmp_path / "audit" / "audit.jsonl"
    w1 = AuditLog(path)
    w2 = AuditLog(path)  # a second process, opened before w1 writes
    kw = dict(state="S", site="", url="", target="")
    w1.write(run="r_1", action="a1", **kw)
    w2.write(run="r_2", action="a2", **kw)
    w1.write(run="r_1", action="a3", **kw)
    w2.write(run="r_2", action="a4", **kw)
    ok, lines, msg = verify(path)
    assert lines == 4
    assert ok, msg


# ---------------- hostile run submissions ----------------

def test_run_submission_bad_shapes_are_400(client):
    # An empty body is the monitor page's documented "run the
    # standard demo job" call - 202 by design, not a crash. Every
    # malformed LIST, though, is a friendly 400.
    assert client.post("/api/run", json={}).status_code == 202
    assert client.post("/api/run",
                       json={"list_text": ""}).status_code == 400
    assert client.post("/api/run",
                       json={"list_text": "   "}).status_code == 400
    assert client.post("/api/run",
                       json={"list_text": 42}).status_code == 400
    assert client.post("/api/run",
                       json={"list_text": ["5 x"]}).status_code == 400
    r = client.post("/api/run", json={"list_text": "z" * 200_000})
    assert r.status_code == 400  # parser error, not a crash
    r = client.post("/api/run",
                    json={"list_text": "0 USB cable, -3 HDMI cable"})
    assert r.status_code == 400
    assert r.get_json()["errors"]  # named, friendly errors


# ---------------- traversal with an account ----------------

def test_screenshot_traversal_stays_shut(client):
    for name in ["..%2f.env", "..%2f..%2fstate%2fcartpilot.db",
                 "r_0001%2f..%2f.env"]:
        r = client.get(f"/screenshots/{name}")
        assert r.status_code in (400, 404), name
        assert b"SHOP_" not in r.data and b"sqlite" not in r.data[:20]
