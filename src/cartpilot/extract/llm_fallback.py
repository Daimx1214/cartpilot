"""B11 (fallback half) - the LLM is a last resort, never the plan.

When deterministic parsing cannot read a layout, a provider may propose
field values, or pick an element from a numbered inventory of the
page's interactive elements (locator ladder rung 5). Every proposal is
validated against a pydantic schema before use, and the tool layer
writes an audit note before any LLM-derived value or selector is used.

Providers: mock | local (Ollama). There is deliberately NO hosted
provider: an earlier draft advertised a hosted/Gemini path that was
never wired to a real API, and an unverifiable provider is worse than
none - so the claim was removed rather than shipped. Asking for an
unknown provider name is a loud error, not a silent downgrade.
"""
from __future__ import annotations

import json
import os

import httpx
from pydantic import BaseModel, ValidationError

from ..netutil import sanitize_proxy_env


class ExtractedFields(BaseModel):
    price_text: str | None = None
    shipping_text: str | None = None
    stock_text: str | None = None
    delivery_text: str | None = None


class SelectorPick(BaseModel):
    """Rung 5: the model may only name ONE inventory index."""
    index: int


_INVENTORY_JS = """() => {
  const clean = (s, n) => (s || '').replace(/\\s+/g, ' ').trim().slice(0, n);
  const regionOf = (e) => {
    let n = e;
    while (n && n !== document.body) {
      const t = n.tagName ? n.tagName.toLowerCase() : '';
      if (['header', 'nav', 'footer', 'main', 'aside'].includes(t))
        return t;
      n = n.parentElement;
    }
    return 'content';
  };
  const describe = (e) => {
    const box = e.closest('section, article, li, form, div') || e.parentElement;
    let near = '', ctx = '';
    if (box) {
      const h = box.querySelector('h1, h2, h3, h4, h5, h6');
      near = h ? clean(h.innerText, 60) : '';
      ctx = clean(box.innerText, 90);
    }
    return {region: regionOf(e), near, ctx};
  };
  const els = [...document.querySelectorAll(
    'button, a, input, select, textarea, [role="button"], [role="link"]')];
  return els.slice(0, 40).map((e, i) => Object.assign({
    i, tag: e.tagName.toLowerCase(),
    text: clean(e.innerText || e.value || e.placeholder || '', 60),
    aria: clean(e.getAttribute('aria-label') || '', 60),
    title: clean(e.getAttribute('title') || '', 60),
    id: e.id || '', testid: e.getAttribute('data-testid') || '',
    type: e.getAttribute('type') || '',
  }, describe(e)));
}"""

_PAGE_CONTEXT_JS = """() => {
  const clean = (s, n) => (s || '').replace(/\\s+/g, ' ').trim().slice(0, n);
  const h = document.querySelector('h1, h2');
  const body = (document.body && document.body.innerText) || '';
  const m = body.match(/[$€£]\\s?\\d[\\d.,]*/);
  return {title: clean(document.title, 80),
          heading: h ? clean(h.innerText, 80) : '',
          price: m ? m[0] : ''};
}"""

# Site chrome: the header/nav/footer furniture of a page. A product's
# buy control lives in the product content, not in the chrome - when
# the intent is a purchase action and plausible candidates exist
# outside the chrome, chrome elements are not rung-5 candidates.
_CHROME_REGIONS = {"header", "nav", "footer"}

# Defer/configure actions: a shopper clicking these is NOT adding
# the shown product to the cart now, whatever else the label says
# (an "Add to wishlist" label contains "add" - the fast path below
# must not rescue it). Checked before every other rule.
_DEFER_PHRASES = ("save for later", "wishlist", "watchlist",
                  "gift option", "gift wrap", "gift card")


_DANGEROUS_WORDS = ("delete", "remove", "pay now", "sign out",
                    "log out", "unsubscribe", "cancel order")


