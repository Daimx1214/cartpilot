"""CartPilot CLI.

  cartpilot demo job.yml     start the sandbox shops and run end-to-end
  cartpilot run job.yml      run one job (shops must already be up)
  cartpilot schedule job.yml run only if the weekly job is due (B2)
  cartpilot shops            start the three sandbox shops (B29)
  cartpilot serve            live dashboard + replay viewer (B27/B32)
  cartpilot doctor           environment checks (B31)
  cartpilot audit --verify   verify the hash-chained audit trail (B22)
  cartpilot approve ...      list / decide approval items (B18)
  cartpilot trappack         run the official + own trap suites (B30)
  cartpilot kill             engage the kill switch (B21)
  cartpilot reset            clear the kill switch (explicit operator
                             action - a run REFUSES to start while a
                             STOP file is present; it never clears one
                             itself)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT_HINT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_HINT))  # so sandbox_shops is importable anywhere

from .config import load_dotenv, load_job, project_root  # noqa: E402
from .controller import Controller  # noqa: E402
from .safety.audit import verify as audit_verify  # noqa: E402
from .safety.killswitch import KillSwitch  # noqa: E402


def _root() -> Path:
    return project_root()


def _prepare(root: Path) -> None:
    if not (root / ".env").exists() and (root / ".env.example").exists():
        (root / ".env").write_text((root / ".env.example").read_text())
    load_dotenv(root)


def _start_shops():
    from sandbox_shops.run_shops import start_shops, wait_ready
    servers = start_shops()
    if not wait_ready():
        raise SystemExit("sandbox shops did not come up on 8101-8103")
    return servers


def _stop_shops(servers) -> None:
    from sandbox_shops.run_shops import stop_shops
    stop_shops(servers)


def _print_result(result: dict, root: Path) -> None:
    print(f"run {result['run']}: {result['outcome']}"
          + (f" - {result.get('detail') or result.get('reason', '')}" if
             result.get("detail") or result.get("reason") else ""))
    trace = root / "traces" / f"{result['run']}.md"
    if trace.exists():
        print(f"trace: {trace}")
    approval = root / "approvals" / f"{result['run']}.md"
    if approval.exists():
        print(f"approval: {approval}")


def _maybe_clear_stop(root: Path, args) -> None:
    if getattr(args, "clear_stop", False):
        KillSwitch(root).clear()
        print("kill switch cleared by explicit operator flag (--clear-stop)")


def cmd_demo(args) -> int:
    root = _root()
    _prepare(root)
    _maybe_clear_stop(root, args)
    servers = _start_shops()
    try:
        job = load_job(Path(args.job))
        result = Controller(root, job, force=True,
                            headless=not args.headed).run()
    finally:
        _stop_shops(servers)
    _print_result(result, root)
    return 0 if result["outcome"] in ("AWAIT_APPROVAL", "NEEDS_HUMAN",
                                       "SKIPPED") else 1


def cmd_run(args) -> int:
    root = _root()
    _prepare(root)
    _maybe_clear_stop(root, args)
    job = load_job(Path(args.job))
    result = Controller(root, job, force=args.force,
                        headless=not args.headed).run()
    _print_result(result, root)
    return 0 if result["outcome"] in ("AWAIT_APPROVAL", "NEEDS_HUMAN",
                                       "SKIPPED") else 1


def _job_last_run(root: Path, job) -> str | None:
    runs_file = root / "state" / "job_runs.json"
    if runs_file.exists():
        return json.loads(runs_file.read_text()).get(job.job, {}).get("date")
    return None


def _job_due(root: Path, job) -> bool:
    last = _job_last_run(root, job)
    if not last:
        return True
    return date.fromisoformat(last) <= date.today() - timedelta(days=7)


def _run_due_job(root: Path, job, *, headed: bool = False) -> dict:
    """One scheduled execution: shops up, controller run (which takes
    the run lock and applies same-day idempotency itself), shops down."""
    servers = _start_shops()
    try:
        return Controller(root, job, force=True,
                          headless=not headed).run()
    finally:
        _stop_shops(servers)


def cmd_schedule(args) -> int:
    root = _root()
    _prepare(root)
    if getattr(args, "daemon", False):
        return cmd_schedule_daemon(args, root)
    job = load_job(Path(args.job))
    if not _job_due(root, job):
        print(f"schedule: '{job.job}' last ran "
              f"{_job_last_run(root, job)}; weekly job not due")
        return 0
    print(f"schedule: '{job.job}' is due; running")
    _maybe_clear_stop(root, args)
    result = _run_due_job(root, job, headed=args.headed)
    _print_result(result, root)
    # The run's outcome IS the schedule command's outcome: automation
    # chaining on this exit code must see FAILED_SAFE / HALTED.
    return 0 if result["outcome"] in ("AWAIT_APPROVAL", "NEEDS_HUMAN",
                                       "SKIPPED") else 1


_DAEMON_LOG_MAX_BYTES = 1_000_000


def _daemon_log(root: Path, entry: dict) -> None:
    entry = {"ts": _now_iso(), **entry}
    log_path = root / "state" / "scheduler.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        # Size-capped rotation (one backup): a daemon that wakes every
        # few minutes for months must not grow its log without bound.
        if log_path.exists() and \
                log_path.stat().st_size >= _DAEMON_LOG_MAX_BYTES:
            log_path.replace(log_path.with_name("scheduler.log.1"))
    except OSError:
        pass
    with log_path.open("a") as fh:
        fh.write(json.dumps(entry) + "\n")
    print(f"daemon: {entry['event']} - "
          f"{entry.get('detail', entry.get('outcome', ''))}")


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def run_daemon(root: Path, job_path: Path, *, interval_seconds: float = 300,
               max_wakes: int | None = None, runner=None,
               stop_event=None) -> int:
    """`schedule --daemon`: a foreground scheduler loop.

    Wakes every `interval_seconds`, checks whether the job is due
    (same weekly rule as the one-shot command), and runs due jobs
    through the ordinary Controller path - so the run lock and
    same-day idempotency apply exactly as for a manual run. Every
    wake and run is appended to state/scheduler.log as a JSON line.
    A second daemon instance is refused by the scheduler lock.
    Stops cleanly on SIGINT/SIGTERM (or when `stop_event` is set):
    the current sleep is interrupted, the lock is released, and the
    shutdown is logged. `runner`/`max_wakes`/`stop_event` exist so
    tests can drive the loop without real browser runs.
    """
    import signal
    import threading

    from .safety.runlock import RunLock
    job = load_job(Path(job_path))
    if stop_event is None:
        stop_event = threading.Event()
        def _handle(signum, frame):  # noqa: ARG001 - signal signature
            stop_event.set()
        signal.signal(signal.SIGINT, _handle)
        signal.signal(signal.SIGTERM, _handle)
    lock = RunLock(root / "state" / "scheduler.lock")
    acquired, holder = lock.acquire()
    if not acquired:
        print(f"daemon: refusing to start - {holder} "
              "(another scheduler instance is running)")
        return 1
    run = runner or (lambda: _run_due_job(root, job))
    wakes = 0
    try:
        _daemon_log(root, {"event": "start", "job": job.job,
                           "detail": f"interval {interval_seconds}s; "
                                     "Ctrl+C / SIGTERM to stop"})
        while not stop_event.is_set():
            wakes += 1
            if _job_due(root, job):
                try:
                    result = run()
                    _daemon_log(root, {
                        "event": "run", "job": job.job,
                        "run_id": result.get("run"),
                        "outcome": result.get("outcome"),
                        "detail": result.get("detail", "")})
                except Exception as exc:  # a failed run never kills the daemon
                    _daemon_log(root, {
                        "event": "run-error", "job": job.job,
                        "detail": f"{type(exc).__name__}: {exc}"})
            else:
                _daemon_log(root, {
                    "event": "wake", "job": job.job,
                    "detail": f"not due (last ran "
                              f"{_job_last_run(root, job)})"})
            if max_wakes is not None and wakes >= max_wakes:
                break
            stop_event.wait(interval_seconds)
    finally:
        lock.release()
        _daemon_log(root, {"event": "shutdown", "job": job.job,
                           "detail": f"clean stop after {wakes} wake(s)"})
    return 0


def cmd_schedule_daemon(args, root: Path) -> int:
    _maybe_clear_stop(root, args)
    return run_daemon(root, Path(args.job),
                      interval_seconds=args.interval * 60)


def cmd_shops(args) -> int:
    servers = _start_shops()
    print("sandbox shops up: shop-a http://localhost:8101, "
          "shop-b http://localhost:8102, shop-c http://localhost:8103")
    print("Ctrl+C to stop")
    try:
        import time
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        _stop_shops(servers)
    return 0


def cmd_serve(args) -> int:
    root = _root()
    _prepare(root)
    from .dashboard.server import serve
    print(f"dashboard: http://127.0.0.1:{args.port}/  "
          f"replay: http://127.0.0.1:{args.port}/replay")
    serve(root, port=args.port, host=args.host)
    return 0


def cmd_doctor(args) -> int:
    root = _root()
    _prepare(root)
    from .browser.session import chromium_status
    from .safety.killswitch import stop_file_path
    from .safety.vault import Vault
    checks = []
    status = chromium_status()
    exe = status["path"]
    checks.append(("chromium (Playwright)", bool(exe),
                   (f"{exe} ({status['note']})" if exe else
                    "not found - run: make setup "
                    "(installs the browser binary)")))
    job = load_job(root / "job.yml")
    for sup in job.suppliers:
        try:
            with urllib.request.urlopen(sup.base_url + "/", timeout=2) as resp:
                checks.append((f"{sup.name} reachable", resp.status == 200,
                               sup.base_url))
        except Exception as exc:
            checks.append((f"{sup.name} reachable", False,
                           f"{sup.base_url} ({type(exc).__name__}) - "
                           "start with: cartpilot shops"))
    vault = Vault([s.model_dump() for s in job.suppliers])
    for sup in job.suppliers:
        checks.append((f"credentials for {sup.name}", vault.has(sup.name),
                       "from .env" if vault.has(sup.name) else "missing in .env"))
    # The kill-switch check probes the REAL STOP-file location (the
    # project root by default), not an unrelated state directory.
    stop_path = stop_file_path(root)
    probe = stop_path.parent / ".doctor-probe"
    try:
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.write_text("x")
        probe.unlink()
        checks.append(("kill switch location writable", True,
                       f"STOP file: {stop_path}"))
    except Exception as exc:
        checks.append(("kill switch location writable", False, str(exc)))
    checks.append(("keenable assist (optional)",
                   bool(os.environ.get("KEENABLE_API_KEY")),
                   "key present" if os.environ.get("KEENABLE_API_KEY")
                   else "no key - assist disabled, run unaffected"))
    width = max(len(name) for name, _, _ in checks)
    all_ok = True
    for name, ok, detail in checks:
        essential = not name.startswith("keenable")
        if not ok and essential:
            all_ok = False
        print(f"  [{'OK' if ok else '--'}] {name:<{width}}  {detail}")
    print("doctor:", "all essential checks passed" if all_ok else
          "essential checks FAILED")
    return 0 if all_ok else 1


def cmd_audit(args) -> int:
    root = _root()
    # Load .env like every other command: since `make setup`
    # auto-generates AUDIT_HMAC_KEY into it, verification must see
    # the key or every keyed line fails as "key absent" on a
    # correctly set-up machine.
    _prepare(root)
    from .safety.audit import quarantine_path, quarantined_lines
    path = root / "audit" / "audit.jsonl"
    ok, count, msg = audit_verify(path)
    print(f"audit chain {'OK' if ok else 'BROKEN'} - {count} lines, {msg}")
    q = quarantined_lines(path)
    if q:
        # Quarantined lines are evidence of past corruption that a
        # writer recovered from. Verification must surface them and
        # fail - a recovered file is not a pristine file.
        print(f"audit quarantine: {q} corrupt line(s) preserved in "
              f"{quarantine_path(path).name} - past corruption was "
              "quarantined on a previous open; verification FAILS on "
              "this evidence")
        return 1
    return 0 if ok else 1


def cmd_approve(args) -> int:
    root = _root()
    _prepare(root)
    from .report.report import decide_approval
    from .safety.audit import AuditLog
    approvals = root / "approvals"
    if args.run:
        if not args.decision:
            print("error: --decision is required with --run "
                  "(approved|rejected); a decision is never defaulted")
            return 2
        try:
            record = decide_approval(
                approvals, args.run, args.decision,
                audit=AuditLog(root / "audit" / "audit.jsonl"))
        except FileNotFoundError:
            print(f"error: no approval item for {args.run}")
            return 1
        except ValueError as exc:
            print(f"error: {exc}")
            return 1
        print(f"{args.run}: {record['status']} "
              f"(decision recorded in the audit log; the decision "
              "itself moves no money - an approved sandbox order can "
              "be completed with: cartpilot complete --run "
              f"{args.run})")
        return 0
    for f in sorted(approvals.glob("*.json")):
        rec = json.loads(f.read_text())
        print(f"  {rec['run']}: {rec['status']} - winner {rec['winner']}, "
              f"total {rec['total']}, cart verified: {rec['cart_verified']}")
    return 0


def cmd_complete(args) -> int:
    """Complete an APPROVED run's order on its sandbox store.

    This is the only payment-shaped command in CartPilot, and it is
    fenced in complete.py: approved record + strict mode + priced
    basket + localhost sandbox winner, cart re-verified against the
    approval record, one permitted payment POST, success only on
    the store's own order confirmation."""
    root = _root()
    _prepare(root)
    from .complete import SandboxCompleter
    from .config import load_job
    job = load_job(root / args.job)
    result = SandboxCompleter(root).complete(args.run, job)
    if result.get("status") == "completed":
        print(f"{args.run}: sandbox order COMPLETED - order id "
              f"{result['order_id']} at {result['supplier']} "
              f"(probe confirmed: {result['store_probe_confirmed']}; "
              "fake test card, no real money moved)")
        return 0
    print(f"{args.run}: completion {result.get('status')}: "
          f"{result.get('reason')}")
    return 1


