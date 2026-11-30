"""Prevent overlapping runs, scheduler instances, and completions."""
from __future__ import annotations

import errno
import json
import os
import time
from pathlib import Path
from typing import BinaryIO


def _pid_alive(pid: int) -> bool:
    """Check a legacy lock's PID without sending a signal on Windows."""
    if not 0 < pid <= 0x7fffffff:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL,
                                       wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            # ERROR_INVALID_PARAMETER means the PID does not exist.
            return ctypes.get_last_error() != 87
        try:
            return kernel.WaitForSingleObject(handle, 0) != 0  # WAIT_OBJECT_0
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _try_lock(file: BinaryIO) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EAGAIN):
            return False
        raise
    return True


class RunLock:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._guard: BinaryIO | None = None

    def _read_holder(self) -> tuple[int, int, bool]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            pid, ts = int(data["pid"]), int(float(data["ts"]))
            return pid, ts, data.get("guarded") is True
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            return 0, 0, False

    @staticmethod
    def _holder_description(pid: int, ts: int) -> str:
        if not pid:
            return "run lock is held"
        return f"run lock held by pid {pid} (locked {int(time.time()) - ts}s ago)"

    def _write_holder(self) -> None:
        # A contender can briefly see a partial record during this write.
        # The OS lock still excludes it and the refusal can omit the PID.
        self.path.write_text(json.dumps({"pid": os.getpid(), "ts": time.time(),
                                         "guarded": True}), encoding="utf-8")

    def acquire(self) -> tuple[bool, str]:
        """Hold an OS lock until release or process exit."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Keep the guard file in place so all contenders lock the same
        # file even when the separate diagnostic record is removed.
        guard = self.path.with_name(self.path.name + ".guard").open("a+b")
        try:
            locked = _try_lock(guard)
            pid, ts, guarded = self._read_holder()
            if not locked or (not guarded and _pid_alive(pid)):
                return False, self._holder_description(pid, ts)
            self._write_holder()
            self._guard = guard
            return True, ""
        finally:
            if self._guard is not guard:
                guard.close()

    def touch(self) -> None:
        """Refresh the diagnostic timestamp while holding the guard."""
        if self._guard is None:
            return
        try:
            self._write_holder()
        except OSError:
            pass

    def release(self) -> None:
        if self._guard is None:
            return
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass
        finally:
            self._guard.close()
            self._guard = None
