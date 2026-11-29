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


def cmd_schedule(args) -> int:
    root = _root()
    _prepare(root)
    job = load_job(Path(args.job))
    runs_file = root / "state" / "job_runs.json"
    last = None
    if runs_file.exists():
        last = json.loads(runs_file.read_text()).get(job.job, {}).get("date")
    due = True
    if last:
        due = date.fromisoformat(last) <= date.today() - timedelta(days=7)
    if not due:
        print(f"schedule: '{job.job}' last ran {last}; weekly job not due")
        return 0
    print(f"schedule: '{job.job}' is due; running")
    _maybe_clear_stop(root, args)
    servers = _start_shops()
    try:
        result = Controller(root, job, force=True,
                            headless=not args.headed).run()
    finally:
        _stop_shops(servers)
    _print_result(result, root)
    # The run's outcome IS the schedule command's outcome: automation
    # chaining on this exit code must see FAILED_SAFE / HALTED.
    return 0 if result["outcome"] in ("AWAIT_APPROVAL", "NEEDS_HUMAN",
                                       "SKIPPED") else 1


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
    serve(root, port=args.port)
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
              f"(recorded in the audit log - no payment action exists)")
        return 0
    for f in sorted(approvals.glob("*.json")):
        rec = json.loads(f.read_text())
        print(f"  {rec['run']}: {rec['status']} - winner {rec['winner']}, "
              f"total {rec['total']}, cart verified: {rec['cart_verified']}")
    return 0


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
    p.set_defaults(fn=cmd_schedule)
    p = sub.add_parser("shops"); p.set_defaults(fn=cmd_shops)
    p = sub.add_parser("serve"); p.add_argument("--port", type=int, default=8200)
    p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("doctor"); p.set_defaults(fn=cmd_doctor)
    p = sub.add_parser("audit"); p.add_argument("--verify", action="store_true")
    p.set_defaults(fn=cmd_audit)
    p = sub.add_parser("approve")
    p.add_argument("--run"); p.add_argument("--decision",
                                            choices=["approved", "rejected"])
    p.set_defaults(fn=cmd_approve)
    p = sub.add_parser("trappack"); p.set_defaults(fn=cmd_trappack)
    p = sub.add_parser("kill"); p.set_defaults(fn=cmd_kill)
    p = sub.add_parser("reset"); p.set_defaults(fn=cmd_reset)

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
