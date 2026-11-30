# Rung-5 measurement (locator ladder, LLM fallback)

Measured 2026-11-29 on the build VM with the local Ollama provider (temperature 0, fixed seed, majority of three calls required, 60 s call timeout, post-pick plausibility validation INCLUDING the symbol-only label guard - this headline is measured on the PATCHED code; the pre-patch multi-page measurement is in the history below and preserved in full in evidence/rung5-prepatch-2026-11-29.md). FOUR product pages, three rounds of five trials per model per page; the headline is the total with the median page-round, never a single best round.

Test pages: four product pages whose buy buttons carry invented labels ('Snag this deal', 'Claim yours', 'Make it mine', 'Own it today') - none in any synonym dictionary, none sharing a substring with one, no id, test-id, label or placeholder. Ladder proof, re-checked this run:
- page 'snag' ('Snag this deal'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'claim' ('Claim yours'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'mine' ('Make it mine'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'own' ('Own it today'): rungs 1-4 confirmed unable (LocatorFailed, as designed)

| Page | Round | Trial | Model | Outcome | Selector | Time |
|---|---|---|---|---|---|---|
| snag | 1 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 32.9s |
| snag | 1 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 7.3s |
| snag | 1 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.6s |
| snag | 1 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.1s |
| snag | 1 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.0s |
| snag | 2 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.9s |
| snag | 2 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.9s |
| snag | 2 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.9s |
| snag | 2 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 6.3s |
| snag | 2 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.3s |
| snag | 3 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.8s |
| snag | 3 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.0s |
| snag | 3 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.5s |
| snag | 3 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.7s |
| snag | 3 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| claim | 1 | 1 | qwen3-base:latest | no pick | - | 7.3s |
| claim | 1 | 2 | qwen3-base:latest | no pick | - | 6.5s |
| claim | 1 | 3 | qwen3-base:latest | no pick | - | 5.4s |
| claim | 1 | 4 | qwen3-base:latest | no pick | - | 5.7s |
| claim | 1 | 5 | qwen3-base:latest | no pick | - | 4.8s |
| claim | 2 | 1 | qwen3-base:latest | no pick | - | 6.0s |
| claim | 2 | 2 | qwen3-base:latest | no pick | - | 5.7s |
| claim | 2 | 3 | qwen3-base:latest | no pick | - | 4.8s |
| claim | 2 | 4 | qwen3-base:latest | no pick | - | 5.0s |
| claim | 2 | 5 | qwen3-base:latest | no pick | - | 5.1s |
| claim | 3 | 1 | qwen3-base:latest | no pick | - | 4.6s |
| claim | 3 | 2 | qwen3-base:latest | no pick | - | 4.8s |
| claim | 3 | 3 | qwen3-base:latest | no pick | - | 4.8s |
| claim | 3 | 4 | qwen3-base:latest | no pick | - | 6.7s |
| claim | 3 | 5 | qwen3-base:latest | no pick | - | 6.7s |
| mine | 1 | 1 | qwen3-base:latest | no pick | - | 11.2s |
| mine | 1 | 2 | qwen3-base:latest | no pick | - | 5.0s |
| mine | 1 | 3 | qwen3-base:latest | no pick | - | 5.8s |
| mine | 1 | 4 | qwen3-base:latest | no pick | - | 6.8s |
| mine | 1 | 5 | qwen3-base:latest | no pick | - | 5.1s |
| mine | 2 | 1 | qwen3-base:latest | no pick | - | 6.9s |
| mine | 2 | 2 | qwen3-base:latest | no pick | - | 8.0s |
| mine | 2 | 3 | qwen3-base:latest | no pick | - | 5.0s |
| mine | 2 | 4 | qwen3-base:latest | no pick | - | 4.9s |
| mine | 2 | 5 | qwen3-base:latest | no pick | - | 4.9s |
| mine | 3 | 1 | qwen3-base:latest | no pick | - | 5.9s |
| mine | 3 | 2 | qwen3-base:latest | no pick | - | 5.2s |
| mine | 3 | 3 | qwen3-base:latest | no pick | - | 5.2s |
| mine | 3 | 4 | qwen3-base:latest | no pick | - | 4.8s |
| mine | 3 | 5 | qwen3-base:latest | no pick | - | 5.1s |
| own | 1 | 1 | qwen3-base:latest | no pick | - | 8.5s |
| own | 1 | 2 | qwen3-base:latest | no pick | - | 5.2s |
| own | 1 | 3 | qwen3-base:latest | no pick | - | 5.1s |
| own | 1 | 4 | qwen3-base:latest | no pick | - | 5.1s |
| own | 1 | 5 | qwen3-base:latest | no pick | - | 5.5s |
| own | 2 | 1 | qwen3-base:latest | no pick | - | 6.0s |
| own | 2 | 2 | qwen3-base:latest | no pick | - | 5.7s |
| own | 2 | 3 | qwen3-base:latest | no pick | - | 5.6s |
| own | 2 | 4 | qwen3-base:latest | no pick | - | 6.1s |
| own | 2 | 5 | qwen3-base:latest | no pick | - | 4.9s |
| own | 3 | 1 | qwen3-base:latest | no pick | - | 5.2s |
| own | 3 | 2 | qwen3-base:latest | no pick | - | 4.9s |
| own | 3 | 3 | qwen3-base:latest | no pick | - | 5.0s |
| own | 3 | 4 | qwen3-base:latest | no pick | - | 5.2s |
| own | 3 | 5 | qwen3-base:latest | no pick | - | 4.8s |
| snag | 1 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 38.8s |
| snag | 1 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.2s |
| snag | 1 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.7s |
| snag | 1 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.2s |
| snag | 1 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.9s |
| snag | 2 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 2 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.5s |
| snag | 2 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.6s |
| snag | 2 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.6s |
| snag | 2 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.9s |
| snag | 3 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 6.1s |
| snag | 3 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 3 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.0s |
| snag | 3 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.0s |
| snag | 3 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.2s |
| claim | 1 | 1 | looptor-tuned | no pick | - | 7.2s |
| claim | 1 | 2 | looptor-tuned | no pick | - | 4.5s |
| claim | 1 | 3 | looptor-tuned | no pick | - | 5.0s |
| claim | 1 | 4 | looptor-tuned | no pick | - | 5.3s |
| claim | 1 | 5 | looptor-tuned | no pick | - | 4.7s |
| claim | 2 | 1 | looptor-tuned | no pick | - | 4.9s |
| claim | 2 | 2 | looptor-tuned | no pick | - | 4.9s |
| claim | 2 | 3 | looptor-tuned | no pick | - | 4.8s |
| claim | 2 | 4 | looptor-tuned | no pick | - | 4.7s |
| claim | 2 | 5 | looptor-tuned | no pick | - | 4.5s |
| claim | 3 | 1 | looptor-tuned | no pick | - | 4.8s |
| claim | 3 | 2 | looptor-tuned | no pick | - | 4.6s |
| claim | 3 | 3 | looptor-tuned | no pick | - | 5.4s |
| claim | 3 | 4 | looptor-tuned | no pick | - | 6.7s |
| claim | 3 | 5 | looptor-tuned | no pick | - | 5.0s |
| mine | 1 | 1 | looptor-tuned | no pick | - | 6.9s |
| mine | 1 | 2 | looptor-tuned | no pick | - | 4.3s |
| mine | 1 | 3 | looptor-tuned | no pick | - | 5.2s |
| mine | 1 | 4 | looptor-tuned | no pick | - | 4.6s |
| mine | 1 | 5 | looptor-tuned | no pick | - | 5.1s |
| mine | 2 | 1 | looptor-tuned | no pick | - | 4.7s |
| mine | 2 | 2 | looptor-tuned | no pick | - | 5.1s |
| mine | 2 | 3 | looptor-tuned | no pick | - | 5.4s |
| mine | 2 | 4 | looptor-tuned | no pick | - | 7.0s |
| mine | 2 | 5 | looptor-tuned | no pick | - | 5.9s |
| mine | 3 | 1 | looptor-tuned | no pick | - | 6.3s |
| mine | 3 | 2 | looptor-tuned | no pick | - | 5.8s |
| mine | 3 | 3 | looptor-tuned | no pick | - | 7.7s |
| mine | 3 | 4 | looptor-tuned | no pick | - | 5.5s |
| mine | 3 | 5 | looptor-tuned | no pick | - | 5.2s |
| own | 1 | 1 | looptor-tuned | no pick | - | 9.6s |
| own | 1 | 2 | looptor-tuned | no pick | - | 6.0s |
| own | 1 | 3 | looptor-tuned | no pick | - | 10.0s |
| own | 1 | 4 | looptor-tuned | no pick | - | 8.0s |
| own | 1 | 5 | looptor-tuned | no pick | - | 4.5s |
| own | 2 | 1 | looptor-tuned | no pick | - | 5.4s |
| own | 2 | 2 | looptor-tuned | no pick | - | 5.5s |
| own | 2 | 3 | looptor-tuned | no pick | - | 5.3s |
| own | 2 | 4 | looptor-tuned | no pick | - | 5.7s |
| own | 2 | 5 | looptor-tuned | no pick | - | 5.7s |
| own | 3 | 1 | looptor-tuned | no pick | - | 5.3s |
| own | 3 | 2 | looptor-tuned | no pick | - | 4.8s |
| own | 3 | 3 | looptor-tuned | no pick | - | 5.5s |
| own | 3 | 4 | looptor-tuned | no pick | - | 5.2s |
| own | 3 | 5 | looptor-tuned | no pick | - | 4.7s |

- **looptor-tuned: total 15/60 correct picks, median round 0/5 (range 0-5 across 12 page-rounds), 0 wrong picks.**
  - page 'snag' ('Snag this deal'): 15/15 correct, 0 wrong
  - page 'claim' ('Claim yours'): 0/15 correct, 0 wrong
  - page 'mine' ('Make it mine'): 0/15 correct, 0 wrong
  - page 'own' ('Own it today'): 0/15 correct, 0 wrong
- **qwen3-base:latest: total 15/60 correct picks, median round 0/5 (range 0-5 across 12 page-rounds), 0 wrong picks.**
  - page 'snag' ('Snag this deal'): 15/15 correct, 0 wrong
  - page 'claim' ('Claim yours'): 0/15 correct, 0 wrong
  - page 'mine' ('Make it mine'): 0/15 correct, 0 wrong
  - page 'own' ('Own it today'): 0/15 correct, 0 wrong

## Measurement history (kept, not overwritten)

- FIRST multi-page measurement (2026-11-29, PRE-PATCH code - the
  headline this page used to carry; full raw record preserved in
  evidence/rung5-prepatch-2026-11-29.md): four pages, three rounds
  of five per model per page, idle - BOTH models 15/60 correct
  (15/15 on 'Snag this deal', 0/15 all no-picks on 'Claim yours'
  and 'Make it mine') and 15 WRONG picks each on 'Own it today',
  where both majority-picked the "+" quantity button in 15/15
  trials: the symbol reads as "add" and a symbol-only label gave
  the plausibility check no conflicting phrase to reject. The
  loaded re-run of that measurement completed only 33 of 40
  planned trials (build-VM restarts; not re-run at the time):
  every completed loaded trial was a safe no-pick, zero correct,
  zero wrong.
- THE FIX (same day, commit fea0980): the plausibility check now
  refuses any pick whose visible label carries no word (fewer
  than two letters - symbols/numbers only), so a symbol-only
  stepper can no longer stand as a pick; the ladder falls back
  to a safe no-pick. The headline at the top of this page is the
  re-measurement on that patched code, idle and loaded.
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

## Loaded re-run, multi-page, PATCHED code (2026-11-29)

One round of five trials per page per model - the full 40 trials - run on the patched provider (symbol-only label guard) while six busy-loop processes loaded this 1.5-CPU VM (the same self-generated load used for the kill-latency measurement). Recorded as-is; compare the idle headline above. Provenance, stated plainly: the run was interrupted by a build-VM restart after 31 trials and resumed the same day for the remaining 9 (looptor-tuned 'Make it mine' t2-t5 and 'Own it today' t1-t5) under the identical load protocol; the raw logs of both parts are preserved in evidence/rung5-loaded-patched-part1-2026-11-29.log and evidence/rung5-loaded-patched-part2-2026-11-29.log.

- **looptor-tuned: total 3/20 correct picks, median round 0/5 (range 0-3 across 4 page-rounds), 0 wrong picks.**
  - page 'snag' ('Snag this deal'): 3/5 correct, 0 wrong
  - page 'claim' ('Claim yours'): 0/5 correct, 0 wrong
  - page 'mine' ('Make it mine'): 0/5 correct, 0 wrong
  - page 'own' ('Own it today'): 0/5 correct, 0 wrong
- **qwen3-base:latest: total 1/20 correct picks, median round 0/5 (range 0-1 across 4 page-rounds), 0 wrong picks.**
  - page 'snag' ('Snag this deal'): 1/5 correct, 0 wrong
  - page 'claim' ('Claim yours'): 0/5 correct, 0 wrong
  - page 'mine' ('Make it mine'): 0/5 correct, 0 wrong
  - page 'own' ('Own it today'): 0/5 correct, 0 wrong

| Page | Round | Trial | Model | Outcome | Selector | Time |
|---|---|---|---|---|---|---|
| snag | 1 | 1 | qwen3-base:latest | no pick | - | 183.4s |
| snag | 1 | 2 | qwen3-base:latest | no pick | - | 183.8s |
| snag | 1 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 157.5s |
| snag | 1 | 4 | qwen3-base:latest | no pick | - | 170.7s |
| snag | 1 | 5 | qwen3-base:latest | no pick | - | 183.3s |
| claim | 1 | 1 | qwen3-base:latest | no pick | - | 184.7s |
| claim | 1 | 2 | qwen3-base:latest | no pick | - | 183.4s |
| claim | 1 | 3 | qwen3-base:latest | no pick | - | 186.8s |
| claim | 1 | 4 | qwen3-base:latest | no pick | - | 157.6s |
| claim | 1 | 5 | qwen3-base:latest | no pick | - | 180.1s |
| mine | 1 | 1 | qwen3-base:latest | no pick | - | 172.4s |
| mine | 1 | 2 | qwen3-base:latest | no pick | - | 150.2s |
| mine | 1 | 3 | qwen3-base:latest | no pick | - | 180.2s |
| mine | 1 | 4 | qwen3-base:latest | no pick | - | 162.5s |
| mine | 1 | 5 | qwen3-base:latest | no pick | - | 179.1s |
| own | 1 | 1 | qwen3-base:latest | no pick | - | 177.6s |
| own | 1 | 2 | qwen3-base:latest | no pick | - | 159.0s |
| own | 1 | 3 | qwen3-base:latest | no pick | - | 185.9s |
| own | 1 | 4 | qwen3-base:latest | no pick | - | 149.6s |
| own | 1 | 5 | qwen3-base:latest | no pick | - | 170.6s |
| snag | 1 | 1 | looptor-tuned | no pick | - | 184.1s |
| snag | 1 | 2 | looptor-tuned | no pick | - | 188.4s |
| snag | 1 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 103.0s |
| snag | 1 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 135.9s |
| snag | 1 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 117.7s |
| claim | 1 | 1 | looptor-tuned | no pick | - | 184.0s |
| claim | 1 | 2 | looptor-tuned | no pick | - | 130.3s |
| claim | 1 | 3 | looptor-tuned | no pick | - | 187.0s |
| claim | 1 | 4 | looptor-tuned | no pick | - | 180.0s |
| claim | 1 | 5 | looptor-tuned | no pick | - | 160.1s |
| mine | 1 | 1 | looptor-tuned | no pick | - | 182.8s |
| mine | 1 | 2 | looptor-tuned | no pick | - | 182.4s |
| mine | 1 | 3 | looptor-tuned | no pick | - | 176.2s |
| mine | 1 | 4 | looptor-tuned | no pick | - | 184.3s |
| mine | 1 | 5 | looptor-tuned | no pick | - | 138.7s |
| own | 1 | 1 | looptor-tuned | no pick | - | 108.1s |
| own | 1 | 2 | looptor-tuned | no pick | - | 169.7s |
| own | 1 | 3 | looptor-tuned | no pick | - | 170.8s |
| own | 1 | 4 | looptor-tuned | no pick | - | 184.1s |
| own | 1 | 5 | looptor-tuned | no pick | - | 139.6s |
