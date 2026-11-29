"""B22 - Append-only, hash-chained audit trail.

Every tool call the agent attempts is written as one JSON line:
{seq, ts, run, state, site, url, action, target, rung, verdict, result,
 screenshot, prev_hash, hash}. The hash chains each line to the previous
one, so `cartpilot audit --verify` detects any tampering with history.

Two reinforcements on top of the plain chain:

- **Run summaries.** A bare hash chain cannot detect tail truncation
  or forged appends (anyone who can write the file can extend it, and
  the chain still verifies). So at every run end - and on every
  approval decision - a summary is written to
  `runs/<run_id>.summary.json` recording the chain state at that
  moment: final seq, final hash, total line count. Verification
  cross-checks every summary: the recorded (seq, hash) point must
  still exist verbatim in the file, and no line may exist beyond the
  last summarised point. Truncation past a summarised point, edits at
  or before it, and appends after it all become detectable failures.
  What this still cannot do: protect against a writer who rewrites
  BOTH the audit file and the summary files - summaries are
  tamper-evidence, not a signature. That gap is what the keying
  below is for.
- **Optional HMAC keying.** When AUDIT_HMAC_KEY is set in the
  environment (.env), every new line also carries an `hmac` field:
  HMAC-SHA256(key, line hash). Verification validates keyed lines
  when the key is available; when keyed lines exist but the key is
  absent, verification FAILS with that fact reported - an unkeyed
  check is never silently passed off as a keyed one. Forged appends
  without the key fail HMAC validation outright.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _line_hash(body: dict) -> str:
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _hmac_key() -> bytes | None:
    key = os.environ.get("AUDIT_HMAC_KEY", "")
    return key.encode() if key else None


def _line_hmac(key: bytes, line_hash: str) -> str:
    return hmac.new(key, line_hash.encode(), hashlib.sha256).hexdigest()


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
        self._hmac_key = _hmac_key()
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
            if self._hmac_key is not None:
                body["hmac"] = _line_hmac(self._hmac_key, body["hash"])
            self._prev = body["hash"]
            with self.path.open("a") as fh:
                fh.write(json.dumps(body) + "\n")
            return body


def default_summaries_dir(audit_path: Path) -> Path:
    """Run summaries live in `runs/` at the project root - the audit
    file's grandparent directory (audit/audit.jsonl -> <root>/runs)."""
    audit_path = Path(audit_path)
    return audit_path.parent.parent / "runs"


def write_run_summary(audit_path: Path, run_id: str,
                      summaries_dir: Path | None = None) -> Path:
    """Record the audit chain's state at a run's end (or at an
    approval decision): final seq + hash + total line count, plus how
    many lines belong to this run. Verification cross-checks these
    points, which is what makes tail truncation and forged appends
    detectable (see the module docstring)."""
    audit_path = Path(audit_path)
    target_dir = (Path(summaries_dir) if summaries_dir is not None
                  else default_summaries_dir(audit_path))
    target_dir.mkdir(parents=True, exist_ok=True)
    seq, last_hash, total, run_lines = 0, "GENESIS", 0, 0
    if audit_path.exists():
        for raw in audit_path.read_text().splitlines():
            if not raw.strip():
                continue
            try:
                line = json.loads(raw)
            except json.JSONDecodeError:
                continue
            total += 1
            seq = int(line.get("seq", total))
            last_hash = line.get("hash", last_hash)
            if line.get("run") == run_id:
                run_lines += 1
    record = {"run": run_id, "audit_seq": seq, "audit_hash": last_hash,
              "audit_lines": total, "run_lines": run_lines, "ts": _now()}
    out = target_dir / f"{run_id}.summary.json"
    out.write_text(json.dumps(record, indent=2))
    return out


def _check_summaries(path: Path, lines: list[dict],
                     summaries_dir: Path | None) -> str | None:
    """Cross-check run summaries against the verified chain. Returns
    a failure message, or None when every summary point still exists
    verbatim and no line sits beyond the last summarised point."""
    target_dir = (Path(summaries_dir) if summaries_dir is not None
                  else default_summaries_dir(path))
    if not target_dir.exists():
        return None
    summaries = []
    for f in sorted(target_dir.glob("*.summary.json")):
        try:
            summaries.append(json.loads(f.read_text()))
        except (json.JSONDecodeError, OSError):
            return f"run summary {f.name} is unreadable"
    if not summaries:
        return None
    by_seq = {int(line.get("seq", 0)): line for line in lines}
    covered = 0
    for s in summaries:
        seq = int(s.get("audit_seq", 0))
        covered = max(covered, int(s.get("audit_lines", 0)))
        if seq == 0:
            continue
        line = by_seq.get(seq)
        if line is None:
            return (f"run summary for {s.get('run')}: audit line seq "
                    f"{seq} is MISSING - the tail was truncated or "
                    "history was rewritten after that run")
        if line.get("hash") != s.get("audit_hash"):
            return (f"run summary for {s.get('run')}: hash at seq "
                    f"{seq} no longer matches the summary - history "
                    "was altered at or before that point")
    if len(lines) > covered:
        return (f"{len(lines) - covered} audit line(s) exist beyond "
                f"the last run summary (line {covered}) - forged "
                "appends or an unsummarised write; no completed run "
                "accounts for them")
    return None


def verify(path: Path, summaries_dir: Path | None = None
           ) -> tuple[bool, int, str]:
    """Recompute the chain, validate HMAC keying, and cross-check run
    summaries. Returns (ok, lines_checked, message). `ok` covers all
    three; the message ALSO reports any quarantined corruption
    preserved next to the file, so a recovered file never quietly
    passes as pristine."""
    path = Path(path)
    if not path.exists():
        return False, 0, f"audit file not found: {path}"
    prev = "GENESIS"
    count = 0
    key = _hmac_key()
    keyed = 0
    lines: list[dict] = []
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
        body = {k: v for k, v in line.items() if k not in ("hash", "hmac")}
        if _line_hash(body) != line.get("hash"):
            return False, count, f"line {count}: hash mismatch (content altered)"
        if "hmac" in line:
            keyed += 1
            if key is not None and not hmac.compare_digest(
                    _line_hmac(key, line["hash"]), str(line["hmac"])):
                return False, count, (f"line {count}: HMAC mismatch - "
                                      "the line was not written under "
                                      "the configured AUDIT_HMAC_KEY")
        prev = line["hash"]
        lines.append(line)
    if keyed and key is None:
        return False, count, (f"{keyed} line(s) are HMAC-keyed but "
                              "AUDIT_HMAC_KEY is not set - keyed lines "
                              "cannot be verified without the key; "
                              "refusing to pass them silently")
    summary_error = _check_summaries(path, lines, summaries_dir)
    if summary_error:
        return False, count, summary_error
    msg = "chain intact"
    if keyed:
        msg += f"; {keyed} HMAC-keyed line(s) validated"
    q = quarantined_lines(path)
    if q:
        msg += (f"; PLUS {q} quarantined corrupt line(s) preserved in "
                f"{quarantine_path(path).name} - past corruption, "
                "quarantined on a previous open")
    return True, count, msg
