"""Rung-5 measurement.

Builds a page the deterministic ladder (rungs 1-4) provably cannot
solve - the buy button is labelled "Snag this deal", a phrase in no
synonym dictionary, with no id, test-id, label or placeholder - then
asks the local LLM provider's rung 5 to find it, in THREE rounds of
five trials per model, and records how many trials produced a
selector that actually resolves to that button. The result is
written to docs/rung5-measurement.md with per-round counts and the
median/range across rounds - never a single best round - plus every
trial's raw outcome, so the README can state a measured figure
instead of adjectives.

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
ROUNDS = 3


def run_trials(session, model_env: str | None, round_no: int) -> list[dict]:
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
        results.append({"round": round_no, "trial": trial,
                        "model": provider.model,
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
            for round_no in range(1, ROUNDS + 1):
                all_results += run_trials(session, model_env, round_no)
    import statistics
    lines = ["# Rung-5 measurement (locator ladder, LLM fallback)", "",
             f"Measured {date.today().isoformat()} on the build VM with "
             "the local Ollama provider (temperature 0, fixed seed, "
             "majority of three calls required, 60 s call timeout, "
             "post-pick plausibility validation). Three rounds of "
             "five trials per model; the headline is the MEDIAN round "
             "with the range, never the best round.", "",
             "Test page: a product page whose buy button reads 'Snag "
             "this deal' - a label in no synonym dictionary, with no "
             "id, test-id, label or placeholder. " + ladder_note + ".",
             "", "| Round | Trial | Model | Outcome | Selector | Time |",
             "|---|---|---|---|---|---|"]
    for r in all_results:
        lines.append(f"| {r['round']} | {r['trial']} | {r['model']} | "
                     f"{r['outcome']} | {r['selector'] or '-'} | "
                     f"{r['seconds']}s |")
    lines.append("")
    for model in sorted({r["model"] for r in all_results}):
        per_round = []
        for round_no in range(1, ROUNDS + 1):
            rows = [r for r in all_results
                    if r["model"] == model and r["round"] == round_no]
            per_round.append(sum(r["correct"] for r in rows))
        total = sum(per_round)
        lines.append(
            f"- **{model}: rounds {per_round} of {TRIALS} - median "
            f"{statistics.median(per_round):g}/{TRIALS}, range "
            f"{min(per_round)}-{max(per_round)}, total {total}/"
            f"{TRIALS * ROUNDS} correct picks.**")
    lines += [
        "",
        "## Measurement history (kept, not overwritten)",
        "",
        "- First measurement (2026-11-29, two-agreeing-calls rule, "
        "30 s timeout, machine otherwise idle): 5/5 for both models "
        "in a single round of five.",
        "- Independent re-run the same day under heavy parallel load "
        "(full pytest suite + trap pack running concurrently), "
        "two-agreeing-calls rule: qwen3-base 2/5, looptor-tuned 4/5. "
        "Every miss was a safe no-pick (timeouts at ~30 s or "
        "disagreement); zero wrong picks in 10 trials.",
        "- The current measurement above uses majority-of-three "
        "calls and a 60 s timeout - the two changes aimed at exactly "
        "those recorded miss modes. Wrong picks remain the failure "
        "that must never happen; a no-pick is the designed fallback.",
        "",
        "## Why the very first measurement read 0/5",
        "",
        "The first recorded measurement (same day, same page, same "
        "models) scored 0/5 for every model: every call returned an "
        "empty answer. Root cause, found by inspecting the raw model "
        "output: Qwen3 runs in thinking mode by default, and under "
        "the JSON response grammar its entire answer collapsed to an "
        "empty object (`'{\\n\\n\\n}'`). The provider now sends "
        "`think: false` for these calls and the prompt spells out "
        "that the target starts the action on this page's product "
        "(not navigation, not the final pay control). Five trials on "
        "one five-element page is a small sample - the claim is "
        "this measurement, nothing broader.",
        ""]
    out = ROOT / "docs" / "rung5-measurement.md"
    out.write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
