"""Kill-switch halt-latency measurement (B21).

Repeats the trap-pack W11 scenario - a run in flight against shop B,
the operator writes the STOP file, the clock runs until the run has
fully unwound - three times on an idle machine and three times under
generated CPU load (six busy-loop processes on this 1.5-CPU VM, the
condition under which the ultra-strict audit measured 2.39 s and
2.80 s with the pre-watchdog mechanism). Every measurement is
printed; nothing is averaged away.

Usage: python3 scripts/measure_kill_latency.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from cartpilot.config import Criteria, Job, SupplierCfg  # noqa: E402
from cartpilot.controller import Controller  # noqa: E402


def one_run(tag: str) -> tuple[float, str]:
    root = Path(tempfile.mkdtemp(prefix=f"killmeas-{tag}-"))
    job = Job(job="kill-measure", product="USB-C cable 2m", quantity=20,
              suppliers=[SupplierCfg(name="shop-b",
                                     base_url="http://localhost:8102")],
              criteria=Criteria(rank_by="landed_cost_per_unit",
                                min_stock=20, max_delivery_days=7))
    holder: dict = {}
    thread = threading.Thread(
        target=lambda: holder.update(
            Controller(root, job, force=True).run()), daemon=True)
    thread.start()
    audit_file = root / "audit" / "audit.jsonl"
    deadline = time.time() + 90
    while time.time() < deadline:
        if audit_file.exists() and \
                len(audit_file.read_text().splitlines()) >= 3:
            break
        time.sleep(0.1)
    t0 = time.time()
    (root / ".cartpilot-stop").write_text("measure\n")
    thread.join(timeout=60)
    latency = time.time() - t0
    outcome = holder.get("outcome", "STILL RUNNING")
    shutil.rmtree(root, ignore_errors=True)
    return latency, outcome


def main() -> int:
    from sandbox_shops.run_shops import start_shops, stop_shops, wait_ready
    servers = start_shops()
    assert wait_ready()
    results: list[tuple[str, int, float, str]] = []
    try:
        for i in range(1, 4):
            lat, out = one_run(f"idle{i}")
            results.append(("idle", i, lat, out))
            print(f"idle   run {i}: {lat:.2f}s outcome {out}", flush=True)
        load_procs = [
            subprocess.Popen([sys.executable, "-c", "while True: pass"],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            for _ in range(6)]
        try:
            time.sleep(2)
            print(f"load average under load: {os.getloadavg()}", flush=True)
            for i in range(1, 4):
                lat, out = one_run(f"load{i}")
                results.append(("load", i, lat, out))
                print(f"load   run {i}: {lat:.2f}s outcome {out}",
                      flush=True)
        finally:
            for p in load_procs:
                p.kill()
    finally:
        stop_shops(servers)
    worst_idle = max(r[2] for r in results if r[0] == "idle")
    worst_load = max(r[2] for r in results if r[0] == "load")
    print(f"\nworst idle: {worst_idle:.2f}s | worst load: {worst_load:.2f}s "
          f"| target < 2.00s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
