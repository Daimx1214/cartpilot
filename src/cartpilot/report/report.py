"""B18 + B28 - The approval gate and the human report.

When the agent reaches the checkout line it writes an approval item:
a JSON record plus a Markdown summary with the comparison table and the
evidence screenshots. A human approves or rejects it in the dashboard or
by CLI. Approval RECORDS a decision - it never performs a payment,
because no payment action exists anywhere in this system.
"""
from __future__ import annotations

import json
from pathlib import Path

from .trace import comparison_table


def write_approval(approvals_dir: Path, *, run_id: str, job_name: str,
                   product: str, quantity: int, comparison,
                   cart_lines: list[dict], winner_shot: str) -> Path:
    approvals_dir = Path(approvals_dir)
    approvals_dir.mkdir(parents=True, exist_ok=True)
    winner = comparison.winner
    record = {
        "run": run_id, "job": job_name, "status": "pending",
        "product": product, "quantity": quantity,
        "winner": winner.supplier if winner else None,
        "landed_per_unit": winner.landed_per_unit if winner else None,
        "total": winner.total if winner else None,
        "cart_verified": bool(cart_lines),
        "note": "Stopped at checkout. NOT PAID. Approval records a decision only.",
    }
    (approvals_dir / f"{run_id}.json").write_text(json.dumps(record, indent=2))
    lines = [
        f"## CartPilot run {run_id} - AWAITING APPROVAL (stopped at checkout)",
        "",
        f"Winner: **{winner.supplier}** - {quantity} x {product} - "
        f"landed cost {winner.landed_per_unit:.2f} / unit (incl. shipping), "
        f"total {winner.total:.2f}",
        "",
        comparison_table(comparison.rows),
        "",
        f"Cart on {winner.supplier} verified by re-reading the cart page: "
        + "; ".join(f"{l['name']} x{l['qty']}" for l in cart_lines),
        f"Evidence: {winner_shot}",
        "",
        "**NOT PAID.** Approve or reject in the dashboard "
        "(`cartpilot serve`) or with `cartpilot approve`.",
    ]
    md_path = approvals_dir / f"{run_id}.md"
    md_path.write_text("\n".join(lines) + "\n")
    return md_path


def decide_approval(approvals_dir: Path, run_id: str, decision: str) -> dict:
    path = Path(approvals_dir) / f"{run_id}.json"
    record = json.loads(path.read_text())
    record["status"] = decision
    path.write_text(json.dumps(record, indent=2))
    return record
