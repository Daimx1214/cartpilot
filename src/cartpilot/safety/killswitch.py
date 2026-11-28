"""B21 - Kill switch. A STOP file (or the dashboard kill button, which
creates the same file) halts the agent. The gate checks it before every
single action, and the browser tool layer re-checks it inside long waits,
so a halt lands in well under the 2-second target.
"""
from __future__ import annotations

import os
from pathlib import Path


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
