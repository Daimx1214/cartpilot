"""B12 - Normalisation. Prices arrive as messy page text in mixed
currencies and pack sizes. Everything is converted to USD per single
unit, shipping included, before any comparison happens - comparing a
list price in euros against a landed price in dollars is how agents
buy the wrong thing confidently.

Documented static rates - the ONE definition, used by the agent for
conversion AND by the sandbox shops for display (they divide by the
same rate, so a EUR display price converts back to the same USD
amount, within a cent of rounding):
  1 EUR = 1.08 USD, 1 GBP = 1.27 USD.

Money display uses Decimal ROUND_HALF_UP everywhere (trace, report,
approval, dashboard), so $4.125/unit reads as 4.13 in every artefact -
never 4.12 in one file and 4.13 in another.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

EUR_TO_USD = 1.08
GBP_TO_USD = 1.27
RATES_TO_USD = {"USD": 1.0, "EUR": EUR_TO_USD, "GBP": GBP_TO_USD}
SYMBOL_TO_CCY = {"$": "USD", "€": "EUR", "£": "GBP"}
_MONEY_RE = re.compile(r"([$€£])\s?(\d[\d.,]*)")
_PACK_RE = re.compile(r"(?:pack of|pack|bundle of|x)\s*(\d+)", re.I)


def fmt_money(value) -> str:
    """Format a money amount to 2dp, ROUND_HALF_UP, as a string."""
    cents = Decimal(str(value)).quantize(Decimal("0.01"),
                                          rounding=ROUND_HALF_UP)
    return f"{cents:.2f}"


def _parse_amount(token: str) -> float:
    """Parse a number token that may use '.' or ',' as its decimal
    separator, with the other (or repeated commas) as thousands
    grouping: '3.40', '3,40', '1,234.56', '1.234,56', '1,234'."""
    token = token.rstrip(".,")
    if "." in token and "," in token:
        # The last separator is the decimal one.
        if token.rfind(",") > token.rfind("."):
            return float(token.replace(".", "").replace(",", "."))
        return float(token.replace(",", ""))
    if "," in token:
        parts = token.split(",")
        if len(parts) == 2 and len(parts[1]) != 3:
            return float(token.replace(",", "."))  # decimal comma: 3,40
        return float(token.replace(",", ""))       # thousands: 1,234
    return float(token)


@dataclass
class Money:
    amount: float
    currency: str

    def to_usd(self) -> float:
        return round(self.amount * RATES_TO_USD.get(self.currency, 1.0), 4)


def parse_money(text: str) -> Money | None:
    if not text:
        return None
    m = _MONEY_RE.search(text.replace(" ", " "))
    if not m:
        return None
    try:
        amount = _parse_amount(m.group(2))
    except ValueError:
        return None
    return Money(amount=amount, currency=SYMBOL_TO_CCY[m.group(1)])


def pack_size(text: str) -> int:
    m = _PACK_RE.search(text or "")
    return int(m.group(1)) if m else 1


def landed_cost_per_unit(unit_price_usd: float, shipping_usd: float,
                         quantity: int, pack: int = 1) -> float:
    """Total landed cost of the order divided by the number of units."""
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    units = quantity * max(pack, 1)
    total = (Decimal(str(unit_price_usd)) * quantity
             + Decimal(str(shipping_usd)))
    per_unit = (total / units).quantize(Decimal("0.0001"),
                                         rounding=ROUND_HALF_UP)
    return float(per_unit)
