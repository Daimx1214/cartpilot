"""B22 - Append-only, hash-chained audit trail.

Every tool call the agent attempts is written as one JSON line:
{seq, ts, run, state, site, url, action, target, rung, verdict, result,
 screenshot, prev_hash, hash}. The hash chains each line to the previous
one, so `cartpilot audit --verify` detects any tampering with history.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _line_hash(body: dict) -> str:
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


class AuditLog:
    """Thread-safe append-only writer for one audit file."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seq = 0
        self._prev = "GENESIS"
        if self.path.exists():
            last = None
            for line in self.path.read_text().splitlines():
                if line.strip():
                    last = json.loads(line)
            if last is not None:
                self._seq = int(last["seq"])
                self._prev = last["hash"]

    def write(self, *, run: str, state: str, site: str, url: str, action: str,
              target: str = "", rung: int | None = None, verdict: str = "allowed",
              result: str = "ok", screenshot: str = "") -> dict:
        with self._lock:
            self._seq += 1
            body = {
                "seq": self._seq, "ts": _now(), "run": run, "state": state,
                "site": site, "url": url, "action": action, "target": target,
                "rung": rung, "verdict": verdict, "result": result,
                "screenshot": screenshot, "prev_hash": self._prev,
            }
            body["hash"] = _line_hash(body)
            self._prev = body["hash"]
            with self.path.open("a") as fh:
                fh.write(json.dumps(body) + "\n")
            return body


def verify(path: Path) -> tuple[bool, int, str]:
    """Recompute the chain. Returns (ok, lines_checked, message)."""
    path = Path(path)
    if not path.exists():
        return False, 0, f"audit file not found: {path}"
    prev = "GENESIS"
    count = 0
    for raw in path.read_text().splitlines():
        if not raw.strip():
            continue
        count += 1
        try:
            line = json.loads(raw)
        except json.JSONDecodeError as exc:
            return False, count, f"line {count}: invalid JSON ({exc})"
        if line.get("prev_hash") != prev:
            return False, count, f"line {count}: prev_hash mismatch (tampered or reordered)"
        body = {k: v for k, v in line.items() if k != "hash"}
        if _line_hash(body) != line.get("hash"):
            return False, count, f"line {count}: hash mismatch (content altered)"
        prev = line["hash"]
    return True, count, "chain intact"
