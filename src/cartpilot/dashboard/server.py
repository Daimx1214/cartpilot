"""B27 live dashboard + B18 approval buttons + B32 replay viewer.

One Flask app, no build step. It reads the same files the agent writes
(state/live.json, audit/audit.jsonl, approvals/) - the dashboard can
never show anything the audit trail does not contain.
"""
from __future__ import annotations

import json
from pathlib import Path

from flask import Flask, jsonify, send_file

from ..report.report import decide_approval
from ..safety.killswitch import KillSwitch

HERE = Path(__file__).resolve().parent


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
        live = _read_json(root / "state" / "live.json", {})
        approvals = []
        for f in sorted((root / "approvals").glob("*.json")):
            approvals.append(_read_json(f, {}))
        return jsonify({"live": live, "approvals": approvals,
                        "audit_tail": _audit_lines(root)[-30:]})

    @app.route("/api/runs")
    def runs():
        runs = sorted({l["run"] for l in _audit_lines(root)})
        return jsonify(runs)

    @app.route("/api/replay/<run>")
    def replay_run(run):
        return jsonify([l for l in _audit_lines(root) if l["run"] == run])

    @app.route("/screenshots/<path:name>")
    def screenshot(name):
        target = root / "screenshots" / name
        if target.exists():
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
        try:
            return jsonify(decide_approval(root / "approvals", run, decision))
        except FileNotFoundError:
            return jsonify({"error": f"no approval item for {run}"}), 404

    return app


def serve(root: Path, port: int = 8200) -> None:
    create_app(root).run(host="127.0.0.1", port=port, threaded=True)
