"""Run lock - one live run per project root.

Two runs sharing one root would interleave the hash-chained audit,
overwrite each other's traces, approvals and live state. A lock file
holding the owner's PID prevents that: a second run refuses with a
clear message. A lock whose owner is dead, or older than the stale
threshold, is taken over - a crashed run must not brick the schedule.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

STALE_AFTER_S = 30 * 60


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class RunLock:
    def __init__(self, path: Path, stale_after_s: int = STALE_AFTER_S):
        self.path = Path(path)
        self.stale_after_s = stale_after_s
        self._owned = False

    def acquire(self) -> tuple[bool, str]:
        """(True, "") if the lock is ours; (False, holder description)
        if a live run already holds it."""
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text())
                pid, ts = int(data["pid"]), float(data["ts"])
            except Exception:
                pid, ts = 0, 0.0
            fresh = (time.time() - ts) < self.stale_after_s
            if pid and pid != os.getpid() and _pid_alive(pid) and fresh:
                return False, (f"run lock held by pid {pid} "
                               f"(locked {int(time.time() - ts)}s ago)")
            # Dead owner or stale lock: take over.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(
            {"pid": os.getpid(), "ts": time.time()}))
        self._owned = True
        return True, ""

    def release(self) -> None:
        if not self._owned:
            return
        try:
            data = json.loads(self.path.read_text())
            if int(data.get("pid", 0)) == os.getpid():
                self.path.unlink()
        except Exception:
            pass
        self._owned = False
