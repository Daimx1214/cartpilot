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

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run TEXT PRIMARY KEY,
    job TEXT,
    outcome TEXT,
    events_count INTEGER NOT NULL DEFAULT 0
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
    decided_at TEXT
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


def connect(root: Path) -> sqlite3.Connection:
    path = db_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
            (key, value))
    conn.commit()
    return conn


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
            conn.execute(
                "INSERT OR REPLACE INTO runs(run, job, outcome,"
                " events_count) VALUES (?, ?, ?, ?)",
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
                "INSERT OR REPLACE INTO approvals(run, status, winner,"
                " product, quantity, total, subtotal, shipping,"
                " items_json, completion_json, decided_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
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


def history_from_db(conn: sqlite3.Connection) -> list[dict]:
    """The /api/history payload, built purely from SQL - the same
    shape the file-merging endpoint used to return."""
    rows = conn.execute(
        "SELECT r.run, r.job, r.outcome, r.events_count,"
        " a.status, a.winner, a.total, a.product, a.quantity,"
        " a.items_json, a.subtotal, a.shipping, a.completion_json"
        " FROM runs r LEFT JOIN approvals a ON a.run = r.run"
        " ORDER BY r.run DESC").fetchall()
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


def run_ids_from_db(conn: sqlite3.Connection) -> list[str]:
    return [r["run"] for r in conn.execute(
        "SELECT run FROM runs ORDER BY run")]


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
