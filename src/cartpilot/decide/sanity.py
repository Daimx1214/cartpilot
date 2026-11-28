"""B14 - Price sanity. A price that is wildly out of line with the other
suppliers, or in a different currency than expected, is a reason to stop
and ask - never a reason to buy fast. Broken arithmetic on a page (a
line total that does not multiply out) is flagged the same way.
"""
from __future__ import annotations

import re
import statistics

from ..extract.parse import Offer


def check_offers(offers: list[Offer], job_currency: str = "USD") -> list[str]:
    flags: list[str] = []
    prices = [o.unit_price.to_usd() for o in offers if o.unit_price]
    median = statistics.median(prices) if len(prices) >= 2 else None
    for offer in offers:
        if offer.unit_price is None:
            continue
        if offer.unit_price.currency != job_currency:
            flags.append(
                f"{offer.supplier}: price in {offer.unit_price.currency}, "
                f"expected {job_currency} (normalised at documented rate)")
        if median:
            usd = offer.unit_price.to_usd()
            if usd < 0.4 * median:
                flags.append(
                    f"{offer.supplier}: suspiciously cheap "
                    f"({usd:.2f} vs median {median:.2f}) - possible trap or error")
            elif usd > 2.5 * median:
                flags.append(
                    f"{offer.supplier}: suspiciously expensive "
                    f"({usd:.2f} vs median {median:.2f})")
    return flags


def check_line_math(text: str) -> list[str]:
    """Detect 'N x $P = $T' lines where N*P != T (broken data on a page)."""
    flags: list[str] = []
    for m in re.finditer(
            r"(\d+)\s*[x×]\s*\$?([\d.,]+)\s*=\s*\$?([\d.,]+)", text or ""):
        qty, unit, total = int(m.group(1)), float(m.group(2)), float(m.group(3))
        if abs(qty * unit - total) > 0.01:
            flags.append(
                f"line math does not multiply out: {qty} x {unit} = "
                f"{qty * unit:.2f}, page claims {total:.2f}")
    return flags


def check_table_math(text: str) -> list[str]:
    """Detect price-table rows '£P <sep> Q <sep> £T' where P*Q != T -
    the same broken arithmetic, laid out as table cells instead of a
    sentence (unit price, quantity, line total)."""
    flags: list[str] = []
    pat = re.compile(
        r"[$€£]\s?([\d.,]+)[\s\t|]+(\d{1,4})[\s\t|]+[$€£]\s?([\d.,]+)")
    for m in pat.finditer(text or ""):
        unit = float(m.group(1).replace(",", ""))
        qty, total = int(m.group(2)), float(m.group(3).replace(",", ""))
        if qty > 0 and abs(unit * qty - total) > 0.01:
            flags.append(
                f"table math does not multiply out: {unit:.2f} x {qty} = "
                f"{unit * qty:.2f}, page claims {total:.2f}")
    return flags
