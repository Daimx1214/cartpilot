"""The safety gate. EVERY browser action passes through here first:

  1. kill switch   - if engaged, nothing runs (B21)
  2. action list   - the action must be on the allowlist (B20)
  3. domain list   - the target URL's host must be allowlisted (B19)
  4. budget        - step/page budgets per supplier (B25)

Usage: `pending = gate.begin(action, url, target, rung)` raises on denial
(and audits the denial); after the action runs, `pending.finish(result,
screenshot)` writes the allowed line with its evidence. Findings and
network blocks are written with `gate.note(...)`.
"""
from __future__ import annotations

from ..errors import GateDenied, KillSwitchError
from .allowlist import ALLOWED_ACTIONS, domain_allowed
from .audit import AuditLog
from .budget import Budget
from .killswitch import KillSwitch


class PendingAction:
    def __init__(self, gate: "Gate", action: str, url: str, target: str,
                 rung: int | None):
        self._gate = gate
        self.action, self.url, self.target, self.rung = action, url, target, rung

    def finish(self, result: str = "ok", screenshot: str = "") -> dict:
        g = self._gate
        return g.audit.write(
            run=g.run_id, state=g.state, site=g.site, url=self.url,
            action=self.action, target=self.target, rung=self.rung,
            verdict="allowed", result=result, screenshot=screenshot)


class Gate:
    def __init__(self, *, audit: AuditLog, kill: KillSwitch, budget: Budget,
                 allow_domains: list[str], allow_actions: list[str],
                 run_id: str):
        self.audit = audit
        self.kill = kill
        self.budget = budget
        self.allow_domains = allow_domains
        self.allow_actions = frozenset(allow_actions) & ALLOWED_ACTIONS
        self.run_id = run_id
        self.state = "INIT"
        self.site = ""

    def begin(self, action: str, url: str, target: str = "",
              rung: int | None = None, count_step: bool = True) -> PendingAction:
        if self.kill.engaged():
            self.note(action, url, target, result="kill switch engaged",
                      verdict="killed", rung=rung)
            raise KillSwitchError("kill switch engaged")
        if action not in self.allow_actions:
            self.note(action, url, target, result="action not allowlisted",
                      verdict="denied", rung=rung)
            raise GateDenied(f"action not allowlisted: {action}")
        if url and not domain_allowed(url, self.allow_domains):
            self.note(action, url, target, result="domain not allowlisted",
                      verdict="denied", rung=rung)
            raise GateDenied(f"domain not allowlisted: {url}")
        if count_step:
            try:
                self.budget.check_step(self.site or "global")
            except Exception as exc:
                self.note(action, url, target, result=str(exc),
                          verdict="denied", rung=rung)
                raise
        return PendingAction(self, action, url, target, rung)

    def note(self, action: str, url: str, target: str = "", result: str = "ok",
             verdict: str = "allowed", rung: int | None = None,
             screenshot: str = "") -> dict:
        return self.audit.write(
            run=self.run_id, state=self.state, site=self.site, url=url,
            action=action, target=target, rung=rung, verdict=verdict,
            result=result, screenshot=screenshot)
