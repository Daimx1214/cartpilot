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


def quarantine_path(path: Path) -> Path:
    """Where corrupt lines from `path` are preserved verbatim."""
    path = Path(path)
    return path.with_suffix(path.suffix + ".quarantine")


def quarantined_lines(path: Path) -> int:
    """How many corrupt lines sit in the quarantine file (0 if none).
    Verification inspects this too: quarantined corruption is evidence
    of past damage and must always be surfaced, never silently
    recovered past."""
    q = quarantine_path(path)
    if not q.exists():
        return 0
    return sum(1 for line in q.read_text().splitlines() if line.strip())


class AuditLog:
    """Thread-safe append-only writer for one audit file.

    Robustness: a corrupt tail (e.g. a line truncated by a crash
    mid-write) must not crash every later run. On open, lines are
    scanned; the first unparseable line and everything after it are
    moved verbatim to `<file>.quarantine` (evidence preserved, nothing
    silently dropped) and the chain resumes from the last good line.
    Quarantine is a recovery path for writers, not a way to launder
    history: `verify()` reports quarantined lines alongside the chain
    result, and `cartpilot audit --verify` fails on them.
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
                with quarantine_path(self.path).open("a") as fh:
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
    """Recompute the chain. Returns (ok, lines_checked, message).
    `ok` is the chain's own integrity; the message ALSO reports any
    quarantined corruption preserved next to the file, so a recovered
    file never quietly passes as pristine."""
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
    msg = "chain intact"
    q = quarantined_lines(path)
    if q:
        msg += (f"; PLUS {q} quarantined corrupt line(s) preserved in "
                f"{quarantine_path(path).name} - past corruption, "
                "quarantined on a previous open")
    return True, count, msg
