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
from pathlib import Path

from playwright.sync_api import sync_playwright


def browser_bases() -> list[str]:
    """Where Playwright browsers may live: PLAYWRIGHT_BROWSERS_PATH
    first (Playwright itself honours it), then the default cache."""
    bases = []
    env = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env:
        bases.append(env)
    bases.append(os.path.expanduser("~/.cache/ms-playwright"))
    return bases


def find_chromium() -> str | None:
    """Prefer Playwright's expected build; fall back to the newest cached
    Chromium under any known browsers path (VM images often carry a
    nearby revision)."""
    from playwright.sync_api import sync_playwright as _sp
    try:
        with _sp() as p:
            exe = p.chromium.executable_path
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    candidates: list[str] = []
    for base in browser_bases():
        candidates += glob.glob(
            os.path.join(base, "chromium-*/chrome-linux64/chrome"))
    candidates.sort()
    return candidates[-1] if candidates else None


class BrowserSession:
    def __init__(self, *, headless: bool = True, provider: str = "local",
                 trace_dir: Path | None = None, slow_mo_ms: int = 0,
                 record_video_dir: Path | None = None):
        self.headless = headless
        self.provider = provider
        self.trace_dir = trace_dir
        self.slow_mo_ms = slow_mo_ms
        self.record_video_dir = record_video_dir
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
        self.browser = self._pw.chromium.launch(**launch_kwargs)
        context_kwargs: dict = {"viewport": {"width": 1280, "height": 800}}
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
            if self._pw:
                self._pw.stop()
