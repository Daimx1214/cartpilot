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
import re
import time
from pathlib import Path

from flask import Flask, Response, jsonify, send_file

from ..report.report import decide_approval
from ..safety.audit import AuditLog
from ..safety.killswitch import KillSwitch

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


def create_app(root: Path) -> Flask:
    root = Path(root)
    app = Flask(__name__)

    @app.route("/")
    def index():
        return (HERE / "index.html").read_text()

    @app.route("/replay")
    def replay():
        return (HERE / "replay.html").read_text()

    @app.route("/api/state")
    def state():
        return jsonify(_state_payload(root))

    @app.route("/api/stream")
    def stream():
        def events():
            last = None
            while True:
                payload = json.dumps(_state_payload(root))
                if payload != last:
                    last = payload
                    yield f"data: {payload}\n\n"
                else:
                    yield ": keep-alive\n\n"
                time.sleep(1.0)
        return Response(events(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache",
                                 "X-Accel-Buffering": "no"})

    @app.route("/api/runs")
    def runs():
        runs = sorted({l["run"] for l in _audit_lines(root)})
        return jsonify(runs)

    @app.route("/api/replay/<run>")
    def replay_run(run):
        if not _RUN_ID.match(run):
            return jsonify({"error": "invalid run id"}), 400
        return jsonify([l for l in _audit_lines(root) if l["run"] == run])

    @app.route("/screenshots/<path:name>")
    def screenshot(name):
        target = _safe_child(root / "screenshots", name)
        if target is not None and target.is_file():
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
        try:
            record = decide_approval(root / "approvals", run, decision,
                                     audit=AuditLog(root / "audit" /
                                                    "audit.jsonl"))
            return jsonify(record)
        except FileNotFoundError:
            return jsonify({"error": f"no approval item for {run}"}), 404
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 409

    return app


def serve(root: Path, port: int = 8200) -> None:
    create_app(root).run(host="127.0.0.1", port=port, threaded=True)
