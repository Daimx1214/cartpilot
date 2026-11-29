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
  const els = [...document.querySelectorAll(
    'button, a, input, select, textarea, [role="button"], [role="link"]')];
  return els.slice(0, 40).map((e, i) => ({
    i, tag: e.tagName.toLowerCase(),
    text: (e.innerText || e.value || e.placeholder || '').trim().slice(0, 60),
    id: e.id || '', testid: e.getAttribute('data-testid') || '',
    type: e.getAttribute('type') || '',
  }));
}"""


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
        guessing."""
        try:
            inventory = page.evaluate(_INVENTORY_JS)
        except Exception:
            return None
        if not inventory:
            return None
        listing = "\n".join(
            f"{it['i']}: <{it['tag']}> {it['text']!r}" for it in inventory)
        prompt = (f"You are locating one control on a web page. Which "
                  f"element is the {kind} that a shopper would use to "
                  f"do '{name}'? The right element STARTS that action "
                  f"on the product shown on this page - it is not a "
                  f"navigation link, not a sign-in control, and not "
                  f"the final pay/place-order control. Choose exactly "
                  f"one element from the list. Reply with JSON only, "
                  f"no explanation: "
                  f"{{\"index\": <number>}}.\n\n{listing}")
        picks = [self._pick_once(prompt, inventory) for _ in range(3)]
        agreed = [p for p in picks
                  if p is not None and picks.count(p) >= 2]
        if not agreed:
            return None  # no majority: the model cannot agree with itself
        item = inventory[agreed[0]]
        if not _pick_is_plausible(item, kind, name):
            return None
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
