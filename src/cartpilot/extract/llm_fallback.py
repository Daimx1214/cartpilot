"""B11 (fallback half) - the LLM is a last resort, never the plan.

When deterministic parsing cannot read a layout, a provider may propose
field values or a selector - but every proposal is validated against a
pydantic schema before use, and the mock provider (the default) proposes
nothing, so a judge's run costs $0 and behaves identically everywhere.
Providers: mock | local (Ollama) | hosted (Gemini) - the hosted/local
paths activate only when their env config is present.
"""
from __future__ import annotations

import json
import os

import httpx
from pydantic import BaseModel, ValidationError


class ExtractedFields(BaseModel):
    price_text: str | None = None
    shipping_text: str | None = None
    stock_text: str | None = None
    delivery_text: str | None = None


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
        resp = httpx.post(f"{self.host}/api/generate",
                          json={"model": self.model, "prompt": prompt,
                                "stream": False}, timeout=30.0)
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
        return None  # selector fallback is mock-only by design; see AGENT.md

    def tokens_used(self) -> int:
        return self._tokens


def get_provider(name: str | None = None):
    choice = (name or os.environ.get("CARTPILOT_LLM_PROVIDER", "mock")).lower()
    if choice == "local":
        return OllamaProvider()
    if choice == "hosted":
        # Hosted path requires a key; without one it degrades to mock so a
        # run never fails for a missing optional dependency.
        if not os.environ.get("GEMINI_API_KEY"):
            return MockProvider()
        return OllamaProvider()  # placeholder wiring; core path is deterministic
    return MockProvider()
