"""Deployed demo entrypoint (Hugging Face Spaces, Docker SDK).

Serves the CartPilot dashboard on 0.0.0.0:$PORT (7860 by default)
with web-run enabled, so a visitor can press "Run demo" and watch the
sandbox procurement run live - browser only, no terminal. Web runs
are restricted to the localhost sandbox demo in code
(cartpilot.webrun); real-shop jobs cannot be started from the web.

Local use stays the CLI: `cartpilot serve` binds 127.0.0.1 and has no
Run button unless CARTPILOT_WEB_RUN=1 is set by the operator.
"""
import os
from pathlib import Path

os.environ.setdefault("CARTPILOT_WEB_RUN", "1")

from cartpilot.dashboard.server import serve  # noqa: E402

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    os.environ.setdefault("CARTPILOT_ROOT", str(root))
    serve(root, port=int(os.environ.get("PORT", "7860")), host="0.0.0.0")
