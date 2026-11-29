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


class OllamaProvider:
    name = "local"

    def __init__(self):
        self.host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        self.model = os.environ.get("OLLAMA_MODEL", "qwen3:1.7b")
        self._tokens = 0

    def _ask(self, prompt: str) -> str:
        sanitize_proxy_env()
        resp = httpx.post(f"{self.host}/api/generate",
                          json={"model": self.model, "prompt": prompt,
                                "stream": False, "format": "json"},
                          timeout=30.0)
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

    def find_selector(self, page, kind: str, name: str) -> str | None:
        """Rung 5: inventory the page's interactive elements, let the
        model pick ONE by index (schema-validated), and let code build
        the selector. Any failure returns None - the ladder gives up
        cleanly rather than guessing."""
        try:
            inventory = page.evaluate(_INVENTORY_JS)
        except Exception:
            return None
        if not inventory:
            return None
        listing = "\n".join(
            f"{it['i']}: <{it['tag']}> {it['text']!r}" for it in inventory)
        prompt = (f"Which element is the {kind} labelled or acting as "
                  f"'{name}'? Reply with JSON only: "
                  f"{{\"index\": <number>}}.\n\n{listing}")
        try:
            pick = SelectorPick(**json.loads(self._ask(prompt)))
        except (httpx.HTTPError, json.JSONDecodeError, ValidationError):
            return None
        if not 0 <= pick.index < len(inventory):
            return None
        return selector_for(inventory[pick.index])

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
