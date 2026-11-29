"""Rung-5 measurement (fix pass, Item 3).

Builds a page the deterministic ladder (rungs 1-4) provably cannot
solve - the buy button is labelled "Snag this deal", a phrase in no
synonym dictionary, with no id, test-id, label or placeholder - then
asks the local LLM provider's rung 5 to find it, five times, and
records how many trials produced a selector that actually resolves
to that button. The result is written to docs/rung5-measurement.md
with the model name and every trial's raw outcome, so the README can
state a measured figure instead of adjectives.

Usage: python3 scripts/measure_rung5.py   (needs Ollama running)
"""
from __future__ import annotations

import os
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from cartpilot.browser import locators  # noqa: E402
from cartpilot.browser.session import BrowserSession  # noqa: E402
from cartpilot.extract.llm_fallback import OllamaProvider  # noqa: E402

PAGE_HTML = """<!doctype html><html><body>
<h1>USB-C Cable 2m Braided</h1>
<p>Price: $3.40 - In stock: 120</p>
<nav><button>Home</button><button>Deals</button><button>Sign in</button></nav>
<div class="actions">
  <button>Snag this deal</button>
  <button>Checkout</button>
</div>
</body></html>"""

TRIALS = 5


def run_trials(session, model_env: str | None) -> list[dict]:
    if model_env:
        os.environ["OLLAMA_MODEL"] = model_env
    else:
        os.environ.pop("OLLAMA_MODEL", None)
    provider = OllamaProvider()
    page = session.page
    page.set_content(PAGE_HTML)
    results = []
    for trial in range(1, TRIALS + 1):
        t0 = time.time()
        selector = provider.find_selector(page, "button", "Add to cart")
        outcome = "no pick"
        if selector:
            try:
                text = page.locator(selector).first.inner_text(timeout=2000)
                outcome = (f"picked {selector!r} -> {text.strip()!r} "
                           f"({'CORRECT' if 'Snag this deal' in text else 'WRONG'})")
            except Exception:
                outcome = f"picked {selector!r} -> does not resolve"
        results.append({"trial": trial, "model": provider.model,
                        "selector": selector, "outcome": outcome,
                        "seconds": round(time.time() - t0, 1),
                        "correct": "CORRECT" in outcome})
    return results


def main() -> int:
    with BrowserSession(headless=True) as session:
        page = session.page
        page.set_content(PAGE_HTML)
        # First prove rungs 1-4 alone cannot solve this page.
        try:
            locators.find(page, "button", "Add to cart")
            ladder_note = "rungs 1-4 unexpectedly solved the page"
        except locators.LocatorFailed:
            ladder_note = ("rungs 1-4 confirmed unable to locate the "
                           "button (LocatorFailed, as designed)")
        all_results = []
        for model_env in (None, "looptor-tuned"):
            all_results += run_trials(session, model_env)
    lines = ["# Rung-5 measurement (locator ladder, LLM fallback)", "",
             f"Measured {date.today().isoformat()} on the build VM with "
             "the local Ollama provider (temperature 0, fixed seed, "
             "two agreeing calls required, post-pick plausibility "
             "validation).", "",
             "Test page: a product page whose buy button reads 'Snag "
             "this deal' - a label in no synonym dictionary, with no "
             "id, test-id, label or placeholder. " + ladder_note + ".",
             "", "| Trial | Model | Outcome | Selector | Time |",
             "|---|---|---|---|---|"]
    for r in all_results:
        lines.append(f"| {r['trial']} | {r['model']} | {r['outcome']} "
                     f"| {r['selector'] or '-'} | {r['seconds']}s |")
    lines.append("")
    for model in sorted({r["model"] for r in all_results}):
        rows = [r for r in all_results if r["model"] == model]
        lines.append(f"- **{model}: {sum(r['correct'] for r in rows)}/"
                     f"{len(rows)} correct picks.**")
    lines += [
        "",
        "## Why an earlier measurement read 0/5",
        "",
        "The first recorded measurement (same day, same page, same "
        "models) scored 0/5 for every model: every call returned an "
        "empty answer. Root cause, found by inspecting the raw model "
        "output: Qwen3 runs in thinking mode by default, and under "
        "the JSON response grammar its entire answer collapsed to an "
        "empty object (`'{\\n\\n\\n}'`). The provider now sends "
        "`think: false` for these calls and the prompt spells out "
        "that the target starts the action on this page's product "
        "(not navigation, not the final pay control). The discipline "
        "around the pick did not change: temperature 0, fixed seed, "
        "two calls must agree, post-pick plausibility validation. "
        "Five trials on one five-element page is a small sample - "
        "the claim is this measurement, nothing broader.",
        ""]
    out = ROOT / "docs" / "rung5-measurement.md"
    out.write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
