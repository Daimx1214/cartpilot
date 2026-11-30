"""B25 - Budget limits. Steps, pages, run minutes and LLM tokens are all
capped by the job file. The real-money budget is exactly zero, by
construction: the only payment-shaped path in the system is the
sandbox completer spending a test store's fake money (complete.py),
which no budget here governs and no run can reach.
"""
from __future__ import annotations

import time

from ..errors import BudgetExceeded


class Budget:
    def __init__(self, limits: dict):
        self.max_steps_per_site = int(limits.get("max_steps_per_site", 40))
        self.max_pages_per_site = int(limits.get("max_pages_per_site", 12))
        self.max_run_minutes = float(limits.get("max_run_minutes", 15))
        self.max_tokens = int(limits.get("max_tokens", 10000))
        self._started = time.monotonic()
        self._steps: dict[str, int] = {}
        self._pages: dict[str, int] = {}
        self.tokens_used = 0

    def check_step(self, site: str) -> None:
        self._steps[site] = self._steps.get(site, 0) + 1
        if self._steps[site] > self.max_steps_per_site:
            raise BudgetExceeded(
                f"step budget exhausted on {site} ({self.max_steps_per_site})")
        if time.monotonic() - self._started > self.max_run_minutes * 60:
            raise BudgetExceeded("run time budget exhausted")

    def check_page(self, site: str) -> None:
        self._pages[site] = self._pages.get(site, 0) + 1
        if self._pages[site] > self.max_pages_per_site:
            raise BudgetExceeded(
                f"page budget exhausted on {site} ({self.max_pages_per_site})")

    def add_tokens(self, n: int) -> None:
        self.tokens_used += n
        if self.tokens_used > self.max_tokens:
            raise BudgetExceeded("LLM token budget exhausted")

    def snapshot(self) -> dict:
        return {
            "steps": dict(self._steps), "pages": dict(self._pages),
            "tokens_used": self.tokens_used,
            "elapsed_s": round(time.monotonic() - self._started, 1),
        }
