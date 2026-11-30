"""SQLite read-model for the dashboard (Phase 3).

The engine's own records stay exactly where they have always been:
the hash-chained audit JSONL is the tamper-evident safety record and
is NOT moved or copied into the database, and the controller still
writes traces/ and approvals/ files as its working output.

What this module adds is the application's database: a SQLite file
in the instance data directory (state/cartpilot.db) holding runs,
approvals, orders, per-run activity events and settings. A sync
layer mirrors the engine's trace/approval files into the tables
(idempotent upserts keyed by run, mtime-gated so steady-state syncs
are stat-only), and every dashboard read of history - Shopping
History, Completed Sandbox Orders, Pending Approvals, Cancelled
Orders, Previous Sessions - is served from SQL queries against
these tables. Because the sync reads the same files the engine has
always written, an existing instance's whole history migrates into
the database on first start with nothing lost.

No secrets live here: the tables hold run metadata, prices the
stores published, and order confirmations - never credentials.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pw_salt TEXT NOT NULL,
    pw_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    agent_name TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run TEXT PRIMARY KEY,
    job TEXT,
    outcome TEXT,
    events_count INTEGER NOT NULL DEFAULT 0,
    user_id INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS approvals (
    run TEXT PRIMARY KEY,
    status TEXT,
    winner TEXT,
    product TEXT,
    quantity INTEGER,
    total REAL,
    subtotal REAL,
    shipping REAL,
    items_json TEXT,
    completion_json TEXT,
    decided_at TEXT,
    user_id INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    run TEXT NOT NULL,
    supplier TEXT,
    total REAL,
    status TEXT,
    at TEXT,
    store_probe_confirmed INTEGER NOT NULL DEFAULT 0,
    payment TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run TEXT NOT NULL,
    seq INTEGER NOT NULL,
    state TEXT,
    text TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS sync_meta (
    path TEXT PRIMARY KEY,
    mtime REAL NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "instance_name": "CartPilot",
    "data_store": "sqlite (state/cartpilot.db)",
    "audit_record": "audit/audit.jsonl (hash-chained, unchanged)",
}


def db_path(root: Path) -> Path:
    return Path(root) / "state" / "cartpilot.db"


def _ensure_columns(conn: sqlite3.Connection):
    """Older databases (created before user accounts) get the
    user_id columns in place — no history is ever dropped."""
    for table in ("runs", "approvals"):
        cols = {r[1] for r in conn.execute(
            f"PRAGMA table_info({table})")}
        if cols and "user_id" not in cols:
            conn.execute(
                f"ALTER TABLE {table} ADD COLUMN user_id INTEGER")
    # agent_name arrived with the onboarding flow. Existing accounts
    # (created before it) are given the default name in place, so
    # nobody who already has an account is stopped by onboarding;
    # only brand-new signups start with NULL (= not onboarded yet).
    ucols = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
    if ucols and "agent_name" not in ucols:
        conn.execute("ALTER TABLE users ADD COLUMN agent_name TEXT")
        conn.execute(
            "UPDATE users SET agent_name = ? WHERE agent_name IS NULL",
            (DEFAULT_AGENT_NAME,))


def connect(root: Path) -> sqlite3.Connection:
    path = db_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _ensure_columns(conn)
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
            (key, value))
    conn.commit()
    return conn


# ------------------------------------------------------------------
# User accounts. Passwords are stored ONLY as a salted PBKDF2 hash —
# the plaintext never reaches the database, a log, or the repo.
# ------------------------------------------------------------------

_PBKDF2_ROUNDS = 200_000
SESSION_TTL_SECONDS = 7 * 24 * 3600

DEMO_EMAIL = "demo@cartpilot.test"
DEMO_PASSWORD = "demo1234"
DEMO_NAME = "Demo Shopper"

# The name a user's agent carries until they pick their own during
# onboarding. NULL in the column means "not onboarded yet".
DEFAULT_AGENT_NAME = "CartPilot"


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt),
        _PBKDF2_ROUNDS)
    return salt, digest.hex()


def create_user(conn: sqlite3.Connection, name: str, email: str,
                password: str) -> dict:
    salt, pw_hash = hash_password(password)
    cur = conn.execute(
        "INSERT INTO users(name, email, pw_salt, pw_hash, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (name, email, salt, pw_hash, time.time()))
    conn.commit()
    return {"id": cur.lastrowid, "name": name, "email": email,
            "agent_name": None}


def get_user_by_email(conn: sqlite3.Connection, email: str):
    return conn.execute(
        "SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def verify_login(conn: sqlite3.Connection, email: str, password: str):
    """The user row when email+password match, else None. The hash
    comparison is constant-time, and an unknown email costs the
    same PBKDF2 work as a wrong password — the response time must
    not reveal whether the account exists."""
    row = get_user_by_email(conn, email)
    if row is None:
        hash_password(password, "00" * 16)  # dummy work, same cost
        return None
    _, digest = hash_password(password, row["pw_salt"])
    if not hmac.compare_digest(digest, row["pw_hash"]):
        return None
    return row


def public_user(row) -> dict:
    keys = row.keys()
    created = row["created_at"] if "created_at" in keys else None
    return {
        "id": row["id"], "name": row["name"], "email": row["email"],
        "agent_name": (row["agent_name"]
                       if "agent_name" in keys else None),
        "created_at": (
            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(created))
            if created else None),
    }


def set_agent_name(conn: sqlite3.Connection, user_id: int,
                   agent_name: str) -> dict:
    """Save the display name the user chose for their agent and
    return the updated public user."""
    conn.execute("UPDATE users SET agent_name = ? WHERE id = ?",
                 (agent_name, user_id))
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE id = ?",
                       (user_id,)).fetchone()
    return public_user(row)


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    conn.execute(
        "INSERT INTO sessions(token, user_id, created_at, expires_at)"
        " VALUES (?, ?, ?, ?)",
        (token, user_id, now, now + SESSION_TTL_SECONDS))
    conn.commit()
    return token


def user_for_token(conn: sqlite3.Connection, token: str | None):
    if not token:
        return None
    row = conn.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id"
        " WHERE s.token = ?", (token,)).fetchone()
    if row is None:
        return None
    exp = conn.execute(
        "SELECT expires_at FROM sessions WHERE token = ?",
        (token,)).fetchone()["expires_at"]
    try:
        expired = float(exp) < time.time()
    except (TypeError, ValueError):
        expired = True  # an unreadable expiry is an expired session
    if expired:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        return None
    return row


def delete_session(conn: sqlite3.Connection, token: str | None):
    if token:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()


def ensure_demo_user(conn: sqlite3.Connection) -> dict:
    """The built-in demo account (documented in the README — a
    sandbox test account, not a secret). Every run recorded before
    accounts existed is assigned to it, so the demo login shows the
    instance's full earlier history instead of an empty page."""
    row = get_user_by_email(conn, DEMO_EMAIL)
    if row is None:
        created = create_user(conn, DEMO_NAME, DEMO_EMAIL, DEMO_PASSWORD)
        demo_id = created["id"]
    else:
        demo_id = row["id"]
    conn.execute(
        "UPDATE runs SET user_id = ? WHERE user_id IS NULL", (demo_id,))
    conn.execute(
        "UPDATE approvals SET user_id = ? WHERE user_id IS NULL",
        (demo_id,))
    # The demo account always carries the default agent name — it
    # must never be stopped by the onboarding question.
    conn.execute(
        "UPDATE users SET agent_name = ? WHERE id = ?"
        " AND agent_name IS NULL", (DEFAULT_AGENT_NAME, demo_id))
    conn.commit()
    return {"id": demo_id, "name": DEMO_NAME, "email": DEMO_EMAIL}


