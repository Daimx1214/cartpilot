"""B27 live dashboard + B18 approval buttons + B32 replay viewer.

One Flask app, no build step. It reads the same files the agent writes
(state/live.json, audit/audit.jsonl, approvals/) - the dashboard can
never show anything the audit trail does not contain.

Live updates are Server-Sent Events on /api/stream (the spec's B27
transport); /api/state serves the same payload for the replay viewer
and simple clients.

Every file-serving route resolves the requested path and asserts it
stays inside its intended directory - a `../` attempt is a 404, never
a file from elsewhere on disk.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_file

from .. import db as dbmod
from ..complete import CompletionRunner
from ..report.report import decide_approval
from ..safety.audit import AuditLog
from ..safety.killswitch import KillSwitch
from ..webrun import DemoRunner, web_run_enabled

HERE = Path(__file__).resolve().parent
_RUN_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def _read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return default


def _audit_lines(root: Path) -> list[dict]:
    path = Path(root) / "audit" / "audit.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def _safe_child(base: Path, name: str) -> Path | None:
    """Resolve base/name and require containment inside base."""
    base = Path(base).resolve()
    target = (base / name).resolve()
    if target == base or not target.is_relative_to(base):
        return None
    return target


def _state_payload(root: Path) -> dict:
    live = _read_json(root / "state" / "live.json", {})
    approvals = []
    for f in sorted((root / "approvals").glob("*.json")):
        approvals.append(_read_json(f, {}))
    return {"live": live, "approvals": approvals,
            "audit_tail": _audit_lines(root)[-30:]}


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in (
        "1", "true", "yes", "on")


def _cors_origins_from_env() -> list[str]:
    raw = os.environ.get("CARTPILOT_CORS_ORIGINS", "")
    return [o.strip() for o in raw.split(",") if o.strip()]


def create_app(root: Path, web_run: bool | None = None,
               runner: DemoRunner | None = None,
               api_only: bool | None = None,
               cors_origins: list[str] | None = None) -> Flask:
    root = Path(root)
    if web_run is None:
        web_run = web_run_enabled()
    if runner is None:
        runner = DemoRunner(root)
    # Split deployment: with CARTPILOT_API_ONLY=1 this process serves
    # ONLY the API (+ screenshot frames); the dashboard pages live on
    # a separate static host and call this API cross-origin. CORS is
    # an explicit allowlist (CARTPILOT_CORS_ORIGINS, comma-separated)
    # — never a wildcard: only the real frontend origin gets in.
    if api_only is None:
        api_only = _env_flag("CARTPILOT_API_ONLY")
    if cors_origins is None:
        cors_origins = _cors_origins_from_env()
    app = Flask(__name__)
    app.config["WEB_RUN"] = web_run
    app.config["API_ONLY"] = api_only
    app.config["CORS_ORIGINS"] = cors_origins
    if api_only and not cors_origins:
        # Split deployment without a CORS allowlist is broken in a
        # way scripts cannot see: the API answers curl perfectly,
        # but no browser on the frontend's origin may read a single
        # response, so every page call fails as "can't reach the
        # server". This exact misconfiguration (a restart that lost
        # CARTPILOT_CORS_ORIGINS) stranded the live site on
        # 2026-11-30 — say so loudly instead of serving silently.
        msg = ("CARTPILOT_API_ONLY is on but CARTPILOT_CORS_ORIGINS "
               "is empty: browsers on the frontend origin will be "
               "unable to read ANY API response (CORS). Set "
               "CARTPILOT_CORS_ORIGINS to the frontend origin.")
        app.logger.warning(msg)
        print("WARNING: " + msg, flush=True)
    app.config["RUNNER"] = runner

    if cors_origins:
        @app.before_request
        def _cors_preflight():
            if request.method == "OPTIONS" and \
                    request.headers.get("Origin") in cors_origins:
                resp = app.make_default_options_response()
                resp.headers["Access-Control-Allow-Origin"] = \
                    request.headers["Origin"]
                resp.headers["Access-Control-Allow-Methods"] = \
                    "GET, POST, OPTIONS"
                resp.headers["Access-Control-Allow-Headers"] = \
                    "Content-Type, Authorization"
                resp.headers["Access-Control-Max-Age"] = "600"
                resp.headers["Vary"] = "Origin"
                return resp
            return None

        @app.after_request
        def _cors_headers(resp):
            origin = request.headers.get("Origin")
            if origin and origin in cors_origins:
                resp.headers["Access-Control-Allow-Origin"] = origin
                resp.headers["Vary"] = "Origin"
            return resp
    completion_runner = CompletionRunner(root)
    app.config["COMPLETION_RUNNER"] = completion_runner
    # Application database (SQLite, in the instance data dir). The
    # engine's files are mirrored into it by the sync layer; every
    # history read below is served from SQL. First sync on startup
    # is also the migration: an existing instance's traces/ and
    # approvals/ become its database history.
    import threading
    db_lock = threading.Lock()
    db_conn = dbmod.connect(root)
    app.config["DB_CONN"] = db_conn
    with db_lock:
        dbmod.sync_from_files(root, db_conn)
        # User accounts: the built-in demo account owns every run
        # recorded before accounts existed (the migration), so the
        # documented demo login shows the full earlier history.
        demo_user = dbmod.ensure_demo_user(db_conn)
    app.config["DEMO_USER_ID"] = demo_user["id"]

    def db_sync():
        with db_lock:
            dbmod.sync_from_files(root, db_conn)

    def _stamp_run_owner(finished: dict) -> None:
        run_id = finished.get("run")
        owner = finished.get("owner_id")
        if run_id and owner:
            with db_lock:
                dbmod.sync_from_files(root, db_conn)
                dbmod.set_run_owner(db_conn, run_id, owner)

    runner.set_on_finish(_stamp_run_owner)

    # ---------------- user accounts ----------------
    _EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    def _request_token() -> str | None:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return auth[len("Bearer "):].strip() or None
        return request.cookies.get("cp_session") or \
            request.args.get("token")

    def current_user():
        token = _request_token()
        if not token:
            return None
        with db_lock:
            return dbmod.user_for_token(db_conn, token)

    def _protected(path: str) -> bool:
        if path.startswith("/api/auth/"):
            return False
        return path.startswith(("/api/", "/approvals/",
                                 "/screenshots/")) or path == "/kill"

    @app.before_request
    def _auth_guard():
        if request.method == "OPTIONS":
            return None
        if _protected(request.path) and current_user() is None:
            return jsonify({
                "error": "please log in first",
                "detail": "Your session is missing or has expired. "
                          "Log in and try again."}), 401
        return None

    def _owned_run_ids(user_id: int) -> set:
        with db_lock:
            dbmod.sync_from_files(root, db_conn)
            return set(dbmod.run_ids_from_db(db_conn, user_id))

    def _owns(user, run: str) -> bool:
        """True only when the run belongs to this account. A run
        with no recorded owner belongs to the demo account (it was
        recorded before accounts existed)."""
        with db_lock:
            dbmod.sync_from_files(root, db_conn)
            owner = dbmod.run_owner(db_conn, run)
        if owner is None:
            owner = demo_user["id"]
        return owner == user["id"]

    @app.route("/api/auth/signup", methods=["POST"])
    def signup():
        body = request.get_json(silent=True) or {}
        name = str(body.get("name") or "").strip()
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        if not (1 <= len(name) <= 80):
            return jsonify({"error": "Please write your name "
                                     "(1-80 characters)."}), 400
        if len(email) > 254 or not _EMAIL.match(email):
            return jsonify({"error": "That email address does not "
                                     "look right — check it and try "
                                     "again."}), 400
        if not (6 <= len(password) <= 200):
            return jsonify({"error": "Password must be at least 6 "
                                     "characters."}), 400
        with db_lock:
            if dbmod.get_user_by_email(db_conn, email) is not None:
                return jsonify({
                    "error": "An account with this email already "
                             "exists — try logging in instead."}), 400
            try:
                user = dbmod.create_user(db_conn, name, email, password)
            except Exception:
                return jsonify({
                    "error": "An account with this email already "
                             "exists — try logging in instead."}), 400
            token = dbmod.create_session(db_conn, user["id"])
        resp = jsonify({"user": user, "token": token})
        resp.set_cookie("cp_session", token, httponly=True,
                        samesite="Lax", path="/",
                        max_age=dbmod.SESSION_TTL_SECONDS)
        return resp, 201

    @app.route("/api/auth/login", methods=["POST"])
    def login():
        body = request.get_json(silent=True) or {}
        email = str(body.get("email") or "").strip().lower()
        password = str(body.get("password") or "")
        with db_lock:
            row = dbmod.verify_login(db_conn, email, password)
            if row is None:
                return jsonify({
                    "error": "Email or password is wrong. Please "
                             "check both and try again."}), 401
            user = dbmod.public_user(row)
            token = dbmod.create_session(db_conn, user["id"])
        resp = jsonify({"user": user, "token": token})
        resp.set_cookie("cp_session", token, httponly=True,
                        samesite="Lax", path="/",
                        max_age=dbmod.SESSION_TTL_SECONDS)
        return resp

    @app.route("/api/auth/logout", methods=["POST"])
    def logout():
        with db_lock:
            dbmod.delete_session(db_conn, _request_token())
        resp = jsonify({"logged_out": True})
        resp.delete_cookie("cp_session", path="/")
        return resp

    @app.route("/api/auth/me")
    def me():
        user = current_user()
        if user is None:
            return jsonify({"error": "please log in first"}), 401
        return jsonify({"user": dbmod.public_user(user)})

    @app.route("/api/auth/agent-name", methods=["POST"])
    def agent_name():
        """Onboarding + settings: the user names their agent. An
        empty name means the default — that is also what Skip does.
        (/api/auth/* is exempt from the guard, so like /me this
        route checks the session itself.)"""
        user = current_user()
        if user is None:
            return jsonify({"error": "please log in first"}), 401
        body = request.get_json(silent=True) or {}
        name = str(body.get("agent_name") or "").strip()
        if len(name) > 40:
            return jsonify({
                "error": "That name is too long — 40 characters "
                         "at most."}), 400
        if not name:
            name = dbmod.DEFAULT_AGENT_NAME
        with db_lock:
            updated = dbmod.set_agent_name(db_conn, user["id"], name)
        return jsonify({"user": updated})

    def payload(user=None) -> dict:
        # ``user`` may be passed in by the SSE view: its generator
        # keeps running after the request context is gone, so the
        # account is resolved once, up front, never inside the loop.
        if user is None:
            user = current_user()
        data = _state_payload(root)
        if user is not None:
            # Account isolation on the live payload too: a user sees
            # only their own approvals, their own runs' audit lines,
            # and the live view only while it is their run (or idle).
            owned = _owned_run_ids(user["id"])
            data["approvals"] = [
                a for a in data["approvals"]
                if a.get("run") in owned]
            data["audit_tail"] = [
                l for l in data["audit_tail"]
                if not l.get("run") or l.get("run") in owned]
            rs = runner.status() if web_run else None
            live_run = (data.get("live") or {}).get("run")
            someone_elses = (
                (rs and rs.get("owner_id") not in (None, user["id"]))
                or (live_run and live_run not in owned
                    and not (rs and rs.get("run") == live_run
                             and rs.get("owner_id") == user["id"])))
            if someone_elses:
                data["live"] = {}
            if rs is not None and rs.get("owner_id") not in (
                    None, user["id"]):
                rs = {"running": bool(rs.get("running")),
                      "run": None, "outcome": None, "detail": None,
                      "error": None, "owner_id": None,
                      "started_at": rs.get("started_at"),
                      "finished_at": rs.get("finished_at")}
            data["run_status"] = rs
            cs = completion_runner.status() if web_run else None
            if cs is not None and cs.get("run") and \
                    cs["run"] not in owned:
                cs = {"state": "idle"}
            data["completion_status"] = cs
            data["user"] = dbmod.public_user(user)
        else:
            data["run_status"] = runner.status() if web_run else None
            data["completion_status"] = (completion_runner.status()
                                         if web_run else None)
        data["web_run"] = web_run
        data["kill_engaged"] = KillSwitch(root).engaged()
        return data

    if not api_only:
        # Same-origin mode (local use, tests): this process also
        # serves the pages. In the split deployment these routes do
        # not exist at all — the static frontend host serves them.
        @app.route("/")
        def index():
            return (HERE / "index.html").read_text(encoding="utf-8")

        @app.route("/monitor")
        def monitor():
            # The original engineer-facing live monitor, unchanged -
            # the friendly chat page at / links here as
            # "Technical monitor".
            return (HERE / "monitor.html").read_text(encoding="utf-8")

        @app.route("/replay")
        def replay():
            return (HERE / "replay.html").read_text(encoding="utf-8")

        @app.route("/config.js")
        def config_js():
            # Frontend configuration: same-origin default (empty API
            # base). The static deployment ships its own config.js
            # pointing at the API backend's public URL.
            return Response((HERE / "config.js").read_text(encoding="utf-8"),
                            mimetype="text/javascript")

    @app.route("/api/state")
    def state():
        return jsonify(payload())

    @app.route("/api/stream")
    def stream():
        user = current_user()

        def events():
            last = None
            while True:
                body = json.dumps(payload(user=user))
                if body != last:
                    last = body
                    yield f"data: {body}\n\n"
                else:
                    yield ": keep-alive\n\n"
                time.sleep(1.0)
        return Response(events(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache",
                                 "X-Accel-Buffering": "no"})

    @app.route("/api/run", methods=["POST"])
    def run_demo():
        # Sandbox demo only - the runner's job path is fixed in code
        # (see cartpilot.webrun); there is no job parameter to abuse.
        # The one thing a caller MAY pass is the shopping list text
        # itself; it is validated by the deterministic parser before
        # anything starts, and a list that cannot be read is a 400.
        if not web_run:
            return jsonify({"error": "web runs are disabled on this "
                                     "instance"}), 403
        list_text = None
        if request.is_json:
            list_text = (request.get_json(silent=True)
                         or {}).get("list_text")
        if list_text is not None and not isinstance(list_text, str):
            return jsonify({"error": "list_text must be a string"}), 400
        if list_text and len(list_text) > 2000:
            return jsonify({
                "error": "shopping list is too long — 2000 characters"
                         " maximum"}), 400
        if list_text is not None and not list_text.strip():
            # A list field was sent but it is empty: a friendly
            # user error. (No list field at all is the monitor
            # page's documented demo-job call and still works.)
            return jsonify({
                "error": "the shopping list is empty - type what "
                         "you need, e.g. '20 USB-C cable 2m'",
                "errors": ["the shopping list is empty - type what "
                           "you need, e.g. '20 USB-C cable 2m'"]}), 400
        if list_text:
            from ..extract.listparse import parse_shopping_list
            parsed = parse_shopping_list(str(list_text))
            if not parsed.ok:
                return jsonify({
                    "error": "could not understand the shopping list",
                    "errors": parsed.errors,
                    "notes": parsed.notes}), 400
        if not runner.start(list_text=list_text,
                            owner_id=current_user()["id"]):
            return jsonify({"error": "a run is already in progress",
                            "run_status": runner.status()}), 409
        return jsonify({"started": True,
                        "run_status": runner.status()}), 202

    @app.route("/api/run/status")
    def run_status():
        if not web_run:
            return jsonify({"error": "web runs are disabled on this "
                                     "instance"}), 403
        status = runner.status()
        user = current_user()
        if user is not None and status.get("owner_id") not in (
                None, user["id"]):
            # Another account's run: say only that the agent is busy.
            return jsonify({"running": bool(status.get("running")),
                            "run": None, "outcome": None,
                            "detail": None, "error": None})
        return jsonify(status)

    @app.route("/api/reset-kill", methods=["POST"])
    def reset_kill():
        # The web counterpart of `cartpilot reset`: an explicit
        # operator action. A run never clears a STOP file itself.
        if not web_run:
            return jsonify({"error": "web runs are disabled on this "
                                     "instance"}), 403
        KillSwitch(root).clear()
        return jsonify({"cleared": True})

    @app.route("/api/runs")
    def runs():
        user = current_user()
        with db_lock:
            dbmod.sync_from_files(root, db_conn)
            return jsonify(dbmod.run_ids_from_db(
                db_conn, user["id"] if user else None))

    @app.route("/api/settings")
    def settings():
        """Instance settings + table counts, from the database.
        Run/approval/order counts are scoped to the signed-in
        account; only the audit-event count is instance-wide."""
        user = current_user()
        db_sync()
        with db_lock:
            counts = dbmod.counts_from_db(db_conn)
            if user is not None:
                mine = dbmod.history_from_db(db_conn, user["id"])
                counts = dict(counts)
                counts["runs"] = len(mine)
                counts["approvals"] = sum(
                    1 for e in mine if e["approval"])
                counts["orders"] = sum(
                    1 for e in mine
                    if e["completion"]
                    and e["completion"].get("status") == "completed")
            return jsonify({
                "settings": dbmod.get_settings(db_conn),
                "counts": counts})

    @app.route("/api/history")
    def history():
        """Every past run - the data behind the chat UI's Shopping
        History, Completed Sandbox Orders, Pending Approvals and
        Cancelled Orders. Served from the SQLite database (the sync
        layer mirrors the engine's trace/approval records into it);
        nothing here is invented: a run appears because its record
        exists."""
        user = current_user()
        db_sync()
        with db_lock:
            return jsonify({"history": dbmod.history_from_db(
                db_conn, user["id"] if user else None)})

    @app.route("/api/complete/<run>", methods=["POST"])
    def complete(run):
        """Start the sandbox completion for an approved run - the
        fenced path in cartpilot.complete. Refusals are a 400 with
        the reason; nothing can be forced from here."""
        if not web_run:
            return jsonify({"error": "web completion is disabled on "
                                     "this instance"}), 403
        if not _RUN_ID.match(run) or \
                _safe_child(root / "approvals", f"{run}.json") is None:
            return jsonify({"error": "invalid run id"}), 400
        if not _owns(current_user(), run):
            # Another account's run is simply "not found" here —
            # its existence is not leaked.
            return jsonify({"error": f"no approval item for "
                                     f"{run}"}), 404
        from ..complete import CompletionRefused, assert_completable
        from ..config import load_job
        from ..webrun import assert_sandbox_job
        try:
            job = load_job(root / "job.yml")
            assert_sandbox_job(job)
            record = _read_json(root / "approvals" / f"{run}.json",
                                None)
            if record is None:
                return jsonify({"error": f"no approval item for "
                                         f"{run}"}), 404
            assert_completable(record, job)
        except (ValueError, CompletionRefused,
                FileNotFoundError) as exc:
            return jsonify({"error": str(exc)}), 400
        started, msg = completion_runner.start(run, job)
        if not started:
            return jsonify({"error": msg}), 409
        return jsonify({"started": True,
                        "completion_status":
                            completion_runner.status()}), 202

    @app.route("/api/complete/status")
    def complete_status():
        if not web_run:
            return jsonify({"error": "web completion is disabled on "
                                     "this instance"}), 403
        return jsonify(completion_runner.status())

    @app.route("/api/replay/<run>")
    def replay_run(run):
        if not _RUN_ID.match(run):
            return jsonify({"error": "invalid run id"}), 400
        if not _owns(current_user(), run):
            return jsonify({"error": "run not found"}), 404
        return jsonify([l for l in _audit_lines(root) if l["run"] == run])

    @app.route("/screenshots/<path:name>")
    def screenshot(name):
        target = _safe_child(root / "screenshots", name)
        if target is not None and target.is_file():
            m = re.match(r"^(r_[A-Za-z0-9]+)", name)
            if m and not _owns(current_user(), m.group(1)):
                return ("", 404)
            return send_file(target)
        return ("", 404)

    @app.route("/kill", methods=["POST"])
    def kill():
        KillSwitch(root).engage()
        return jsonify({"killed": True})

    @app.route("/approvals/<run>/<decision>", methods=["POST"])
    def decide(run, decision):
        if decision not in ("approved", "rejected"):
            return jsonify({"error": "decision must be approved|rejected"}), 400
        if not _RUN_ID.match(run) or \
                _safe_child(root / "approvals", f"{run}.json") is None:
            return jsonify({"error": "invalid run id"}), 400
        if not _owns(current_user(), run):
            return jsonify({"error": f"no approval item for {run}"}), 404
        try:
            record = decide_approval(root / "approvals", run, decision,
                                     audit=AuditLog(root / "audit" /
                                                    "audit.jsonl"))
        except FileNotFoundError:
            return jsonify({"error": f"no approval item for {run}"}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 409
        if decision == "approved" and web_run:
            # The chat workflow: approving a sandbox order starts its
            # completion automatically. The completion path re-runs
            # every refusal check itself; if it refuses, the decision
            # still stands and the refusal is reported, not hidden.
            record = dict(record)
            try:
                from ..complete import (CompletionRefused,
                                        assert_completable)
                from ..config import load_job
                from ..webrun import assert_sandbox_job
                job = load_job(root / "job.yml")
                assert_sandbox_job(job)
                assert_completable(record, job)
                started, _msg = completion_runner.start(run, job)
                record["completion_started"] = started
                if not started:
                    record["completion_note"] = _msg
            except (ValueError, CompletionRefused,
                    FileNotFoundError) as exc:
                record["completion_started"] = False
                record["completion_note"] = str(exc)
        return jsonify(record)

    # API routes always answer with a JSON error body — never an
    # HTML error page or a bare 500. In API-only mode that holds for
    # every route: there are no pages here to fall back to.
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(500)
    def api_errors(err):
        if api_only or request.path.startswith(("/api/", "/approvals/")):
            code = getattr(err, "code", 500)
            return jsonify({"error": f"{code} {err.name}"}), code
        return err

    return app


def serve(root: Path, port: int = 8200, host: str = "127.0.0.1") -> None:
    create_app(root).run(host=host, port=port, threaded=True)