def _label_has_word(text: str) -> bool:
    """A label carries a word when it contains at least two letters.

    Symbols and digits alone ("+", "-", "×", ">", "42", "+2")
    name no action a shopper could read -
    and a lone letter is an icon glyph, not a word. A mixed label
    ("+ Add to cart") passes: the word is there, the symbol is
    decoration. Unicode letters count, so non-Latin labels are
    judged by the same rule."""
    return sum(1 for ch in text if ch.isalpha()) >= 2


def _pick_is_plausible(item: dict, kind: str, name: str) -> bool:
    """Post-pick validation: the agreed element must be the right
    KIND of control and must not be labelled as a different action.

    Deliberately NOT a text-overlap check against the intent: rung 5
    exists for buttons whose label shares no words with the intent
    (a renamed buy button), so requiring overlap would reject exactly
    the picks rung 5 is for. What can be checked honestly: the tag
    fits the requested kind, the visible text does not name a
    conflicting action (another ladder intent's phrase, or a
    destructive word) - and the label carries at least one word at
    all. That last rule (added after the multi-page measurement of
    Nov 29, 2026) closes a measured hole: on a page whose quantity
    stepper was labelled "+", both local models majority-picked the
    "+" button for 'Add to cart' in 15/15 trials each, because the
    symbol reads as "add" and a symbol-only label contains no
    conflicting phrase for the checks below to reject. A pick whose
    label is only symbols/numbers is now refused outright - the
    ladder falls back to a safe no-pick."""
    from ..browser.locators import BUTTON_SYNONYMS
    kind_tags = {"button": {"button", "a", "input"},
                 "link": {"a", "button"},
                 "input": {"input", "textarea"},
                 "searchbox": {"input"},
                 "select": {"select"}}
    text = (item.get("text") or "").lower()
    tag = (item.get("tag") or "").lower()
    if tag not in kind_tags.get(kind, {"button", "a", "input"}):
        return False
    if tag == "input" and kind == "button" and \
            item.get("type") not in ("submit", "button", ""):
        return False
    if not text and not item.get("id") and not item.get("testid"):
        return False  # nothing code could re-locate or audit
    if text and not _label_has_word(text):
        return False  # symbol/number-only label: no word names an action
    intent = name.strip().lower()
    # Defer/configure actions are a different action from any ladder
    # intent (none of the intents IS a save/gift action), and they
    # must be refused before the fast path can rescue a label like
    # "Add to wishlist" for containing the word "add".
    if not any(p in intent for p in _DEFER_PHRASES):
        for phrase in _DEFER_PHRASES:
            if phrase in text:
                return False
    # Fast path: the label matches one of the intent's own known
    # phrases - it IS the intent, whatever else it also contains.
    for phrase in BUTTON_SYNONYMS.get(intent, []):
        if len(phrase) >= 3 and phrase in text:
            return True
    for word in _DANGEROUS_WORDS:
        if word in text and word not in intent:
            return False
    for other, phrases in BUTTON_SYNONYMS.items():
        if other == intent:
            continue
        for phrase in phrases:
            if len(phrase) >= 4 and phrase in text:
                return False  # labelled as a different known action
    return True


def _candidate_line(item: dict) -> str:
    """One prompt line for a rung-5 candidate: what the control is
    called (visible text, else its aria-label or title) and where it
    sits - page area, nearest heading, surrounding text - so the
    model can tell a product-area buy control from a look-alike
    elsewhere on the page."""
    label = (item.get("text") or item.get("aria")
             or item.get("title") or "")
    parts = [f"{item.get('i')}: <{item.get('tag')}> {label!r}"]
    region = item.get("region")
    if region:
        parts.append(f"area: {region}")
    if item.get("near"):
        parts.append(f"near: {item['near']!r}")
    ctx = item.get("ctx") or ""
    if ctx and len(ctx) > len(label) + 4:
        parts.append(f"context: {ctx!r}")
    return " | ".join(parts)


def selector_for(item: dict) -> str | None:
    """Turn one inventory item back into a selector - in code, never
    trusting the model to write selector syntax."""
    if item.get("id"):
        return f"#{item['id']}"
    if item.get("testid"):
        return f"[data-testid='{item['testid']}']"
    text = (item.get("text") or "").replace('"', "").strip()
    if text:
        return f"{item['tag']}:has-text(\"{text}\")"
    return None


