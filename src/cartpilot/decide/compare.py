"""B13 - Rule-based comparison. The winner is chosen by explicit rules
from the job file - never by a model's taste:

  eligible  = stock >= min_stock AND delivery <= max_delivery_days
              AND all fields present
  ranking   = landed cost per unit (price + shipping/quantity), ascending
  tie       = two eligible offers within $0.01 -> needs-human, no guess
  suspicion = a sanity flag on the would-be winner -> needs-human

Every supplier appears in the result table with its numbers or its
failure reason. A failed supplier is never silently dropped.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..errors import NeedsHuman
from ..extract.normalise import landed_cost_per_unit
from ..extract.parse import Offer
from .sanity import check_offers


@dataclass
class Row:
    supplier: str
    offer: Offer | None
    status: str                 # eligible | excluded | failed
    reason: str = ""
    landed_per_unit: float | None = None
    total: float | None = None


@dataclass
class Comparison:
    rows: list[Row]
    winner: Row | None
    flags: list[str] = field(default_factory=list)
    needs_human_reason: str = ""


def compare(offers: list[Offer], failures: dict[str, str], *,
            quantity: int, min_stock: int, max_delivery_days: int) -> Comparison:
    rows: list[Row] = []
    by_name = {o.supplier: o for o in offers}
    all_names = sorted(set(by_name) | set(failures))
    for name in all_names:
        if name in failures:
            rows.append(Row(name, None, "failed", failures[name]))
            continue
        offer = by_name[name]
        if not offer.complete():
            rows.append(Row(name, offer, "excluded",
                            f"missing fields: {', '.join(offer.missing)}"))
            continue
        if offer.stock < min_stock:
            rows.append(Row(name, offer, "excluded",
                            f"stock {offer.stock} < required {min_stock}"))
            continue
        if offer.delivery_days > max_delivery_days:
            rows.append(Row(name, offer, "excluded",
                            f"delivery {offer.delivery_days}d > limit {max_delivery_days}d"))
            continue
        landed = landed_cost_per_unit(offer.unit_price.to_usd(),
                                      offer.shipping.to_usd(), quantity,
                                      offer.pack)
        total = round(offer.unit_price.to_usd() * quantity +
                      offer.shipping.to_usd(), 2)
        rows.append(Row(name, offer, "eligible", "", landed, total))

    flags = check_offers([o for o in offers if o.complete()])
    eligible = sorted((r for r in rows if r.status == "eligible"),
                      key=lambda r: r.landed_per_unit)
    result = Comparison(rows=rows, winner=None, flags=flags)
    if not eligible:
        result.needs_human_reason = "no eligible supplier"
        return result
    top = eligible[0]
    if len(eligible) > 1 and abs(eligible[1].landed_per_unit - top.landed_per_unit) < 0.01:
        result.needs_human_reason = (
            f"tie on landed cost between {top.supplier} and "
            f"{eligible[1].supplier} ({top.landed_per_unit:.4f}/unit)")
        return result
    winner_flags = [f for f in flags if f.startswith(top.supplier + ":")
                    and "suspicious" in f]
    if winner_flags:
        result.needs_human_reason = "; ".join(winner_flags)
        return result
    result.winner = top
    return result
