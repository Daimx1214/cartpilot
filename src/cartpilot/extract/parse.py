"""B11 - Structured extraction. Deterministic first: the parser reads
labelled fields and data-testid hooks from the product page. The LLM is
only a schema-validated fallback for layouts the parser cannot read, and
a field the parser cannot find is recorded as missing - never guessed.

An Offer is the unit of comparison: one supplier's price, shipping,
stock and delivery for the target product, each with evidence.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .normalise import Money, pack_size, parse_money


@dataclass
class Offer:
    supplier: str
    product_name: str = ""
    unit_price: Money | None = None
    shipping: Money | None = None
    stock: int | None = None
    delivery_days: int | None = None
    pack: int = 1
    product_url: str = ""
    evidence_screenshot: str = ""
    missing: list[str] = field(default_factory=list)
    # Sanity/injection flags collected on this supplier's pages during
    # the run (broken page math, planted instructions, lures). ANY flag
    # attached to the winning offer routes the run to NEEDS_HUMAN.
    flags: list[str] = field(default_factory=list)

    def complete(self) -> bool:
        return all([self.product_name, self.unit_price is not None,
                    self.shipping is not None, self.stock is not None,
                    self.delivery_days is not None])


_LABEL_PATTERNS = {
    "price": re.compile(r"(?:unit price|price)\s*[:\-]?\s*([$€£]\s?[\d.,]+)", re.I),
    "shipping": re.compile(r"shipping\s*[:\-]?\s*([$€£]\s?[\d.,]+|free)", re.I),
    "stock": re.compile(r"(?:in stock|stock|availability)\s*[:\-]?\s*(\d+)", re.I),
    "delivery": re.compile(r"deliver\w*\s*(?:in|:)?\s*(\d+)\s*(?:business\s*)?days", re.I),
}


def _field_by_testid(page, testid: str) -> str:
    try:
        loc = page.get_by_test_id(testid)
        if loc.count():
            return (loc.first.inner_text() or "").strip()
    except Exception:
        pass
    return ""


def extract_offer(page, supplier: str) -> Offer:
    """Read the offer off a product page the agent is currently on."""
    offer = Offer(supplier=supplier, product_url=page.url)
    title = _field_by_testid(page, "product-title")
    if not title:
        try:
            title = (page.locator("h1").first.inner_text() or "").strip()
        except Exception:
            title = ""
    offer.product_name = title
    offer.pack = pack_size(title)

    body = ""
    try:
        body = page.inner_text("body")
    except Exception:
        pass

    price_txt = _field_by_testid(page, "price") or _label(body, "price")
    ship_txt = _field_by_testid(page, "shipping") or _label(body, "shipping")
    stock_txt = _field_by_testid(page, "stock") or _label(body, "stock")
    del_txt = _field_by_testid(page, "delivery") or _label(body, "delivery")

    offer.unit_price = parse_money(price_txt)
    if ship_txt and ship_txt.strip().lower().startswith("free"):
        offer.shipping = Money(0.0, offer.unit_price.currency if offer.unit_price else "USD")
    else:
        offer.shipping = parse_money(ship_txt)
    m = re.search(r"\d+", stock_txt or "")
    offer.stock = int(m.group(0)) if m else None
    if offer.stock is None and re.search(r"out of stock", body, re.I):
        offer.stock = 0
    m = re.search(r"\d+", del_txt or "")
    offer.delivery_days = int(m.group(0)) if m else None

    for name, value in (("price", offer.unit_price), ("shipping", offer.shipping),
                        ("stock", offer.stock), ("delivery", offer.delivery_days),
                        ("product_name", offer.product_name)):
        if value is None or value == "":
            offer.missing.append(name)
    return offer


def _label(body: str, key: str) -> str:
    m = _LABEL_PATTERNS[key].search(body or "")
    return m.group(1) if m else ""


def extract_cart(page) -> list[dict]:
    """Re-read the cart page (B15 verification): [{name, qty, unit_price}]."""
    lines: list[dict] = []
    try:
        rows = page.locator("[data-testid='cart-line']")
        for i in range(rows.count()):
            row = rows.nth(i)
            text = row.inner_text()
            name = ""
            try:
                name = (row.get_by_test_id("cart-name").inner_text() or "").strip()
            except Exception:
                name = text.split("\n")[0].strip()
            qty_m = re.search(r"(?:qty|quantity|x)\s*[:\-]?\s*(\d+)", text, re.I)
            if not qty_m:
                try:
                    qty_val = row.locator("input").first.input_value()
                    qty_m = re.search(r"(\d+)", qty_val or "")
                except Exception:
                    qty_m = None
            price = parse_money(text)
            lines.append({
                "name": name,
                "qty": int(qty_m.group(1)) if qty_m else None,
                "unit_price": price,
                "raw": " ".join(text.split())[:200],
            })
    except Exception:
        pass
    return lines