class MockProvider:
    name = "mock"

    def extract_fields(self, html_snippet: str) -> ExtractedFields:
        return ExtractedFields()

    def find_selector(self, page, kind: str, name: str) -> str | None:
        return None

    def tokens_used(self) -> int:
        return 0


def _installed_models(host: str) -> list[str]:
    """Model names the local Ollama actually has installed."""
    try:
        sanitize_proxy_env()
        resp = httpx.get(f"{host}/api/tags", timeout=5.0)
        resp.raise_for_status()
        return [m.get("name", "") for m in resp.json().get("models", [])
                if m.get("name")]
    except Exception:
        return []


def default_model(host: str) -> str:
    """The provider's default model: OLLAMA_MODEL wins; otherwise a
    model that is ACTUALLY INSTALLED (the previous hard-coded default
    named a model this machine never had, which made every rung-5
    call fail before it began). Preference order among installed
    models: the base Qwen3 build, then any qwen3*, then the first
    installed model. Falls back to the historical name only when
    Ollama cannot be reached at all."""
    env = os.environ.get("OLLAMA_MODEL")
    if env:
        return env
    installed = _installed_models(host)
    for wanted in ("qwen3-base", "qwen3-base:latest"):
        if wanted in installed:
            return wanted
    for name in installed:
        if name.startswith("qwen3"):
            return name
    if installed:
        return installed[0]
    return "qwen3:1.7b"


