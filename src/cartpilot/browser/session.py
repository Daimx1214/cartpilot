"""B4 - Playwright session manager. One isolated browser context per run,
hard timeouts, Playwright tracing on, optional video. Headed mode exists
for the demo; headless is the default so judges need nothing.

B33 note: the browser provider is a config flag (`browser.provider`).
`local` (this manager) is the default and the only fully supported path;
`solari` is a documented option that currently falls back to local with a
clear warning - the project never depends on a paid cloud browser.
"""
from __future__ import annotations

import glob
import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

SYSTEM_BROWSER_NAMES = ("google-chrome", "google-chrome-stable",
                        "chromium", "chromium-browser")


def browser_bases() -> list[str]:
    """Where Playwright browsers may live: PLAYWRIGHT_BROWSERS_PATH
    first (Playwright itself honours it), then the default cache."""
    bases = []
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env:
        bases.append(env)
    bases.append(os.path.expanduser("~/.cache/ms-playwright"))
    return bases


def expected_chromium() -> str | None:
    """The exact Chromium build the installed Playwright expects."""
    try:
        with sync_playwright() as p:
            return p.chromium.executable_path
    except Exception:
        return None


def cached_chromiums() -> list[str]:
    """Every cached Chromium binary under any known browsers path."""
    candidates: list[str] = []
    for base in browser_bases():
        candidates += glob.glob(
            os.path.join(base, "chromium-*/chrome-linux64/chrome"))
    return sorted(candidates)


def system_chromiums() -> list[str]:
    """Tier 3: a system Chrome/Chromium installed on PATH (distro
    package, snap wrapper resolved by which(), etc.). Playwright can
    drive a system build through the same executable_path mechanism;
    a version mismatch with the pinned Playwright is possible, which
    is why this tier ranks below the Playwright-managed cache and is
    always logged when used."""
    found: list[str] = []
    for name in SYSTEM_BROWSER_NAMES:
        path = shutil.which(name)
        if path and os.access(path, os.X_OK) and path not in found:
            found.append(path)
    return found


def _resolve_chromium() -> tuple[str | None, str | None]:
    """(chosen, expected): the expected build if installed, else the
    newest cached Chromium, else a system browser from PATH, else
    (None, expected)."""
    exe = expected_chromium()
    if exe and Path(exe).exists():
        return exe, exe
    candidates = cached_chromiums()
    if candidates:
        return candidates[-1], exe
    system = system_chromiums()
    return (system[0] if system else None), exe


def _is_system_path(path: str) -> bool:
    return any(Path(path) == Path(p) for p in system_chromiums())


def find_chromium() -> str | None:
    """Browser resolution tiers, in order: (1) Playwright's expected
    build, (2) the newest cached Chromium under a browsers path (VM
    images often carry a nearby revision), (3) a system Chrome /
    Chromium found on PATH. Every fallback is EXPLICIT: when the
    binary used is not the build Playwright expects, the choice and
    the reason are printed to stderr - nobody should have to guess
    that it happened."""
    chosen, exe = _resolve_chromium()
    if chosen is not None and exe and Path(chosen) != Path(exe):
        tier = ("system browser" if _is_system_path(chosen)
                else "cached")
        print(f"cartpilot: note: Playwright expects Chromium at {exe}, "
              f"which is not installed; using {tier} {chosen} instead. "
              "Run `playwright install chromium` on a working network "
              "for an exact match.", file=sys.stderr)
    return chosen


def chromium_status() -> dict:
    """Which Chromium will be used, and whether it is the expected one.
    Returns {path, expected, is_expected, note}."""
    chosen, expected = _resolve_chromium()
    if chosen is None:
        return {"path": None, "expected": expected, "is_expected": False,
                "note": "no Chromium binary found: not the expected "
                        "build, no cached build, no system browser on "
                        "PATH"}
    is_expected = bool(expected) and Path(chosen) == Path(expected)
    if is_expected:
        note = "Playwright's expected build"
    elif _is_system_path(chosen):
        note = (f"system browser on PATH (Playwright expects "
                f"{expected}) - PATH fallback tier in use")
    else:
        note = (f"cached build (Playwright expects {expected}) - "
                "cross-version fallback in use")
    return {"path": chosen, "expected": expected,
            "is_expected": is_expected, "note": note}


