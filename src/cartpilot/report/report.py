"""B18 + B28 - The approval gate and the human report.

When the agent reaches the checkout line it writes an approval item:
a JSON record plus a Markdown summary with the comparison table and the
evidence screenshots. A human approves or rejects it in the dashboard or
by CLI. Approval RECORDS a decision - it never performs a payment,
because no payment action exists anywhere in this system.

Every decision is also written to the hash-chained audit log (the
caller passes its AuditLog), and a decision is TERMINAL: once an item
is approved or rejected, a second decision is refused.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ..extract.normalise import fmt_money
from .trace import comparison_table


def write_approval(approvals_dir: Path, *, run_id: str, job_name: str,
                   product: str, quantity: int, comparison,
                   cart_lines: list[dict], winner_shot: str,
                   note: str | None = None) -> Path:
    approvals_dir = Path(approvals_dir)
    approvals_dir.mkdir(parents=True, exist_ok=True)
    winner = comparison.winner
    price_watch = getattr(comparison, "mode", "strict") == "price_watch"
    unverified = list(getattr(comparison, "winner_unverified", []) or [])
    record = {
        "run": run_id, "job": job_name, "status": "pending",
        "product": product, "quantity": quantity,
        "mode": getattr(comparison, "mode", "strict"),
        "winner": winner.supplier if winner else None,
        "landed_per_unit": winner.landed_per_unit if winner else None,
        "total": winner.total if winner else None,
        "cart_verified": bool(cart_lines),
        "unverified": unverified,
        "note": note or ("Stopped at checkout. NOT PAID. Approval "
                         "records a decision only."),
    }
    (approvals_dir / f"{run_id}.json").write_text(json.dumps(record, indent=2))
    cart_text = (
        f"Cart on {winner.supplier} verified by re-reading the cart page: "
        + "; ".join(f"{l['name']} x{l['qty']}" for l in cart_lines)
        if cart_lines else
        f"Cart on {winner.supplier} could not be verified.")
    if price_watch:
        winner_line = (
            f"Winner: **{winner.supplier}** - {quantity} x {product} - "
            f"unit price {fmt_money(winner.landed_per_unit)} / unit "
            f"(PRICE-WATCH ranking: unit price only, shipping not "
            f"included), items total {fmt_money(winner.total)}")
    else:
        winner_line = (
            f"Winner: **{winner.supplier}** - {quantity} x {product} - "
            f"landed cost {fmt_money(winner.landed_per_unit)} / unit "
            f"(incl. shipping), total {fmt_money(winner.total)}")
    lines = [
        f"## CartPilot run {run_id} - AWAITING APPROVAL (stopped at checkout)",
        "",
        winner_line,
        "",
        comparison_table(comparison.rows),
        "",
        cart_text,
        f"Evidence: {winner_shot}",
        "",
        f"**{record['note']}**",
        "",
        "Approve or reject in the dashboard "
        "(`cartpilot serve`) or with `cartpilot approve`.",
    ]
    md_path = approvals_dir / f"{run_id}.md"
    md_path.write_text("\n".join(lines) + "\n")
    return md_path


def decide_approval(approvals_dir: Path, run_id: str, decision: str,
                    audit=None) -> dict:
    """Record a human decision. Terminal: a decided item refuses any
    further decision. When an AuditLog is passed, the decision is
    written into the hash-chained audit trail."""
    if decision not in ("approved", "rejected"):
        raise ValueError(f"decision must be approved|rejected, got {decision!r}")
    path = Path(approvals_dir) / f"{run_id}.json"
    record = json.loads(path.read_text())
    if record.get("status") in ("approved", "rejected"):
        raise ValueError(
            f"{run_id} is already decided ({record['status']}); "
            "decisions are terminal")
    record["status"] = decision
    record["decided_at"] = datetime.now(timezone.utc).isoformat()
    path.write_text(json.dumps(record, indent=2))
    if audit is not None:
        audit.write(run=run_id, state="AWAIT_APPROVAL", site="",
                    url="", action="approval",
                    target=f"approval decision for {run_id}",
                    verdict="allowed",
                    result=f"human decision recorded: {decision} "
                           "(decision only - no payment action exists)")
        # The decision extends the chain outside any run; summarise
        # it too, so the new tail is covered exactly like a run end.
        try:
            from ..safety.audit import write_run_summary
            write_run_summary(audit.path, run_id)
        except Exception as exc:  # the decision itself already stands
            record["summary_error"] = str(exc)
    return record