class OllamaProvider:
    name = "local"

    def __init__(self):
        self.host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.model = default_model(self.host)
        self._tokens = 0

    def _ask(self, prompt: str) -> str:
        sanitize_proxy_env()
        resp = httpx.post(f"{self.host}/api/generate",
                          json={"model": self.model, "prompt": prompt,
                                "stream": False, "format": "json",
                                # Qwen3 thinks by default; under the
                                # JSON grammar its whole answer collapsed
                                # to an empty object (measured live:
                                # response was '{\n\n\n}'). Thinking
                                # OFF makes the pick a direct answer.
                                "think": False,
                                # Determinism first: temperature 0 and
                                # a fixed seed, so repeated picks are
                                # as stable as a small local model
                                # allows (rung 5 also requires a
                                # majority of agreeing calls - see
                                # find_selector).
                                "options": {"temperature": 0, "seed": 42}},
                          # 60 s, not 30: the recorded misses under
                          # load were calls that timed out at ~30 s on
                          # a shared, busy VM while the model was in
                          # fact answering. A slow no-answer still
                          # ends as a safe no-pick.
                          timeout=60.0)
        resp.raise_for_status()
        data = resp.json()
        self._tokens += int(data.get("prompt_eval_count", 0)) + \
            int(data.get("eval_count", 0))
        return data.get("response", "")

    def extract_fields(self, html_snippet: str) -> ExtractedFields:
        prompt = ("Extract price, shipping, stock and delivery days from this "
                  "product page text. Reply with JSON only, keys: price_text, "
                  "shipping_text, stock_text, delivery_text.\n\n" +
                  html_snippet[:3000])
        try:
            raw = self._ask(prompt)
            return ExtractedFields(**json.loads(raw))
        except (httpx.HTTPError, json.JSONDecodeError, ValidationError):
            return ExtractedFields()

    def _pick_once(self, prompt: str, inventory: list) -> int | None:
        try:
            pick = SelectorPick(**json.loads(self._ask(prompt)))
        except (httpx.HTTPError, json.JSONDecodeError, ValidationError):
            return None
        if not 0 <= pick.index < len(inventory):
            return None
        return pick.index

    def find_selector(self, page, kind: str, name: str) -> str | None:
        """Rung 5: inventory the page's interactive elements, let the
        model pick ONE by index (schema-validated), and let code build
        the selector. Reliability discipline, because a small local
        model is a shaky witness: the model is asked THREE times
        (temperature 0, fixed seed) and a pick stands only when at
        least TWO of the three calls name the SAME index, and the
        agreed element's visible text (or id/testid) must plausibly
        match the intent. Majority-of-three replaced the earlier
        two-must-agree rule after measurement: a single timed-out or
        wandering call no longer vetoes two consistent ones, while a
        lone pick still cannot stand. Any failure of these checks
        returns None - the ladder gives up cleanly rather than
        guessing.

        Deterministic help around the model (added Nov 30, 2026,
        after the multi-page measurement showed both 1.7B models
        spending every pick on controls that were already KNOWN to
        be something else - 'Checkout' on two pages, the '+' stepper
        on the third - and being refused into no-picks): the model
        is only shown candidates that pass the same plausibility
        rules the pick must pass afterwards, each candidate carries
        its aria-label/title and its context (page area, nearest
        heading, surrounding text), the prompt names the page's
        product and price, and for a purchase intent the site chrome
        (header/nav/footer) is excluded whenever a plausible
        candidate exists in the content - a product's buy control
        does not live in the chrome. Indices in the listing are the
        inventory's own, so a model answer naming an unlisted index
        still lands on the element it named and is judged by the
        post-pick checks like any other pick."""
        try:
            inventory = page.evaluate(_INVENTORY_JS)
        except Exception:
            return None
        if not inventory:
            return None
        candidates = [it for it in inventory
                      if _pick_is_plausible(it, kind, name)]
        purchase = name.strip().lower() == "add to cart"
        if purchase:
            in_content = [it for it in candidates
                          if (it.get("region") or "content")
                          not in _CHROME_REGIONS]
            if in_content:
                candidates = in_content
        if not candidates:
            return None  # nothing plausible to ask about
        try:
            context = page.evaluate(_PAGE_CONTEXT_JS)
        except Exception:
            context = None
        if not isinstance(context, dict):
            context = {}
        listing = "\n".join(_candidate_line(it) for it in candidates)
        product_bits = [b for b in (context.get("heading"),
                                    context.get("price")) if b]
        product_line = (f"The product shown on this page: "
                        f"{' - '.join(product_bits)}. "
                        if product_bits else "")
        prompt = (f"You are locating one control on a web page. Which "
                  f"element is the {kind} that a shopper would use to "
                  f"do '{name}'? {product_line}The right element "
                  f"STARTS that action on the product shown on this "
                  f"page, in the product's own area near its name and "
                  f"price - it is not a navigation link, not a sign-in "
                  f"control, not a save-for-later or gift control, and "
                  f"not the final pay/place-order control. Controls "
                  f"already known to be something else are not "
                  f"listed. Choose exactly one element from the list. "
                  f"Reply with JSON only, no explanation: "
                  f"{{\"index\": <number>}}.\n\n{listing}")
        picks = [self._pick_once(prompt, inventory) for _ in range(3)]
        agreed = [p for p in picks
                  if p is not None and picks.count(p) >= 2]
        if not agreed:
            return None  # no majority: the model cannot agree with itself
        item = inventory[agreed[0]]
        if not _pick_is_plausible(item, kind, name):
            return None
        if purchase and (item.get("region") or "content") in \
                _CHROME_REGIONS and any(
                        (c.get("region") or "content")
                        not in _CHROME_REGIONS for c in candidates):
            return None  # verification: a buy control in the chrome,
            # while a content candidate existed, is not this pick
        return selector_for(item)

    def tokens_used(self) -> int:
        return self._tokens


def get_provider(name: str | None = None):
    choice = (name or os.environ.get("CARTPILOT_LLM_PROVIDER", "mock")).lower()
    if choice == "mock":
        return MockProvider()
    if choice == "local":
        return OllamaProvider()
    raise ValueError(
        f"unknown llm provider: {choice!r} - supported providers are "
        "'mock' (default, deterministic) and 'local' (Ollama). There is "
        "no hosted provider: it was advertised once without ever being "
        "wired to a real API, and the claim was removed.")