def require_usable_browser() -> str:
    """Setup gate: succeed if ANY usable Chromium exists (the expected
    build, a cached fallback, or a system browser on PATH); fail
    loudly only when there is no browser at all. Returns the chosen
    binary path."""
    status = chromium_status()
    if status["path"] is None:
        raise SystemExit(
            "setup FAILED: no usable Chromium found. `playwright "
            "install chromium` did not deliver a browser, no cached "
            "Chromium exists in any browsers path, and no system "
            "Chrome/Chromium is on PATH. Fix the network / proxy so "
            "the download can complete, then re-run `make setup`.")
    if not status["is_expected"]:
        print(f"setup: usable Chromium found via fallback: "
              f"{status['path']} ({status['note']})")
    else:
        print(f"setup: Chromium OK: {status['path']}")
    return status["path"]


class BrowserSession:
    def __init__(self, *, headless: bool = True, provider: str = "local",
                 trace_dir: Path | None = None, slow_mo_ms: int = 0,
                 record_video_dir: Path | None = None,
                 proxy: dict | None = None,
                 ignore_https_errors: bool = False, proxy_relay=None):
        self.headless = headless
        self.provider = provider
        self.trace_dir = trace_dir
        self.slow_mo_ms = slow_mo_ms
        self.record_video_dir = record_video_dir
        # External-network support (real-world runs): a Playwright
        # proxy dict, usually pointing at the local relay from
        # browser/proxyrelay.py, plus the TLS trade-off that relay
        # requires behind an intercepting egress proxy. Both default
        # off; sandbox sessions never set them.
        self.proxy = proxy
        self.ignore_https_errors = ignore_https_errors
        self._proxy_relay = proxy_relay
        self._pw = None
        self.browser = None
        self.context = None
        self.page = None
        self.provider_note = ""

    def __enter__(self) -> "BrowserSession":
        if self.provider == "solari":
            self.provider_note = ("browser.provider=solari requested; Solari cloud "
                                  "browsers are an optional documented path - "
                                  "falling back to local Playwright (default).")
        exe = find_chromium()
        self._pw = sync_playwright().start()
        launch_kwargs = {"headless": self.headless,
                         "args": ["--no-sandbox"],
                         "slow_mo": self.slow_mo_ms}
        if exe:
            launch_kwargs["executable_path"] = exe
        if self.proxy:
            launch_kwargs["proxy"] = self.proxy
        self.browser = self._pw.chromium.launch(**launch_kwargs)
        context_kwargs: dict = {"viewport": {"width": 1280, "height": 800}}
        if self.ignore_https_errors:
            context_kwargs["ignore_https_errors"] = True
        if self.record_video_dir:
            # Optional run video (config flag browser.record_video,
            # default off): Playwright writes .webm files here.
            self.record_video_dir.mkdir(parents=True, exist_ok=True)
            context_kwargs["record_video_dir"] = str(self.record_video_dir)
            context_kwargs["record_video_size"] = {"width": 1280,
                                                   "height": 800}
        self.context = self.browser.new_context(**context_kwargs)
        self.context.set_default_timeout(8000)
        self.context.set_default_navigation_timeout(15000)
        if self.trace_dir:
            self.trace_dir.mkdir(parents=True, exist_ok=True)
            self.context.tracing.start(screenshots=True, snapshots=True)
        self.page = self.context.new_page()
        return self

    def stop_tracing(self, path: Path) -> None:
        if self.trace_dir and self.context:
            try:
                self.context.tracing.stop(path=str(path))
            except Exception:
                pass

    def __exit__(self, *exc) -> None:
        try:
            if self.context:
                self.context.close()
            if self.browser:
                self.browser.close()
        finally:
            try:
                if self._pw:
                    self._pw.stop()
            finally:
                if self._proxy_relay is not None:
                    self._proxy_relay.stop()
                    self._proxy_relay = None
