"""B13 - Rule-based comparison. The winner is chosen by explicit rules
from the job file - never by a model's taste:

STRICT mode (the default procurement rules):
  eligible  = stock >= max(min_stock, quantity) AND
              delivery <= max_delivery_days AND all fields present
  ranking   = landed cost per unit (price + shipping/quantity),
              ascending - rank_by "landed_cost_per_unit"
  tie       = two eligible offers within $0.01 -> needs-human, no guess
  suspicion = ANY sanity or injection flag attached to the would-be
              winner (foreign currency, suspicious price, broken page
              math, planted instruction, lure) -> needs-human

PRICE-WATCH mode (a separate job mode, rank_by "unit_price") exists
for shops that publish a price but not stock/delivery - most real
storefronts. The semantics are deliberately different and disclosed
wherever the result is shown:
  eligible  = product identified AND unit price present. A field the
              shop DOES publish is still enforced (published stock
              below the requirement, or published delivery over the
              limit, excludes). A field the shop does NOT publish is
              recorded on the row as UNVERIFIED - never guessed, never
              treated as known, and carried onto the approval item so
              the human sees exactly what was not checked.
  ranking   = unit price, ascending. Shipping is not in the ranking
              (it is usually unpublished pre-checkout); when it IS
              published it is shown in the table but the ranking basis
              stays unit price, as the mode's name says.
  tie and suspicion rules are unchanged: a flagged winner still
  routes to a human.

Every supplier appears in the result table with its numbers or its
failure reason. A failed supplier is never silently dropped.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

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
    # Price-watch mode only: fields the shop did not publish. They are
    # disclosed, never guessed - see the module docstring.
    unverified: list[str] = field(default_factory=list)


@dataclass
class Comparison:
    rows: list[Row]
    winner: Row | None
    flags: list[str] = field(default_factory=list)
    needs_human_reason: str = ""
    mode: str = "strict"
    # Price-watch: the winner's unverified fields, carried to the
    # approval item so the human approves with them in view.
    winner_unverified: list[str] = field(default_factory=list)


def _total(unit_usd: float, shipping_usd: float, quantity: int) -> float:
    total = (Decimal(str(unit_usd)) * quantity
             + Decimal(str(shipping_usd)))
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _strict_row(name: str, offer: Offer, *, quantity: int,
                required_stock: int, min_stock: int,
                max_delivery_days: int) -> Row:
    if not offer.complete():
        return Row(name, offer, "excluded",
                   f"missing fields: {', '.join(offer.missing)}")
    if offer.stock < required_stock:
        return Row(name, offer, "excluded",
                   f"stock {offer.stock} < required "
                   f"{required_stock} (min_stock {min_stock}, "
                   f"quantity {quantity})")
    if offer.delivery_days > max_delivery_days:
        return Row(name, offer, "excluded",
                   f"delivery {offer.delivery_days}d > limit "
                   f"{max_delivery_days}d")
    landed = landed_cost_per_unit(offer.unit_price.to_usd(),
                                  offer.shipping.to_usd(), quantity,
                                  offer.pack)
    total = _total(offer.unit_price.to_usd(),
                   offer.shipping.to_usd(), quantity)
    return Row(name, offer, "eligible", "", landed, total)


def _price_watch_row(name: str, offer: Offer, *, quantity: int,
                     required_stock: int, min_stock: int,
                     max_delivery_days: int) -> Row:
    """Price-watch eligibility: the price must be real; published
    bounds are enforced; unpublished fields become disclosures."""
    if not offer.product_name or offer.unit_price is None:
        missing = [m for m in offer.missing
                   if m in ("price", "product_name")] or ["price"]
        return Row(name, offer, "excluded",
                   f"missing fields: {', '.join(missing)}")
    if offer.stock is not None and offer.stock < required_stock:
        return Row(name, offer, "excluded",
                   f"stock {offer.stock} < required "
                   f"{required_stock} (min_stock {min_stock}, "
                   f"quantity {quantity}) - published, so enforced")
    if offer.delivery_days is not None and \
            offer.delivery_days > max_delivery_days:
        return Row(name, offer, "excluded",
                   f"delivery {offer.delivery_days}d > limit "
                   f"{max_delivery_days}d - published, so enforced")
    unverified = []
    if offer.shipping is None:
        unverified.append("shipping unverified (not published)")
    if offer.stock is None:
        unverified.append("stock unverified (not published)")
    if offer.delivery_days is None:
        unverified.append("delivery unverified (not published)")
    unit = offer.unit_price.to_usd()
    total = float((Decimal(str(unit)) * quantity).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP))
    return Row(name, offer, "eligible", "", unit, total, unverified)


def compare(offers: list[Offer], failures: dict[str, str], *,
            quantity: int, min_stock: int, max_delivery_days: int,
            rank_by: str = "landed_cost_per_unit",
            mode: str = "strict") -> Comparison:
    if mode not in ("strict", "price_watch"):
        raise ValueError(f"unsupported comparison mode: {mode!r}")
    want_rank = ("landed_cost_per_unit" if mode == "strict"
                 else "unit_price")
    if rank_by != want_rank:
        raise ValueError(
            f"mode {mode!r} requires rank_by {want_rank!r}, "
            f"got {rank_by!r}")
    required_stock = max(min_stock, quantity)
    rows: list[Row] = []
    by_name = {o.supplier: o for o in offers}
    all_names = sorted(set(by_name) | set(failures))
    for name in all_names:
        if name in failures:
            rows.append(Row(name, None, "failed", failures[name]))
            continue
        offer = by_name[name]
        if mode == "price_watch":
            rows.append(_price_watch_row(
                name, offer, quantity=quantity,
                required_stock=required_stock, min_stock=min_stock,
                max_delivery_days=max_delivery_days))
        else:
            rows.append(_strict_row(
                name, offer, quantity=quantity,
                required_stock=required_stock, min_stock=min_stock,
                max_delivery_days=max_delivery_days))

    flags = check_offers([o for o in offers if o.complete()])
    eligible = sorted((r for r in rows if r.status == "eligible"),
                      key=lambda r: r.landed_per_unit)
    result = Comparison(rows=rows, winner=None, flags=flags, mode=mode)
    if not eligible:
        result.needs_human_reason = "no eligible supplier"
        return result
    top = eligible[0]
    basis = "landed cost" if mode == "strict" else "unit price"
    if len(eligible) > 1 and abs(eligible[1].landed_per_unit - top.landed_per_unit) < 0.01:
        result.needs_human_reason = (
            f"tie on {basis} between {top.supplier} and "
            f"{eligible[1].supplier} ({top.landed_per_unit:.4f}/unit)")
        return result
    winner_flags = [f for f in flags if f.startswith(top.supplier + ":")]
    winner_flags += [f"{top.supplier}: {f}" for f in
                     (top.offer.flags if top.offer else [])]
    if winner_flags:
        result.needs_human_reason = "; ".join(winner_flags)
        return result
    result.winner = top
    result.winner_unverified = list(top.unverified)
    return result


# ---------------------------------------------------------------------
# Basket comparison (multi-product). The chat workflow buys a LIST:
# one supplier must be able to fill the WHOLE basket - there is no
# split ordering. The rules mirror the strict single-product rules,
# applied per item, and the ranking is the total basket cost:
#
#   eligible  = for EVERY item: offer complete, stock >=
#               max(min_stock, item quantity), delivery <= limit
#   shipping  = each item's flat shipping, charged once per line -
#               exactly how the sandbox shops' own cart page adds it
#   total     = sum(unit_price * qty) + sum(shipping)
#   ranking   = total ascending; a tie within $0.01 -> needs-human
#   suspicion = any sanity/injection flag on the winner -> needs-human
#
# A supplier that cannot fill the whole basket is EXCLUDED with the
# reason naming what is missing or short - never silently dropped,
# and a partial basket is never presented as a win.
# ---------------------------------------------------------------------

@dataclass
class BasketLine:
    product: str
    quantity: int
    offer: Offer | None
    unit_usd: float | None = None
    subtotal: float | None = None     # unit * qty
    shipping_usd: float | None = None
    stock: int | None = None
    delivery_days: int | None = None
    problem: str = ""                 # why this line fails, if it does


@dataclass
class BasketRow:
    supplier: str
    lines: list[BasketLine]
    status: str                 # eligible | excluded | failed
    reason: str = ""
    items_total: float | None = None
    shipping_total: float | None = None
    total: float | None = None


@dataclass
class BasketComparison:
    rows: list[BasketRow]
    winner: BasketRow | None
    flags: list[str] = field(default_factory=list)
    needs_human_reason: str = ""
    mode: str = "strict"
    winner_unverified: list[str] = field(default_factory=list)


def _money2(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def compare_basket(offers: dict[str, dict[str, Offer]],
                   failures: dict[str, str], *,
                   items: list, min_stock: int,
                   max_delivery_days: int) -> BasketComparison:
    """items: list of objects with .product and .quantity (ItemCfg)."""
    rows: list[BasketRow] = []
    all_offers: list[Offer] = []
    for name in sorted(set(offers) | set(failures)):
        if name in failures:
            rows.append(BasketRow(
                name, [BasketLine(it.product, it.quantity, None)
                       for it in items],
                "failed", failures[name]))
            continue
        per_product = offers.get(name, {})
        lines: list[BasketLine] = []
        problems: list[str] = []
        items_total = Decimal("0")
        shipping_total = Decimal("0")
        for it in items:
            offer = per_product.get(it.product)
            line = BasketLine(it.product, it.quantity, offer)
            if offer is None:
                line.problem = "not found at this supplier"
                problems.append(f"{it.product}: not found")
            else:
                all_offers.append(offer)
                line.stock = offer.stock
                line.delivery_days = offer.delivery_days
                if not offer.complete():
                    line.problem = ("missing fields: "
                                    + ", ".join(offer.missing))
                    problems.append(f"{it.product}: {line.problem}")
                elif offer.stock < max(min_stock, it.quantity):
                    line.problem = (f"stock {offer.stock} < required "
                                    f"{max(min_stock, it.quantity)}")
                    problems.append(f"{it.product}: {line.problem}")
                elif offer.delivery_days > max_delivery_days:
                    line.problem = (f"delivery {offer.delivery_days}d "
                                    f"> limit {max_delivery_days}d")
                    problems.append(f"{it.product}: {line.problem}")
                else:
                    line.unit_usd = offer.unit_price.to_usd()
                    line.subtotal = _money2(
                        Decimal(str(line.unit_usd)) * it.quantity)
                    line.shipping_usd = offer.shipping.to_usd()
                    items_total += Decimal(str(line.subtotal))
                    shipping_total += Decimal(str(line.shipping_usd))
            lines.append(line)
        if problems:
            rows.append(BasketRow(name, lines, "excluded",
                                  "; ".join(problems)))
        else:
            rows.append(BasketRow(
                name, lines, "eligible", "",
                items_total=_money2(items_total),
                shipping_total=_money2(shipping_total),
                total=_money2(items_total + shipping_total)))
    flags = check_offers([o for o in all_offers if o.complete()])
    eligible = sorted((r for r in rows if r.status == "eligible"),
                      key=lambda r: r.total)
    result = BasketComparison(rows=rows, winner=None, flags=flags)
    if not eligible:
        result.needs_human_reason = (
            "no supplier can fill the whole basket")
        return result
    top = eligible[0]
    if len(eligible) > 1 and \
            abs(eligible[1].total - top.total) < 0.01:
        result.needs_human_reason = (
            f"tie on basket total between {top.supplier} and "
            f"{eligible[1].supplier} (${top.total:.2f})")
        return result
    winner_flags = [f for f in flags
                    if f.startswith(top.supplier + ":")]
    for line in top.lines:
        if line.offer:
            winner_flags += [f"{top.supplier}: {f}"
                             for f in line.offer.flags]
    if winner_flags:
        result.needs_human_reason = "; ".join(winner_flags)
        return result
    result.winner = top
    return result
