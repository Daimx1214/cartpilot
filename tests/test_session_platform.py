"""Platform-branch tests for the process-tree helpers in
browser/session.py (the kill-switch watchdog's OS layer).

History: on Windows the demo died with `FileNotFoundError:
[WinError 3] ... '/proc'` because descendant enumeration read
/proc, which only exists on Linux. The helpers are now
platform-aware: /proc on POSIX, a Toolhelp32 snapshot on Windows,
and a safe empty-set degradation anywhere else.

The Windows branches cannot execute on this Linux CI box, so they
are exercised with mocks: the platform dispatch is forced and the
snapshot / TerminateProcess sources are replaced. What is verified
here is the dispatch, the tree math, the exe-name lookup and the
kill counting. The real Win32 calls themselves are only proven by
running the demo on an actual Windows machine.
"""
import os
import signal
import subprocess
import time

import pytest

from cartpilot.browser import session
from cartpilot.browser.session import (
    BrowserSession, _children_map, _cmdline, _descendant_pids,
    _descendants_from, _terminate_pid)

# (pid, ppid, exe name): python(100) -> node(200) -> chrome(300)
# -> chrome renderer(400); explorer(500) is unrelated.
FAKE_WINDOWS = [(100, 4, "python.exe"), (200, 100, "node.exe"),
                (300, 200, "chrome.exe"), (400, 300, "chrome.exe"),
                (500, 4, "explorer.exe")]


def test_descendants_tree_math():
    children = _children_map([(2, 1), (3, 1), (4, 2), (5, 4)])
    assert _descendants_from(children, 1) == {2, 3, 4, 5}
    assert _descendants_from(children, 2) == {4, 5}
    assert _descendants_from(children, 5) == set()


def test_descendant_pids_windows_dispatch(monkeypatch):
    monkeypatch.setattr(session, "_is_windows", lambda: True)
    monkeypatch.setattr(session, "_windows_entries",
                        lambda: FAKE_WINDOWS)
    assert _descendant_pids(100) == {200, 300, 400}
    assert _descendant_pids(500) == set()


def test_descendant_pids_missing_proc_degrades(monkeypatch):
    # The original Windows crash: no /proc at all. Enumeration must
    # degrade to an empty set, never raise into the run.
    monkeypatch.setattr(session, "_is_windows", lambda: False)

    def _boom(_path):
        raise FileNotFoundError(
            3, "The system cannot find the path specified", "/proc")

    monkeypatch.setattr(os, "listdir", _boom)
    assert _descendant_pids(os.getpid()) == set()


@pytest.mark.skipif(session._is_windows(),
                    reason="POSIX /proc path only")
def test_descendant_pids_posix_real_child():
    child = subprocess.Popen(["sleep", "30"])
    try:
        deadline = time.time() + 5
        while time.time() < deadline:
            if child.pid in _descendant_pids(os.getpid()):
                break
            time.sleep(0.1)
        assert child.pid in _descendant_pids(os.getpid())
    finally:
        child.terminate()
        child.wait(timeout=5)


def test_cmdline_windows_returns_exe_name(monkeypatch):
    monkeypatch.setattr(session, "_is_windows", lambda: True)
    monkeypatch.setattr(session, "_windows_entries",
                        lambda: FAKE_WINDOWS)
    assert _cmdline(300) == "chrome.exe"
    assert _cmdline(999) == ""


def test_terminate_pid_windows_dispatch(monkeypatch):
    seen = []
    monkeypatch.setattr(session, "_is_windows", lambda: True)
    monkeypatch.setattr(
        session, "_terminate_pid_windows",
        lambda pid: seen.append(pid) or pid == 300)
    assert _terminate_pid(300) is True
    assert _terminate_pid(999) is False
    assert seen == [300, 999]


def test_terminate_pid_posix(monkeypatch):
    monkeypatch.setattr(session, "_is_windows", lambda: False)
    if not hasattr(signal, "SIGKILL"):
        monkeypatch.setattr(signal, "SIGKILL", 9, raising=False)
    calls = []
    monkeypatch.setattr(
        os, "kill", lambda pid, sig: calls.append((pid, sig)))
    assert _terminate_pid(4242) is True
    assert calls == [(4242, signal.SIGKILL)]

    def _gone(_pid, _sig):
        raise ProcessLookupError

    monkeypatch.setattr(os, "kill", _gone)
    assert _terminate_pid(4242) is False


def test_force_kill_browser_windows_branch(monkeypatch):
    # The whole watchdog flow with the Windows branches forced:
    # launch-time roots, current descendants, exe-name check and
    # per-pid terminate - only Chromium pids may be killed.
    monkeypatch.setattr(session, "_is_windows", lambda: True)
    tree = {200, 300, 400}
    monkeypatch.setattr(session, "_descendant_pids",
                        lambda _pid: set(tree))
    monkeypatch.setattr(
        session, "_cmdline",
        lambda pid: "chrome.exe" if pid in (300, 400) else "node.exe")
    killed = []
    monkeypatch.setattr(session, "_terminate_pid_windows",
                        lambda pid: killed.append(pid) or True)
    s = BrowserSession()
    s._tree_roots = {200}
    assert s.force_kill_browser() == 2
    assert sorted(killed) == [300, 400]
