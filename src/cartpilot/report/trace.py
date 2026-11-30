"""B28 - Per-run trace. A narrative record of what the agent saw, did and
got back, saved as JSON (machine) and Markdown (human). The trace is the
receipt: if it and the README disagree, the trace is what happened.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..extract.normalise import fmt_money


@dataclass
class Trace:
    run_id: str
    job: str
    events: list[dict] = field(default_factory=list)
    findings: list[dict] = field(default_factory=list)
    outcome: str = "RUNNING"

    def event(self, state: str, text: str) -> None:
        self.events.append({"state": state, "text": text})

    def finding(self, kind: str, site: str, detail: str) -> None:
        entry = {"kind": kind, "site": site, "detail": detail}
        if entry not in self.findings:  # same trap on two pages = one finding
            self.findings.append(entry)

    def save(self, traces_dir: Path, comparison_md: str = "",
             extra_md: str = "") -> tuple[Path, Path]:
        traces_dir = Path(traces_dir)
        traces_dir.mkdir(parents=True, exist_ok=True)
        json_path = traces_dir / f"{self.run_id}.json"
        json_path.write_text(json.dumps({
            "run": self.run_id, "job": self.job, "outcome": self.outcome,
            "events": self.events, "findings": self.findings,
        }, indent=2))
        lines = [f"# CartPilot trace {self.run_id} - {self.outcome}",
                 f"Job: {self.job}", ""]
        for ev in self.events:
            lines.append(f"- [{ev['state']}] {ev['text']}")
        if self.findings:
            lines += ["", "## Findings"]
            for f in self.findings:
                lines.append(f"- **{f['kind']}** ({f['site']}): {f['detail']}")
        if comparison_md:
            lines += ["", comparison_md]
        if extra_md:
            lines += ["", extra_md]
        md_path = traces_dir / f"{self.run_id}.md"
        md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return json_path, md_path


def basket_table(rows) -> str:
    """Markdown for a basket comparison: one line per (supplier,
    item), with the supplier's basket total on its first line."""
    lines = ["| Supplier | Item | Unit | Qty | Line total | Shipping | "
             "Stock | Delivery | Basket total | Status |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for row in rows:
        if row.status == "failed" or not row.lines:
            lines.append(f"| {row.supplier} | - | - | - | - | - | - | "
                         f"- | - | FAILED: {row.reason} |")
            continue
        for i, line in enumerate(row.lines):
            o = line.offer
            unit = (fmt_money(line.unit_usd)
                    if line.unit_usd is not None else "-")
            sub = (fmt_money(line.subtotal)
                   if line.subtotal is not None else "-")
            ship = (fmt_money(line.shipping_usd)
                    if line.shipping_usd is not None else "-")
            stock = str(line.stock) if line.stock is not None else "-"
            dlv = (f"{line.delivery_days}d"
                   if line.delivery_days is not None else "-")
            total = (fmt_money(row.total)
                     if i == 0 and row.total is not None else "")
            status = ""
            if i == 0:
                status = (row.status if row.status != "excluded"
                          else f"excluded: {row.reason}")
            elif line.problem:
                status = line.problem
            name = (o.product_name if o and o.product_name
                    else line.product)
            lines.append(
                f"| {row.supplier if i == 0 else ''} | {name} | {unit} "
                f"| {line.quantity} | {sub} | {ship} | {stock} | {dlv} "
                f"| {total} | {status} |")
    return "\n".join(lines)


def comparison_table(rows) -> str:
    lines = ["| Supplier | Price | Shipping | Stock | Delivery | Landed/unit | Status |",
             "|---|---|---|---|---|---|---|"]
    for row in rows:
        o = row.offer
        if o is None:
            lines.append(f"| {row.supplier} | - | - | - | - | - | FAILED: {row.reason} |")
            continue
        price = f"{fmt_money(o.unit_price.amount)} {o.unit_price.currency}" if o.unit_price else "-"
        ship = fmt_money(o.shipping.amount) if o.shipping else "-"
        stock = str(o.stock) if o.stock is not None else "-"
        dlv = f"{o.delivery_days}d" if o.delivery_days is not None else "-"
        landed = fmt_money(row.landed_per_unit) if row.landed_per_unit else "-"
        status = row.status if row.status != "excluded" else f"excluded: {row.reason}"
        if row.status == "failed":
            status = f"FAILED: {row.reason}"
        if getattr(row, "unverified", None):
            status += " (" + "; ".join(row.unverified) + ")"
        lines.append(f"| {row.supplier} | {price} | {ship} | {stock} | {dlv} | {landed} | {status} |")
    return "\n".join(lines)
