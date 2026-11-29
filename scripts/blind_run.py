"""Blind-drift run (fix pass, Item 2).

Starts the three sandbox shops with Shop A replaced by its BLIND
instance on :8107 (every control renamed to labels the agent has
never seen - see sandbox_shops/common.py), then runs job-blind.yml
with the ordinary Controller into evidence/blind/. The agent is told
nothing about the drift; the run either completes the full flow
(sign in, search, extract, compare, fill cart, verify, stop at
checkout) through the locator ladder's structural rungs and the
documented fallbacks, or it fails honestly in the trace.

Usage: python3 scripts/blind_run.py   (from the repo root)
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from cartpilot.config import load_dotenv, load_job  # noqa: E402
from cartpilot.controller import Controller  # noqa: E402
from sandbox_shops.common import make_shop  # noqa: E402
from sandbox_shops.run_shops import start_shops, stop_shops, wait_ready  # noqa: E402
from sandbox_shops.shop_a.app import CONFIG as A_CONFIG  # noqa: E402


def main() -> int:
    load_dotenv(ROOT)
    root = ROOT / "evidence" / "blind"
    root.mkdir(parents=True, exist_ok=True)
    blind_a = make_shop(replace(A_CONFIG, blind=True, overlays=True))
    servers = start_shops(extra_apps={"shop-a-blind": (blind_a, 8107)})
    try:
        if not wait_ready({"shop-a": 8107, "shop-b": 8102,
                           "shop-c": 8103}):
            print("blind run: shops did not come up")
            return 1
        job = load_job(ROOT / "job-blind.yml")
        result = Controller(root, job, force=True).run()
    finally:
        stop_shops(servers)
    print(f"blind run {result['run']}: {result['outcome']} - "
          f"{result.get('detail', '')}")
    print(f"trace: {root / 'traces' / (result['run'] + '.md')}")
    return 0 if result["outcome"] == "AWAIT_APPROVAL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
