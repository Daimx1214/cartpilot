"""Web-triggered sandbox demo runs (the dashboard "Run demo" button).

This module exists so the deployed demo instance can be driven from a
browser alone - no terminal. It is deliberately narrow:

- The ONLY job the web can start is the sandbox demo, ``job.yml``. The
  job path is fixed in code; it is never a request parameter, so no
  caller can point the web runner at ``job-pricewatch.yml``,
  ``job-real.yml`` or any other file.
- Before a run starts, the loaded job is re-checked in code: every
  supplier ``base_url`` must point at localhost and
  ``safety.allow_domains`` must be localhost-only. A real-shop job is
  refused even if its file is swapped onto disk under the demo's name.
- Whether the web run exists at all is an operator decision:
  ``CARTPILOT_WEB_RUN=1`` in the environment (the deployed instance
  sets it; a plain local ``cartpilot serve`` does not get a Run
  button). The dashboard enforces the same flag server-side.

The run itself is exactly the CLI's ``demo`` path - sandbox shops up,
one ``Controller`` run, shops down - executed on a background thread so
the dashboard stays responsive and its SSE stream can show the run
live. Nothing about the run's own semantics changes: the kill switch
still refuses a start while STOP is present, and this module never
clears a STOP file (reset stays an explicit operator action, exposed
in the dashboard as its own button, mirroring ``cartpilot reset``).
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

# sandbox_shops lives at the repo root, not inside the package - the
# same sys.path shim the CLI applies.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def web_run_enabled() -> bool:
    return os.environ.get("CARTPILOT_WEB_RUN", "").strip().lower() in (
        "1", "true", "yes", "on")


def assert_sandbox_job(job) -> None:
    """Refuse any job that is not the localhost sandbox demo."""
    for sup in job.suppliers:
        host = urlparse(sup.base_url).hostname or ""
        if host not in LOCAL_HOSTS:
            raise ValueError(
                f"web runs are sandbox-only: supplier {sup.name!r} "
                f"points at {sup.base_url!r}, not localhost")
    domains = {str(d).lower() for d in (job.safety.allow_domains or [])}
    if not domains or not domains <= LOCAL_HOSTS:
        raise ValueError(
            "web runs are sandbox-only: safety.allow_domains must be "
            f"localhost-only, got {sorted(domains)}")


def run_sandbox_demo(root: Path, list_text: str | None = None) -> dict:
    """The CLI demo path, minus the printing: shops up, run, shops down.

    With ``list_text`` (the chat workflow), the shopper's typed list
    is parsed by the deterministic list parser and replaces the
    template job's product: the job keeps job.yml's suppliers,
    criteria and safety block, but shops for the parsed basket.
    Parse errors raise ValueError BEFORE anything runs - the list
    is never guessed at."""
    from .config import ItemCfg, load_dotenv, load_job
    from .controller import Controller

    root = Path(root)
    if not (root / ".env").exists() and (root / ".env.example").exists():
        (root / ".env").write_text((root / ".env.example").read_text())
    load_dotenv(root)

    job = load_job(root / "job.yml")
    if list_text is not None and list_text.strip():
        from .extract.listparse import parse_shopping_list
        parsed = parse_shopping_list(list_text)
        if not parsed.ok:
            raise ValueError(
                "could not understand the shopping list: "
                + "; ".join(parsed.errors))
        job = job.model_copy(update={
            "job": "web-shopping",
            "items": [ItemCfg(product=it.product, quantity=it.quantity)
                      for it in parsed.items],
            "product": parsed.items[0].product,
            "quantity": parsed.items[0].quantity,
            "request_text": list_text.strip(),
        })
    assert_sandbox_job(job)

    from sandbox_shops.run_shops import ensure_shops, stop_shops
    servers = ensure_shops()
    try:
        return Controller(root, job, force=True, headless=True).run()
    finally:
        if servers:
            stop_shops(servers)


class DemoRunner:
    """Runs the sandbox demo on a background thread, at most one at a
    time, and keeps the last run's status for the dashboard."""

    def __init__(self, root: Path, run_fn=None):
        self.root = Path(root)
        self._run_fn = run_fn or run_sandbox_demo
        self._lock = threading.Lock()
        self._on_finish = None
        self._status = {
            "running": False, "run": None, "outcome": None,
            "detail": None, "error": None, "owner_id": None,
            "started_at": None, "finished_at": None,
        }

    def set_on_finish(self, callback) -> None:
        """Called with the finished status dict after every run —
        the dashboard uses it to stamp the run with its owner's
        account (per-user data isolation)."""
        self._on_finish = callback

    def status(self) -> dict:
        with self._lock:
            return dict(self._status)

    def start(self, list_text: str | None = None,
              owner_id: int | None = None) -> bool:
        """True if a run was started, False if one is already going."""
        with self._lock:
            if self._status["running"]:
                return False
            self._status = {
                "running": True, "run": None, "outcome": None,
                "detail": None, "error": None, "owner_id": owner_id,
                "started_at": time.time(), "finished_at": None,
            }
        threading.Thread(target=self._work, args=(list_text,),
                         daemon=True, name="cartpilot-web-run").start()
        return True

    def _work(self, list_text: str | None = None) -> None:
        try:
            import inspect
            if len(inspect.signature(self._run_fn).parameters) >= 2:
                result = self._run_fn(self.root, list_text)
            else:  # test stubs and other one-argument runners
                result = self._run_fn(self.root)
            update = {
                "run": result.get("run"),
                "outcome": result.get("outcome"),
                "detail": result.get("detail") or result.get("reason"),
            }
        except BaseException as exc:  # surfaced in the UI, never swallowed
            # BaseException, not Exception: werkzeug answers a busy
            # port with SystemExit, and a thread that dies without
            # updating this status leaves every later run refused
            # as "already in progress" forever.
            update = {"error": f"{type(exc).__name__}: {exc}"}
        with self._lock:
            self._status.update(update)
            self._status["running"] = False
            self._status["finished_at"] = time.time()
            finished = dict(self._status)
        if self._on_finish is not None:
            try:
                self._on_finish(finished)
            except Exception:
                # Ownership stamping must never wedge the runner.
                pass
