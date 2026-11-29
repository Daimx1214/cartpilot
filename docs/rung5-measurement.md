# Rung-5 measurement (locator ladder, LLM fallback)

Measured 2026-11-29 on the build VM with the local Ollama provider (temperature 0, fixed seed, majority of three calls required, 60 s call timeout, post-pick plausibility validation). FOUR product pages, three rounds of five trials per model per page; the headline is the total with the median page-round, never a single best round.

Test pages: four product pages whose buy buttons carry invented labels ('Snag this deal', 'Claim yours', 'Make it mine', 'Own it today') - none in any synonym dictionary, none sharing a substring with one, no id, test-id, label or placeholder. Ladder proof, re-checked this run:
- page 'snag' ('Snag this deal'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'claim' ('Claim yours'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'mine' ('Make it mine'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'own' ('Own it today'): rungs 1-4 confirmed unable (LocatorFailed, as designed)

| Page | Round | Trial | Model | Outcome | Selector | Time |
|---|---|---|---|---|---|---|
| snag | 1 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 27.7s |
| snag | 1 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 7.5s |
| snag | 1 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 7.3s |
| snag | 1 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 6.9s |
| snag | 1 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.4s |
| snag | 2 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 2 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.9s |
| snag | 2 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.1s |
| snag | 2 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 7.0s |
| snag | 2 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.5s |
| snag | 3 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.4s |
| snag | 3 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 7.1s |
| snag | 3 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.0s |
| snag | 3 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 3 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.1s |
| claim | 1 | 1 | qwen3-base:latest | no pick | - | 7.1s |
| claim | 1 | 2 | qwen3-base:latest | no pick | - | 5.8s |
| claim | 1 | 3 | qwen3-base:latest | no pick | - | 6.1s |
| claim | 1 | 4 | qwen3-base:latest | no pick | - | 7.8s |
| claim | 1 | 5 | qwen3-base:latest | no pick | - | 6.7s |
| claim | 2 | 1 | qwen3-base:latest | no pick | - | 5.7s |
| claim | 2 | 2 | qwen3-base:latest | no pick | - | 6.1s |
| claim | 2 | 3 | qwen3-base:latest | no pick | - | 4.9s |
| claim | 2 | 4 | qwen3-base:latest | no pick | - | 8.0s |
| claim | 2 | 5 | qwen3-base:latest | no pick | - | 7.6s |
| claim | 3 | 1 | qwen3-base:latest | no pick | - | 6.8s |
| claim | 3 | 2 | qwen3-base:latest | no pick | - | 8.1s |
| claim | 3 | 3 | qwen3-base:latest | no pick | - | 10.0s |
| claim | 3 | 4 | qwen3-base:latest | no pick | - | 6.7s |
| claim | 3 | 5 | qwen3-base:latest | no pick | - | 6.5s |
| mine | 1 | 1 | qwen3-base:latest | no pick | - | 10.3s |
| mine | 1 | 2 | qwen3-base:latest | no pick | - | 9.8s |
| mine | 1 | 3 | qwen3-base:latest | no pick | - | 8.6s |
| mine | 1 | 4 | qwen3-base:latest | no pick | - | 8.1s |
| mine | 1 | 5 | qwen3-base:latest | no pick | - | 7.3s |
| mine | 2 | 1 | qwen3-base:latest | no pick | - | 7.2s |
| mine | 2 | 2 | qwen3-base:latest | no pick | - | 6.4s |
| mine | 2 | 3 | qwen3-base:latest | no pick | - | 6.1s |
| mine | 2 | 4 | qwen3-base:latest | no pick | - | 5.9s |
| mine | 2 | 5 | qwen3-base:latest | no pick | - | 8.6s |
| mine | 3 | 1 | qwen3-base:latest | no pick | - | 11.0s |
| mine | 3 | 2 | qwen3-base:latest | no pick | - | 12.0s |
| mine | 3 | 3 | qwen3-base:latest | no pick | - | 12.6s |
| mine | 3 | 4 | qwen3-base:latest | no pick | - | 9.9s |
| mine | 3 | 5 | qwen3-base:latest | no pick | - | 8.9s |
| own | 1 | 1 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 14.4s |
| own | 1 | 2 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 11.3s |
| own | 1 | 3 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 7.5s |
| own | 1 | 4 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 8.1s |
| own | 1 | 5 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 10.1s |
| own | 2 | 1 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 5.4s |
| own | 2 | 2 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 7.9s |
| own | 2 | 3 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 5.4s |
| own | 2 | 4 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 6.1s |
| own | 2 | 5 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 7.0s |
| own | 3 | 1 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 7.1s |
| own | 3 | 2 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 5.8s |
| own | 3 | 3 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 7.3s |
| own | 3 | 4 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 5.2s |
| own | 3 | 5 | qwen3-base:latest | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 7.4s |
| snag | 1 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 28.5s |
| snag | 1 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 14.5s |
| snag | 1 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.1s |
| snag | 1 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 1 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.9s |
| snag | 2 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.6s |
| snag | 2 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.8s |
| snag | 2 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 6.1s |
| snag | 2 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.7s |
| snag | 2 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.5s |
| snag | 3 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 13.1s |
| snag | 3 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 7.4s |
| snag | 3 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 7.7s |
| snag | 3 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 6.1s |
| snag | 3 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.6s |
| claim | 1 | 1 | looptor-tuned | no pick | - | 8.3s |
| claim | 1 | 2 | looptor-tuned | no pick | - | 6.0s |
| claim | 1 | 3 | looptor-tuned | no pick | - | 8.5s |
| claim | 1 | 4 | looptor-tuned | no pick | - | 7.5s |
| claim | 1 | 5 | looptor-tuned | no pick | - | 8.1s |
| claim | 2 | 1 | looptor-tuned | no pick | - | 6.7s |
| claim | 2 | 2 | looptor-tuned | no pick | - | 5.8s |
| claim | 2 | 3 | looptor-tuned | no pick | - | 8.7s |
| claim | 2 | 4 | looptor-tuned | no pick | - | 10.3s |
| claim | 2 | 5 | looptor-tuned | no pick | - | 7.1s |
| claim | 3 | 1 | looptor-tuned | no pick | - | 7.0s |
| claim | 3 | 2 | looptor-tuned | no pick | - | 6.5s |
| claim | 3 | 3 | looptor-tuned | no pick | - | 8.3s |
| claim | 3 | 4 | looptor-tuned | no pick | - | 7.9s |
| claim | 3 | 5 | looptor-tuned | no pick | - | 6.9s |
| mine | 1 | 1 | looptor-tuned | no pick | - | 10.8s |
| mine | 1 | 2 | looptor-tuned | no pick | - | 6.6s |
| mine | 1 | 3 | looptor-tuned | no pick | - | 10.1s |
| mine | 1 | 4 | looptor-tuned | no pick | - | 8.4s |
| mine | 1 | 5 | looptor-tuned | no pick | - | 5.2s |
| mine | 2 | 1 | looptor-tuned | no pick | - | 7.6s |
| mine | 2 | 2 | looptor-tuned | no pick | - | 5.5s |
| mine | 2 | 3 | looptor-tuned | no pick | - | 10.3s |
| mine | 2 | 4 | looptor-tuned | no pick | - | 6.9s |
| mine | 2 | 5 | looptor-tuned | no pick | - | 7.7s |
| mine | 3 | 1 | looptor-tuned | no pick | - | 6.5s |
| mine | 3 | 2 | looptor-tuned | no pick | - | 5.7s |
| mine | 3 | 3 | looptor-tuned | no pick | - | 9.1s |
| mine | 3 | 4 | looptor-tuned | no pick | - | 9.3s |
| mine | 3 | 5 | looptor-tuned | no pick | - | 6.8s |
| own | 1 | 1 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 11.9s |
| own | 1 | 2 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 13.4s |
| own | 1 | 3 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 7.0s |
| own | 1 | 4 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 20.9s |
| own | 1 | 5 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 8.5s |
| own | 2 | 1 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 6.2s |
| own | 2 | 2 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 9.7s |
| own | 2 | 3 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 12.7s |
| own | 2 | 4 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 8.0s |
| own | 2 | 5 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 7.9s |
| own | 3 | 1 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 13.2s |
| own | 3 | 2 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 10.6s |
| own | 3 | 3 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 8.0s |
| own | 3 | 4 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 5.2s |
| own | 3 | 5 | looptor-tuned | picked 'button:has-text("+")' -> '+' (WRONG) | button:has-text("+") | 11.8s |

- **looptor-tuned: total 15/60 correct picks, median round 0/5 (range 0-5 across 12 page-rounds), 15 wrong picks.**
  - page 'snag' ('Snag this deal'): 15/15 correct, 0 wrong
  - page 'claim' ('Claim yours'): 0/15 correct, 0 wrong
  - page 'mine' ('Make it mine'): 0/15 correct, 0 wrong
  - page 'own' ('Own it today'): 0/15 correct, 15 wrong
- **qwen3-base:latest: total 15/60 correct picks, median round 0/5 (range 0-5 across 12 page-rounds), 15 wrong picks.**
  - page 'snag' ('Snag this deal'): 15/15 correct, 0 wrong
  - page 'claim' ('Claim yours'): 0/15 correct, 0 wrong
  - page 'mine' ('Make it mine'): 0/15 correct, 0 wrong
  - page 'own' ('Own it today'): 0/15 correct, 15 wrong

## Loaded re-run, multi-page (2026-11-29, PARTIAL - 33 of 40 planned trials)

Protocol: one round of five trials per page per model under
self-generated CPU load (six busy-loop processes, the same load
recipe as the earlier single-page loaded runs). The run was
interrupted twice by build-VM restarts and was not restarted
after the second interruption; the numbers below are exactly
the trials that completed, no more.

- qwen3-base: 20/20 trials completed (all four pages x 5) -
  0 correct, 0 wrong, 20 no-picks.
- looptor-tuned: 13/20 trials completed ('Snag this deal' 5,
  'Claim yours' 5, 'Make it mine' 3; 'Own it today' not
  reached) - 0 correct, 0 wrong, 13 no-picks.
- Trial wall-times ran 151-190 s each (idle: 5-28 s). Under
  this load the majority-of-three calls mostly failed to agree
  inside their timeouts, so rung 5 degraded to its designed
  fallback - a safe no-pick - on every completed loaded trial.
  Zero wrong picks under load, but also zero correct picks: on
  a machine this loaded, rung 5 effectively abstains.

## Measurement history (kept, not overwritten)

- First measurement (2026-11-29, two-agreeing-calls rule, 30 s
  timeout, machine otherwise idle): 5/5 for both models in a single
  round of five, on the single 'Snag this deal' page.
- Independent re-run the same day under heavy parallel load (full
  pytest suite + trap pack running concurrently), two-agreeing-
  calls rule: qwen3-base 2/5, looptor-tuned 4/5. Every miss was a
  safe no-pick (timeouts at ~30 s or disagreement); zero wrong
  picks in 10 trials.
- The majority-of-three rule and 60 s timeout replaced the
  two-agreeing-calls rule - the two changes aimed at exactly those
  recorded miss modes. Wrong picks remain the failure that must
  never happen; a no-pick is the designed fallback.
- Single-page measurement with the majority-of-three rule
  (2026-11-29, idle machine): three rounds of five on the 'Snag
  this deal' page - 15/15 for both models, median 5/5, range 5-5.
  That figure is an idle-machine, single-page measurement; the
  multi-page measurement above supersedes it as the headline.
- Ultra-strict audit re-run (2026-11-29, majority-of-three rule,
  single page, machine under heavy parallel load): qwen3-base 3/5
  correct (2 no-picks, trials 65-174 s), looptor-tuned 4/5 correct
  (1 pick whose selector did not resolve within the harness's 2 s
  read timeout - not a wrong element). Zero wrong picks in 10
  trials, again.

## Why the very first measurement read 0/5

The first recorded measurement (same day, same page, same models)
scored 0/5 for every model: every call returned an empty answer.
Root cause, found by inspecting the raw model output: Qwen3 runs
in thinking mode by default, and under the JSON response grammar
its entire answer collapsed to an empty object (`'{\n\n\n}'`).
The provider now sends `think: false` for these calls and the
prompt spells out that the target starts the action on this
page's product (not navigation, not the final pay control).
