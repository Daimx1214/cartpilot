"""B21 - Kill switch. A STOP file (or the dashboard kill button, which
creates the same file) halts the agent. Three layers enforce it:

  1. the gate checks it before every single action;
  2. the browser tool layer re-checks it inside long waits;
  3. a watchdog thread (KillWatchdog, below) polls the STOP file and,
     the moment it appears, force-kills the browser at OS level -
     because a single in-flight browser call (a navigation, a click
     waiting out its timeout) cannot be interrupted by layers 1-2
     until it returns, and under heavy CPU load that return can take
     seconds. The watchdog is what keeps the wall-clock halt inside
     the 2-second target under load, not just on an idle machine.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable


def stop_file_path(root: Path) -> Path:
    override = os.environ.get("CARTPILOT_STOP_FILE")
    if override:
        return Path(override)
    return Path(root) / ".cartpilot-stop"


class KillSwitch:
    def __init__(self, root: Path):
        self.path = stop_file_path(root)

    def engaged(self) -> bool:
        return self.path.exists()

    def engage(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("STOP\n")

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


class KillWatchdog:
    """Daemon thread that watches the STOP file during a run.

    Polls every `interval` seconds (0.1 by default). The first time
    the STOP file is seen, `on_stop` is invoked exactly once - the
    controller wires it to BrowserSession.force_kill_browser, which
    SIGKILLs the session's Chromium tree. That aborts whatever
    Playwright call is in flight in the run thread (it raises
    TargetClosedError there), and the controller maps the failure to
    HALTED because the STOP file is engaged. The watchdog never calls
    a Playwright method itself: the sync API refuses calls from a
    thread other than the one that created the session.

    If the run started with STOP already present the controller
    refuses to run at all, so the watchdog only ever fires on a
    mid-run stop."""

    def __init__(self, kill: KillSwitch, on_stop: Callable[[], None],
                 interval: float = 0.1):
        self.kill = kill
        self.on_stop = on_stop
        self.interval = interval
        self.fired = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            if self.kill.engaged():
                self.fired = True
                try:
                    self.on_stop()
                except Exception:
                    pass  # the gate still stops the run at the next
                    # action even if the force-kill itself failed
                return

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop,
                                        name="kill-watchdog",
                                        daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
