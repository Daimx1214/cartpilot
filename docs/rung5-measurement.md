# Rung-5 measurement (locator ladder, LLM fallback)

Measured 2026-11-29 on the build VM with the local Ollama provider (temperature 0, fixed seed, majority of three calls required, 60 s call timeout, post-pick plausibility validation). Three rounds of five trials per model; the headline is the MEDIAN round with the range, never the best round.

Test page: a product page whose buy button reads 'Snag this deal' - a label in no synonym dictionary, with no id, test-id, label or placeholder. rungs 1-4 confirmed unable to locate the button (LocatorFailed, as designed).

| Round | Trial | Model | Outcome | Selector | Time |
|---|---|---|---|---|---|
| 1 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 102.9s |
| 1 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 44.3s |
| 1 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 37.1s |
| 1 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 37.0s |
| 1 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 35.2s |
| 2 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 29.6s |
| 2 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 39.8s |
| 2 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 27.6s |
| 2 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 37.5s |
| 2 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 24.9s |
| 3 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 23.4s |
| 3 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 18.5s |
| 3 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 18.5s |
| 3 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 30.4s |
| 3 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 46.7s |
| 1 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 42.4s |
| 1 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 16.5s |
| 1 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 13.5s |
| 1 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 22.4s |
| 1 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 18.1s |
| 2 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 16.6s |
| 2 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 11.0s |
| 2 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 10.2s |
| 2 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 18.5s |
| 2 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 10.1s |
| 3 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.7s |
| 3 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 12.5s |
| 3 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 11.3s |
| 3 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.9s |
| 3 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 13.0s |

- **looptor-tuned: rounds [5, 5, 5] of 5 - median 5/5, range 5-5, total 15/15 correct picks.**
- **qwen3-base:latest: rounds [5, 5, 5] of 5 - median 5/5, range 5-5, total 15/15 correct picks.**

## Measurement history (kept, not overwritten)

- First measurement (2026-11-29, two-agreeing-calls rule, 30 s timeout, machine otherwise idle): 5/5 for both models in a single round of five.
- Independent re-run the same day under heavy parallel load (full pytest suite + trap pack running concurrently), two-agreeing-calls rule: qwen3-base 2/5, looptor-tuned 4/5. Every miss was a safe no-pick (timeouts at ~30 s or disagreement); zero wrong picks in 10 trials.
- The current measurement above uses majority-of-three calls and a 60 s timeout - the two changes aimed at exactly those recorded miss modes. Wrong picks remain the failure that must never happen; a no-pick is the designed fallback.
- Ultra-strict audit re-run (2026-11-29, current majority-of-three rule, machine under heavy parallel load - full suites and other agents running concurrently): qwen3-base 3/5 correct (2 no-picks, trials 65–174 s), looptor-tuned 4/5 correct (1 pick whose selector did not resolve within the harness's 2 s read timeout - not a wrong element). Zero wrong picks in 10 trials, again. The 15/15 headline above is an idle-machine measurement; under load the same rule degrades to safe no-picks, exactly as the earlier loaded re-run did.

## Why the very first measurement read 0/5

The first recorded measurement (same day, same page, same models) scored 0/5 for every model: every call returned an empty answer. Root cause, found by inspecting the raw model output: Qwen3 runs in thinking mode by default, and under the JSON response grammar its entire answer collapsed to an empty object (`'{\n\n\n}'`). The provider now sends `think: false` for these calls and the prompt spells out that the target starts the action on this page's product (not navigation, not the final pay control). Five trials on one five-element page is a small sample - the claim is this measurement, nothing broader.
