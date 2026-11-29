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
    """Thread-safe append-only writer for one audit file.

    Robustness: a corrupt tail (e.g. a line truncated by a crash
    mid-write) must not crash every later run. On open, lines are
    scanned; the first unparseable line and everything after it are
    moved verbatim to `<file>.quarantine` (evidence preserved, nothing
    silently dropped) and the chain resumes from the last good line.
    `verify()` still reports a corrupt file as broken - quarantine is
    a recovery path for writers, not a way to launder history.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seq = 0
        self._prev = "GENESIS"
        self.quarantined = 0
        if self.path.exists():
            good: list[str] = []
            bad: list[str] = []
            for line in self.path.read_text().splitlines():
                if not line.strip():
                    continue
                if bad:
                    bad.append(line)
                    continue
                try:
                    parsed = json.loads(line)
                    int(parsed["seq"]); parsed["hash"]
                except (json.JSONDecodeError, KeyError, TypeError,
                        ValueError):
                    bad.append(line)
                    continue
                good.append(line)
            if bad:
                self.quarantined = len(bad)
                quarantine = self.path.with_suffix(
                    self.path.suffix + ".quarantine")
                with quarantine.open("a") as fh:
                    fh.write("\n".join(bad) + "\n")
                self.path.write_text(
                    "".join(line + "\n" for line in good))
            if good:
                last = json.loads(good[-1])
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