def set_run_owner(conn: sqlite3.Connection, run: str, user_id: int):
    conn.execute(
        "UPDATE runs SET user_id = ? WHERE run = ?", (user_id, run))
    conn.execute(
        "UPDATE approvals SET user_id = ? WHERE run = ?",
        (user_id, run))
    conn.commit()


def run_owner(conn: sqlite3.Connection, run: str):
    row = conn.execute(
        "SELECT user_id FROM runs WHERE run = ?", (run,)).fetchone()
    if row is not None:
        return row["user_id"]
    row = conn.execute(
        "SELECT user_id FROM approvals WHERE run = ?",
        (run,)).fetchone()
    return row["user_id"] if row is not None else None


def _read_json(path: Path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return None


def _changed(conn: sqlite3.Connection, path: Path) -> float | None:
    """The file's mtime if it changed since the last sync, else None."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    row = conn.execute(
        "SELECT mtime FROM sync_meta WHERE path = ?",
        (str(path),)).fetchone()
    if row is not None and row["mtime"] == mtime:
        return None
    return mtime


def _mark_synced(conn: sqlite3.Connection, path: Path, mtime: float):
    conn.execute(
        "INSERT OR REPLACE INTO sync_meta(path, mtime) VALUES (?, ?)",
        (str(path), mtime))


def sync_from_files(root: Path, conn: sqlite3.Connection) -> dict:
    """Mirror traces/ and approvals/ into the tables.

    Idempotent: unchanged files (same mtime) are skipped, changed
    files are upserted, and a run's events are replaced wholesale so
    a re-sync can never duplicate them. Returns what was imported.
    """
    root = Path(root)
    imported = {"runs": 0, "approvals": 0, "orders": 0}

    traces = root / "traces"
    if traces.exists():
        for f in sorted(traces.glob("r_*.json")):
            mtime = _changed(conn, f)
            if mtime is None:
                continue
            data = _read_json(f)
            if not data or "run" not in data:
                _mark_synced(conn, f, mtime)
                continue
            run = data["run"]
            events = data.get("events") or []
            # Upsert WITHOUT touching user_id: ownership is account
            # data, a re-sync of the engine's file must never wipe it.
            conn.execute(
                "INSERT INTO runs(run, job, outcome, events_count)"
                " VALUES (?, ?, ?, ?)"
                " ON CONFLICT(run) DO UPDATE SET job = excluded.job,"
                " outcome = excluded.outcome,"
                " events_count = excluded.events_count",
                (run, data.get("job"), data.get("outcome"),
                 len(events)))
            conn.execute("DELETE FROM events WHERE run = ?", (run,))
            conn.executemany(
                "INSERT INTO events(run, seq, state, text)"
                " VALUES (?, ?, ?, ?)",
                [(run, i, ev.get("state"), ev.get("text"))
                 for i, ev in enumerate(events)
                 if isinstance(ev, dict)])
            _mark_synced(conn, f, mtime)
            imported["runs"] += 1

    approvals_dir = root / "approvals"
    if approvals_dir.exists():
        for f in sorted(approvals_dir.glob("r_*.json")):
            mtime = _changed(conn, f)
            if mtime is None:
                continue
            rec = _read_json(f)
            if not rec or "run" not in rec:
                _mark_synced(conn, f, mtime)
                continue
            run = rec["run"]
            completion = rec.get("completion")
            conn.execute(
                "INSERT INTO approvals(run, status, winner,"
                " product, quantity, total, subtotal, shipping,"
                " items_json, completion_json, decided_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(run) DO UPDATE SET"
                " status = excluded.status, winner = excluded.winner,"
                " product = excluded.product,"
                " quantity = excluded.quantity, total = excluded.total,"
                " subtotal = excluded.subtotal,"
                " shipping = excluded.shipping,"
                " items_json = excluded.items_json,"
                " completion_json = excluded.completion_json,"
                " decided_at = excluded.decided_at",
                (run, rec.get("status"), rec.get("winner"),
                 rec.get("product"), rec.get("quantity"),
                 rec.get("total"), rec.get("subtotal"),
                 rec.get("shipping"),
                 json.dumps(rec.get("items")) if rec.get("items")
                 is not None else None,
                 json.dumps(completion) if completion is not None
                 else None,
                 rec.get("decided_at")))
            # A run that reached an approval also exists as a session,
            # even if its trace file is gone.
            conn.execute(
                "INSERT OR IGNORE INTO runs(run, job, outcome,"
                " events_count) VALUES (?, ?, NULL, 0)",
                (run, rec.get("job")))
            if isinstance(completion, dict) and completion.get(
                    "order_id"):
                conn.execute(
                    "INSERT OR REPLACE INTO orders(order_id, run,"
                    " supplier, total, status, at,"
                    " store_probe_confirmed, payment)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (completion["order_id"], run,
                     completion.get("supplier") or rec.get("winner"),
                     completion.get("total", rec.get("total")),
                     completion.get("status"),
                     completion.get("at"),
                     1 if completion.get("store_probe_confirmed")
                     else 0,
                     completion.get("payment")))
                imported["orders"] += 1
            _mark_synced(conn, f, mtime)
            imported["approvals"] += 1

    conn.commit()
    return imported


def history_from_db(conn: sqlite3.Connection,
                    user_id: int | None = None) -> list[dict]:
    """The /api/history payload, built purely from SQL - the same
    shape the file-merging endpoint used to return. With ``user_id``
    only that account's runs are returned (account isolation is
    enforced here, in the query — not by hiding rows in the UI)."""
    sql = ("SELECT r.run, r.job, r.outcome, r.events_count,"
           " a.status, a.winner, a.total, a.product, a.quantity,"
           " a.items_json, a.subtotal, a.shipping, a.completion_json"
           " FROM runs r LEFT JOIN approvals a ON a.run = r.run")
    params: tuple = ()
    if user_id is not None:
        sql += " WHERE r.user_id = ?"
        params = (user_id,)
    sql += " ORDER BY r.run DESC"
    rows = conn.execute(sql, params).fetchall()
    history = []
    for row in rows:
        approval = None
        if row["status"] is not None or row["winner"] is not None:
            approval = {
                "status": row["status"],
                "winner": row["winner"],
                "total": row["total"],
                "product": row["product"],
                "quantity": row["quantity"],
                "items": (json.loads(row["items_json"])
                          if row["items_json"] else None),
                "subtotal": row["subtotal"],
                "shipping": row["shipping"]}
        history.append({
            "run": row["run"],
            "job": row["job"],
            "outcome": row["outcome"],
            "events": row["events_count"],
            "approval": approval,
            "completion": (json.loads(row["completion_json"])
                           if row["completion_json"] else None)})
    return history


def run_ids_from_db(conn: sqlite3.Connection,
                    user_id: int | None = None) -> list[str]:
    if user_id is None:
        return [r["run"] for r in conn.execute(
            "SELECT run FROM runs ORDER BY run")]
    return [r["run"] for r in conn.execute(
        "SELECT run FROM runs WHERE user_id = ? ORDER BY run",
        (user_id,))]


def get_settings(conn: sqlite3.Connection) -> dict:
    return {r["key"]: r["value"] for r in conn.execute(
        "SELECT key, value FROM settings ORDER BY key")}


def counts_from_db(conn: sqlite3.Connection) -> dict:
    def one(sql):
        return conn.execute(sql).fetchone()[0]
    return {
        "runs": one("SELECT COUNT(*) FROM runs"),
        "approvals": one("SELECT COUNT(*) FROM approvals"),
        "orders": one("SELECT COUNT(*) FROM orders"),
        "events": one("SELECT COUNT(*) FROM events"),
    }
