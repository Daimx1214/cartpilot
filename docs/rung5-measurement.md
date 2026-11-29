# Rung-5 measurement (locator ladder, LLM fallback)

Measured 2026-11-29 on the build VM with the local Ollama provider (temperature 0, fixed seed, two agreeing calls required, post-pick plausibility validation).

Test page: a product page whose buy button reads 'Snag this deal' - a label in no synonym dictionary, with no id, test-id, label or placeholder. rungs 1-4 confirmed unable to locate the button (LocatorFailed, as designed).

| Trial | Model | Outcome | Selector | Time |
|---|---|---|---|---|
| 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 13.8s |
| 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.5s |
| 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.5s |
| 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 14.7s |
| 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 15.8s |
| 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 16.7s |
| 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.3s |
| 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 12.3s |
| 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 12.7s |
| 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.2s |

- **looptor-tuned: 5/5 correct picks.**
- **qwen3-base:latest: 5/5 correct picks.**

## Independent re-run (judge-style audit, later on 2026-11-29)

The same script was re-run the same day by an independent checker,
while the full pytest suite and the trap pack were running at the
same time on this shared 1.5-CPU VM. Under that load the scores were
lower: **qwen3-base 2/5, looptor-tuned 4/5**. Every miss was a safe
"no pick" (the two calls timed out at ~30 s or disagreed, so the
ladder gave up cleanly) — **zero wrong picks in 10 trials**: rung 5
never clicked the wrong element, it just sometimes cannot help.
Honest reading: the 5/5 above is the recorded measurement under the
stated conditions, not a guaranteed rate. Rung 5 is best-effort,
load-sensitive, off by default, and nothing in the shipped job
depends on it — deterministic rungs 1–4 carry every control.

## Why an earlier measurement read 0/5

The first recorded measurement (same day, same page, same models) scored 0/5 for every model: every call returned an empty answer. Root cause, found by inspecting the raw model output: Qwen3 runs in thinking mode by default, and under the JSON response grammar its entire answer collapsed to an empty object (`'{\n\n\n}'`). The provider now sends `think: false` for these calls and the prompt spells out that the target starts the action on this page's product (not navigation, not the final pay control). The discipline around the pick did not change: temperature 0, fixed seed, two calls must agree, post-pick plausibility validation. Five trials on one five-element page is a small sample - the claim is this measurement, nothing broader.
