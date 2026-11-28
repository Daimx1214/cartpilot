"""B12 - Normalisation. Prices arrive as messy page text in mixed
currencies and pack sizes. Everything is converted to USD per single
unit, shipping included, before any comparison happens - comparing a
list price in euros against a landed price in dollars is how agents
buy the wrong thing confidently.

Static documented rates (sandbox): 1 EUR = 1.08 USD, 1 GBP = 1.27 USD.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

RATES_TO_USD = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27}
SYMBOL_TO_CCY = {"$": "USD", "€": "EUR", "£": "GBP"}
_MONEY_RE = re.compile(r"([$€£])\s?(\d{1,3}(?:,\d{3})*(?:\.\d{2})|\d+(?:\.\d{2})?)")
_PACK_RE = re.compile(r"(?:pack of|pack|bundle of|x)\s*(\d+)", re.I)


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
    return Money(amount=float(m.group(2).replace(",", "")),
                 currency=SYMBOL_TO_CCY[m.group(1)])


def pack_size(text: str) -> int:
    m = _PACK_RE.search(text or "")
    return int(m.group(1)) if m else 1


def landed_cost_per_unit(unit_price_usd: float, shipping_usd: float,
                         quantity: int, pack: int = 1) -> float:
    """Total landed cost of the order divided by the number of units."""
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    units = quantity * max(pack, 1)
    return round((unit_price_usd * quantity + shipping_usd) / units, 4)
