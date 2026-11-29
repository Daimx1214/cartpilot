"""Run lock - one live run per project root.

Two runs sharing one root would interleave the hash-chained audit,
overwrite each other's traces, approvals and live state. A lock file
holding the owner's PID prevents that.

Semantics (final):
- Acquire is ATOMIC: the file is created with O_CREAT|O_EXCL, so two
  simultaneous starters cannot both win the check-then-write race.
- A second run refuses while the holder's PID is ALIVE - however old
  the lock is. There is no age-based takeover of a live holder.
- The holder refreshes the lock's timestamp (heartbeat, `touch()`)
  at every supplier boundary, so a live long run's lock stays fresh.
- Takeover happens ONLY when the holder process is dead (or the file
  is unreadable, e.g. torn by a crash mid-create): a crashed run must
  not brick the schedule.
- Known blind spot: PID reuse. If a dead holder's PID has been
  recycled by an unrelated process, a new run refuses until that
  process exits or an operator deletes state/run.lock by hand.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path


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
    def __init__(self, path: Path):
        self.path = Path(path)
        self._owned = False

    def _read_holder(self) -> tuple[int, float]:
        try:
            data = json.loads(self.path.read_text())
            return int(data["pid"]), float(data["ts"])
        except Exception:
            return 0, 0.0

    def _create_exclusive(self) -> bool:
        """Atomically create the lock file with our PID. False if it
        already exists."""
        try:
            fd = os.open(self.path,
                         os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w") as fh:
            fh.write(json.dumps({"pid": os.getpid(), "ts": time.time()}))
        return True

    def acquire(self) -> tuple[bool, str]:
        """(True, "") if the lock is ours; (False, holder description)
        if a live run already holds it."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _attempt in range(4):
            if self._create_exclusive():
                self._owned = True
                return True, ""
            # The file exists. A just-created lock can be momentarily
            # empty while its owner writes - re-read briefly before
            # judging it abandoned.
            pid, ts = 0, 0.0
            for _ in range(10):
                pid, ts = self._read_holder()
                if pid:
                    break
                time.sleep(0.05)
            if pid and pid != os.getpid() and _pid_alive(pid):
                return False, (f"run lock held by pid {pid} "
                               f"(locked {int(time.time() - ts)}s ago)")
            # Dead owner, our own PID, or an unreadable file: the
            # lock is abandoned - remove it and retry the atomic
            # create.
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass
        return False, "run lock contention: could not acquire"

    def touch(self) -> None:
        """Heartbeat: refresh the lock's timestamp while we hold it,
        so a live long run is never mistaken for a stale one. The
        rewrite goes through a temp file + os.replace so a concurrent
        reader never sees a torn lock."""
        if not self._owned:
            return
        pid, _ = self._read_holder()
        if pid != os.getpid():
            return
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(json.dumps(
                {"pid": os.getpid(), "ts": time.time()}))
            os.replace(tmp, self.path)
        except OSError:
            pass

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
