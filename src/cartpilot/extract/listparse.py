"""Deterministic natural-language shopping-list parsing.

The chat UI accepts free text ("Order 20 wireless mouse, 15 keyboards,
and 10 USB cables") and turns it into a basket of {product, quantity}
items. The parser is deliberately rule-based and explainable - no LLM
is involved, and nothing is guessed:

- A segment with no recognisable quantity is a VALIDATION ERROR that
  names the segment, never a silent default.
- A segment the grammar cannot read at all is a validation error too.
- Quantities must be whole numbers in [1, MAX_QUANTITY].
- Duplicate products are merged (quantities added) and the merge is
  reported in the result notes, not hidden.

Grammar per segment (segments split on newlines, commas, semicolons,
" and " / " & "):
  [filler verbs] QTY [x] PRODUCT      "20 USB-C cable 2m"
  [filler verbs] PRODUCT x QTY        "USB-C cable 2m x 20"
  [filler verbs] a|an PRODUCT         quantity 1
  QTY may be digits or a number word from one..twenty.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_QUANTITY = 1000
MAX_ITEMS = 12

_NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20,
}

_FILLER = re.compile(
    r"^(?:please\s+|kindly\s+)?(?:order|buy|purchase|get|add|bring|"
    r"i\s+need|i\s+want|we\s+need|we\s+want|need|want)\s+",
    re.I)
_SPLIT = re.compile(r"[\n;,]+|\s+and\s+|\s*&\s*", re.I)
# A list typed without commas — "5 banana 6 apples" — is split at
# each point where a new "<digit> " quantity begins after a word.
_QTY_BOUNDARY = re.compile(r"(?<=[A-Za-z])\s+(?=\d+\s)")
_FILLER_WORDS = {"buy", "order", "purchase", "get", "add", "bring",
                 "need", "want", "please", "kindly"}


def _boundary_split(segment: str) -> list[str]:
    """Split "5 banana 6 apples" into its items — but never right
    after a filler verb ("buy 5 banana" stays one segment)."""
    cuts = []
    for m in _QTY_BOUNDARY.finditer(segment):
        word = re.search(r"([A-Za-z]+)$", segment[:m.start()])
        if word and word.group(1).lower() in _FILLER_WORDS:
            continue
        cuts.append(m.start())
    parts, prev = [], 0
    for cut in cuts:
        parts.append(segment[prev:cut])
        prev = cut
    parts.append(segment[prev:])
    return [p.strip() for p in parts if p.strip()]
_LEAD_QTY = re.compile(
    r"^(?P<qty>\d+|[a-z]+)\s*(?:x\s*|×\s*)?(?P<product>.+)$", re.I)
_TRAIL_QTY = re.compile(
    r"^(?P<product>.+?)\s*(?:x|×)\s*(?P<qty>\d+)$", re.I)


@dataclass
class ListItem:
    product: str
    quantity: int


@dataclass
class ParsedList:
    items: list[ListItem] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.items) and not self.errors


def _qty_value(token: str) -> int | None:
    token = token.strip().lower()
    if token.isdigit():
        return int(token)
    return _NUMBER_WORDS.get(token)


# Filler words that are never part of a product name when they sit
# at the edge of one - English imperatives plus the Roman-Urdu
# words buyers actually type ("5 charger lao", "usb cable
# chahiye"). Only edges are trimmed; the middle is untouched.
_EDGE_FILLER = ("please", "buy", "order", "get", "add", "bring",
                "lao", "chahiye", "mangwao", "bhejo", "or", "and")


def _clean_product(text: str) -> str:
    text = " ".join(text.strip().strip(".").split())
    words = text.split()
    while words and words[0].lower().strip(",") in _EDGE_FILLER:
        words.pop(0)
    while words and words[-1].lower().strip(",") in _EDGE_FILLER:
        words.pop()
    return " ".join(words)


def _check_qty(qty: int, segment: str, errors: list[str]) -> bool:
    if qty < 1 or qty > MAX_QUANTITY:
        errors.append(
            f"quantity {qty} in '{segment}' is out of range "
            f"(1-{MAX_QUANTITY})")
        return False
    return True


def parse_shopping_list(text: str) -> ParsedList:
    """Parse free text into basket items + validation errors.

    Never raises and never invents: anything unreadable lands in
    ``errors`` with the offending segment quoted."""
    result = ParsedList()
    if not text or not text.strip():
        result.errors.append("the shopping list is empty - type what "
                             "you need, e.g. '20 USB-C cable 2m'")
        return result
    segments = [s.strip() for s in _SPLIT.split(text) if s.strip()]
    segments = [part for s in segments
                for part in _boundary_split(s) if part]
    if not segments:
        result.errors.append("the shopping list is empty - type what "
                             "you need, e.g. '20 USB-C cable 2m'")
        return result
    by_key: dict[str, ListItem] = {}
    order: list[str] = []
    for raw in segments:
        segment = _FILLER.sub("", raw).strip()
        segment = re.sub(r"^and\s+", "", segment, flags=re.I).strip()
        if not segment:
            continue
        # "a dozen X" = 12 X; "2 dozen X" = 24 X; "X: 20" is the
        # colon form of the trailing-quantity pattern.
        segment = re.sub(r"\ba dozen\b", "12", segment, flags=re.I)
        segment = re.sub(
            r"\b(\d+)\s+dozen\b",
            lambda m: str(int(m.group(1)) * 12), segment, flags=re.I)
        segment = re.sub(r"^(.+?)\s*:\s*(\d+)$", r"\2 \1", segment)
        qty: int | None = None
        product: str | None = None
        m = _TRAIL_QTY.match(segment)
        if m:
            qty = int(m.group("qty"))
            product = _clean_product(m.group("product"))
        else:
            m = _LEAD_QTY.match(segment)
            if m:
                value = _qty_value(m.group("qty"))
                if value is not None:
                    qty = value
                    product = _clean_product(m.group("product"))
        if qty is None or product is None:
            result.errors.append(
                f"could not read a quantity in '{raw}' - write it "
                "like '20 USB-C cable 2m' or 'USB-C cable 2m x 20'")
            continue
        if not product or product.isdigit():
            result.errors.append(
                f"could not read a product name in '{raw}'")
            continue
        if not _check_qty(qty, raw, result.errors):
            continue
        key = " ".join(product.lower().split())
        if key in by_key:
            by_key[key].quantity += qty
            result.notes.append(
                f"'{product}' appeared twice - quantities merged "
                f"into one line of {by_key[key].quantity}")
        else:
            by_key[key] = ListItem(product=product, quantity=qty)
            order.append(key)
    result.items = [by_key[k] for k in order]
    if len(result.items) > MAX_ITEMS:
        result.errors.append(
            f"too many different products ({len(result.items)}); "
            f"the limit is {MAX_ITEMS} per shopping run")
        result.items = result.items[:MAX_ITEMS]
    if not result.items and not result.errors:
        result.errors.append("nothing readable in the shopping list")
    return result