def cmd_trappack(args) -> int:
    root = _root()
    _prepare(root)
    from trappack.run_trappack import run_all
    return run_all(root)


def cmd_kill(args) -> int:
    root = _root()
    KillSwitch(root).engage()
    print(f"kill switch engaged: {KillSwitch(root).path}")
    return 0


def cmd_reset(args) -> int:
    root = _root()
    KillSwitch(root).clear()
    print(f"kill switch cleared: {KillSwitch(root).path} "
          "(explicit operator action)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cartpilot",
                                     description="CartPilot browser agent")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("demo"); p.add_argument("job")
    p.add_argument("--headed", action="store_true")
    p.add_argument("--clear-stop", action="store_true")
    p.set_defaults(fn=cmd_demo)
    p = sub.add_parser("run"); p.add_argument("job")
    p.add_argument("--force", action="store_true")
    p.add_argument("--headed", action="store_true")
    p.add_argument("--clear-stop", action="store_true")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("schedule"); p.add_argument("job")
    p.add_argument("--headed", action="store_true")
    p.add_argument("--clear-stop", action="store_true")
    p.add_argument("--daemon", action="store_true",
                   help="stay in the foreground and run the job whenever "
                        "it falls due (see also: cron, README)")
    p.add_argument("--interval", type=int, default=5,
                   help="daemon wake interval in minutes (default 5)")
    p.set_defaults(fn=cmd_schedule)
    p = sub.add_parser("shops"); p.set_defaults(fn=cmd_shops)
    p = sub.add_parser("serve"); p.add_argument("--port", type=int, default=8200)
    p.add_argument("--host", default="127.0.0.1")
    p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("doctor"); p.set_defaults(fn=cmd_doctor)
    p = sub.add_parser("audit"); p.add_argument("--verify", action="store_true")
    p.set_defaults(fn=cmd_audit)
    p = sub.add_parser("approve")
    p.add_argument("--run"); p.add_argument("--decision",
                                            choices=["approved", "rejected"])
    p.set_defaults(fn=cmd_approve)
    p = sub.add_parser("complete")
    p.add_argument("--run", required=True)
    p.add_argument("--job", default="job.yml",
                   help="the job file whose supplier list the run "
                        "used (default: job.yml)")
    p.set_defaults(fn=cmd_complete)
    p = sub.add_parser("trappack"); p.set_defaults(fn=cmd_trappack)
    p = sub.add_parser("kill"); p.set_defaults(fn=cmd_kill)
    p = sub.add_parser("reset"); p.set_defaults(fn=cmd_reset)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
