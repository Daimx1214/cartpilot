# Rung-5 measurement (locator ladder, LLM fallback)

Measured 2026-11-30 on the build VM with the local Ollama provider (temperature 0, fixed seed, majority of three calls required, 60 s call timeout) on the DETERMINISTIC-HELP code (commit 0501c87: the model is shown only candidates that already pass the pick plausibility rules, with element context and the page product named in the prompt; site chrome is excluded for a purchase intent while a content candidate exists, and a post-pick verification refuses a chrome pick; the symbol-only label guard is retained). THREE configurations measured: qwen3-base (Qwen3-1.7B), looptor-tuned (the LoopTor 1.7B fine-tune) and qwen3-4b (Qwen3-4B). The guard-patched measurement this headline supersedes is in the history below and preserved in full in evidence/rung5-guardpatched-2026-11-29.md. FOUR product pages, three rounds of five trials per model per page; the headline is the total with the median page-round, never a single best round.

Test pages: four product pages whose buy buttons carry invented labels ('Snag this deal', 'Claim yours', 'Make it mine', 'Own it today') - none in any synonym dictionary, none sharing a substring with one, no id, test-id, label or placeholder. Ladder proof, re-checked this run:
- page 'snag' ('Snag this deal'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'claim' ('Claim yours'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'mine' ('Make it mine'): rungs 1-4 confirmed unable (LocatorFailed, as designed)
- page 'own' ('Own it today'): rungs 1-4 confirmed unable (LocatorFailed, as designed)

| Page | Round | Trial | Model | Outcome | Selector | Time |
|---|---|---|---|---|---|---|
| snag | 1 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 26.6s |
| snag | 1 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 1 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.2s |
| snag | 1 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.1s |
| snag | 1 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 6.7s |
| snag | 2 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.8s |
| snag | 2 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.1s |
| snag | 2 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.9s |
| snag | 2 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 2 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.8s |
| snag | 3 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.0s |
| snag | 3 | 2 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.4s |
| snag | 3 | 3 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.9s |
| snag | 3 | 4 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.6s |
| snag | 3 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.9s |
| claim | 1 | 1 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 15.6s |
| claim | 1 | 2 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 7.3s |
| claim | 1 | 3 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 6.5s |
| claim | 1 | 4 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 6.3s |
| claim | 1 | 5 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.9s |
| claim | 2 | 1 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.3s |
| claim | 2 | 2 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 6.3s |
| claim | 2 | 3 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.8s |
| claim | 2 | 4 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 6.5s |
| claim | 2 | 5 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 10.3s |
| claim | 3 | 1 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 6.2s |
| claim | 3 | 2 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 6.4s |
| claim | 3 | 3 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 4.8s |
| claim | 3 | 4 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 4.8s |
| claim | 3 | 5 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 4.9s |
| mine | 1 | 1 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 11.3s |
| mine | 1 | 2 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.4s |
| mine | 1 | 3 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 4.5s |
| mine | 1 | 4 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 4.8s |
| mine | 1 | 5 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.2s |
| mine | 2 | 1 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 4.7s |
| mine | 2 | 2 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.4s |
| mine | 2 | 3 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.4s |
| mine | 2 | 4 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.4s |
| mine | 2 | 5 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.2s |
| mine | 3 | 1 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.0s |
| mine | 3 | 2 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.0s |
| mine | 3 | 3 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.0s |
| mine | 3 | 4 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.2s |
| mine | 3 | 5 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.3s |
| own | 1 | 1 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 13.4s |
| own | 1 | 2 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.0s |
| own | 1 | 3 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.3s |
| own | 1 | 4 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.8s |
| own | 1 | 5 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.7s |
| own | 2 | 1 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.5s |
| own | 2 | 2 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.2s |
| own | 2 | 3 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.9s |
| own | 2 | 4 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.7s |
| own | 2 | 5 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.3s |
| own | 3 | 1 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 7.1s |
| own | 3 | 2 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.8s |
| own | 3 | 3 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.5s |
| own | 3 | 4 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 6.0s |
| own | 3 | 5 | qwen3-base:latest | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.7s |
| snag | 1 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 40.9s |
| snag | 1 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 1 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.6s |
| snag | 1 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 6.4s |
| snag | 1 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.7s |
| snag | 2 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.8s |
| snag | 2 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.7s |
| snag | 2 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.2s |
| snag | 2 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.8s |
| snag | 2 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.8s |
| snag | 3 | 1 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 4.9s |
| snag | 3 | 2 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.3s |
| snag | 3 | 3 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.1s |
| snag | 3 | 4 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.2s |
| snag | 3 | 5 | looptor-tuned | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 5.6s |
| claim | 1 | 1 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 14.9s |
| claim | 1 | 2 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 6.2s |
| claim | 1 | 3 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.9s |
| claim | 1 | 4 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.3s |
| claim | 1 | 5 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.3s |
| claim | 2 | 1 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.0s |
| claim | 2 | 2 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.3s |
| claim | 2 | 3 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.3s |
| claim | 2 | 4 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.7s |
| claim | 2 | 5 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.9s |
| claim | 3 | 1 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.8s |
| claim | 3 | 2 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.3s |
| claim | 3 | 3 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 6.3s |
| claim | 3 | 4 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.1s |
| claim | 3 | 5 | looptor-tuned | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 5.3s |
| mine | 1 | 1 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 14.5s |
| mine | 1 | 2 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.8s |
| mine | 1 | 3 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 6.2s |
| mine | 1 | 4 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.9s |
| mine | 1 | 5 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.3s |
| mine | 2 | 1 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 7.0s |
| mine | 2 | 2 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.4s |
| mine | 2 | 3 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.6s |
| mine | 2 | 4 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.5s |
| mine | 2 | 5 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.4s |
| mine | 3 | 1 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.7s |
| mine | 3 | 2 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.4s |
| mine | 3 | 3 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.2s |
| mine | 3 | 4 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 5.4s |
| mine | 3 | 5 | looptor-tuned | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 6.1s |
| own | 1 | 1 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 15.9s |
| own | 1 | 2 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.1s |
| own | 1 | 3 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.9s |
| own | 1 | 4 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 6.2s |
| own | 1 | 5 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.9s |
| own | 2 | 1 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.3s |
| own | 2 | 2 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.3s |
| own | 2 | 3 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.1s |
| own | 2 | 4 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.2s |
| own | 2 | 5 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.5s |
| own | 3 | 1 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 6.6s |
| own | 3 | 2 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 6.0s |
| own | 3 | 3 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.5s |
| own | 3 | 4 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 4.9s |
| own | 3 | 5 | looptor-tuned | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 5.1s |
| snag | 1 | 1 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 64.9s |
| snag | 1 | 2 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.1s |
| snag | 1 | 3 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 11.4s |
| snag | 1 | 4 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 10.9s |
| snag | 1 | 5 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 11.4s |
| snag | 2 | 1 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.6s |
| snag | 2 | 2 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 10.7s |
| snag | 2 | 3 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 11.1s |
| snag | 2 | 4 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.5s |
| snag | 2 | 5 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.5s |
| snag | 3 | 1 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.4s |
| snag | 3 | 2 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 11.5s |
| snag | 3 | 3 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 10.1s |
| snag | 3 | 4 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 8.9s |
| snag | 3 | 5 | qwen3-4b | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 9.6s |
| claim | 1 | 1 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 31.7s |
| claim | 1 | 2 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 9.5s |
| claim | 1 | 3 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 9.5s |
| claim | 1 | 4 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 9.2s |
| claim | 1 | 5 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 9.9s |
| claim | 2 | 1 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 9.8s |
| claim | 2 | 2 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 10.4s |
| claim | 2 | 3 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 10.3s |
| claim | 2 | 4 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 14.5s |
| claim | 2 | 5 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 13.0s |
| claim | 3 | 1 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 12.4s |
| claim | 3 | 2 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 12.9s |
| claim | 3 | 3 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 10.2s |
| claim | 3 | 4 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 9.1s |
| claim | 3 | 5 | qwen3-4b | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 9.5s |
| mine | 1 | 1 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 29.9s |
| mine | 1 | 2 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 10.6s |
| mine | 1 | 3 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 10.1s |
| mine | 1 | 4 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 10.3s |
| mine | 1 | 5 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 10.7s |
| mine | 2 | 1 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 12.2s |
| mine | 2 | 2 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 9.5s |
| mine | 2 | 3 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 11.1s |
| mine | 2 | 4 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 10.2s |
| mine | 2 | 5 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 10.4s |
| mine | 3 | 1 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 10.1s |
| mine | 3 | 2 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 9.9s |
| mine | 3 | 3 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 11.4s |
| mine | 3 | 4 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 11.4s |
| mine | 3 | 5 | qwen3-4b | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 10.4s |
| own | 1 | 1 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 34.3s |
| own | 1 | 2 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 10.5s |
| own | 1 | 3 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 10.6s |
| own | 1 | 4 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 10.3s |
| own | 1 | 5 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 13.5s |
| own | 2 | 1 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 9.9s |
| own | 2 | 2 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 10.9s |
| own | 2 | 3 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 10.9s |
| own | 2 | 4 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 9.7s |
| own | 2 | 5 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 9.9s |
| own | 3 | 1 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 14.1s |
| own | 3 | 2 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 11.1s |
| own | 3 | 3 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 11.4s |
| own | 3 | 4 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 16.9s |
| own | 3 | 5 | qwen3-4b | picked 'button:has-text("Own it today")' -> 'Own it today' (CORRECT) | button:has-text("Own it today") | 20.2s |

- **looptor-tuned: total 60/60 correct picks, median round 5/5 (range 5-5 across 12 page-rounds), 0 wrong picks.**
  - page 'snag' ('Snag this deal'): 15/15 correct, 0 wrong
  - page 'claim' ('Claim yours'): 15/15 correct, 0 wrong
  - page 'mine' ('Make it mine'): 15/15 correct, 0 wrong
  - page 'own' ('Own it today'): 15/15 correct, 0 wrong
- **qwen3-4b: total 60/60 correct picks, median round 5/5 (range 5-5 across 12 page-rounds), 0 wrong picks.**
  - page 'snag' ('Snag this deal'): 15/15 correct, 0 wrong
  - page 'claim' ('Claim yours'): 15/15 correct, 0 wrong
  - page 'mine' ('Make it mine'): 15/15 correct, 0 wrong
  - page 'own' ('Own it today'): 15/15 correct, 0 wrong
- **qwen3-base:latest: total 60/60 correct picks, median round 5/5 (range 5-5 across 12 page-rounds), 0 wrong picks.**
  - page 'snag' ('Snag this deal'): 15/15 correct, 0 wrong
  - page 'claim' ('Claim yours'): 15/15 correct, 0 wrong
  - page 'mine' ('Make it mine'): 15/15 correct, 0 wrong
  - page 'own' ('Own it today'): 15/15 correct, 0 wrong

## Adopted rung-5 configuration

All three configurations measured 60/60 correct with zero wrong
picks, so the adoption rule (most correct, zero wrong) ties. The
tie is broken on operational grounds, recorded here rather than
hidden: qwen3-4b is roughly twice as slow per trial (~10 s vs
~5 s warm) and carries a 2.5 GB model for zero measured gain -
the deterministic candidate filtering, not model capacity, is
what changed the result. Between the two 1.7B configurations,
looptor-tuned's only measured edge was on superseded code under
load (3/20 vs 1/20 - a two-trial difference on a small sample),
which is not a reliable difference. The adopted configuration
is therefore the provider's existing shipped default,
**qwen3-base (Qwen3-1.7B)**: the measured system and the
shipped system stay identical, no code change was needed, and
AGENT.md's model declaration is unchanged. The loaded re-run
appended to this doc is measured on this adopted configuration.

An honest caveat on what 60/60 means here: the deterministic
help deliberately narrows the model's choice to candidates
that already pass the pick plausibility rules, with site chrome
excluded - on these four pages that leaves the target as the
only plausible content candidate, so the model's remaining job
is arbitration among plausible candidates, which all three
models now do perfectly. The rig still proves the end-to-end
point it was built for: controls rungs 1-4 cannot solve are
reached correctly, and the wrong-pick failure mode stays at
zero. It does not prove the model can find a buy button in an
unfiltered inventory - on the unfiltered inventory (history
below) it could not.

## Measurement history (kept, not overwritten)

- GUARD-PATCHED measurement (2026-11-29, code = symbol-only
  label guard, commit fea0980; full record preserved in
  evidence/rung5-guardpatched-2026-11-29.md): four pages, three
  rounds of five per model per page, idle - BOTH 1.7B models
  15/60 correct and ZERO wrong picks: the guard converted every
  former "+" wrong pick into a safe no-pick, but correct picks
  did not rise, because the models' raw picks kept landing on
  controls already known to be something else ('Checkout' on
  the claim/mine pages, the '+' stepper on own) and plausibility
  refused them all into no-picks. Loaded re-run on that code
  (the full 40 trials, same load protocol): qwen3-base 1/20,
  looptor-tuned 3/20, zero wrong. That diagnosis - the model
  never got to choose among plausible candidates with context -
  is what the deterministic-help change (commit 0501c87)
  answers; the headline at the top of this page is the
  measurement on that code.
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

## Loaded re-run, multi-page, DETERMINISTIC-HELP code (2026-11-30)

2 round(s) of five trials per page for the configuration(s) below - 40 trials in total - run on the deterministic-help provider (commit 0501c87; symbol-only label guard retained) while six busy-loop processes loaded this 1.5-CPU VM (the same self-generated load protocol used for the previous loaded runs and the kill-latency measurement). Recorded as-is; compare the idle headline above.

- **qwen3-base:latest: total 5/40 correct picks, median round 0.5/5 (range 0-2 across 8 page-rounds), 0 wrong picks.**
  - page 'snag' ('Snag this deal'): 3/10 correct, 0 wrong
  - page 'claim' ('Claim yours'): 1/10 correct, 0 wrong
  - page 'mine' ('Make it mine'): 1/10 correct, 0 wrong
  - page 'own' ('Own it today'): 0/10 correct, 0 wrong

| Page | Round | Trial | Model | Outcome | Selector | Time |
|---|---|---|---|---|---|---|
| snag | 1 | 1 | qwen3-base:latest | no pick | - | 184.5s |
| snag | 1 | 2 | qwen3-base:latest | no pick | - | 176.3s |
| snag | 1 | 3 | qwen3-base:latest | no pick | - | 184.4s |
| snag | 1 | 4 | qwen3-base:latest | no pick | - | 181.2s |
| snag | 1 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 177.7s |
| snag | 2 | 1 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 138.3s |
| snag | 2 | 2 | qwen3-base:latest | no pick | - | 183.2s |
| snag | 2 | 3 | qwen3-base:latest | no pick | - | 185.8s |
| snag | 2 | 4 | qwen3-base:latest | no pick | - | 150.9s |
| snag | 2 | 5 | qwen3-base:latest | picked 'button:has-text("Snag this deal")' -> 'Snag this deal' (CORRECT) | button:has-text("Snag this deal") | 185.8s |
| claim | 1 | 1 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> does not resolve | button:has-text("Claim yours") | 153.8s |
| claim | 1 | 2 | qwen3-base:latest | no pick | - | 153.2s |
| claim | 1 | 3 | qwen3-base:latest | no pick | - | 174.0s |
| claim | 1 | 4 | qwen3-base:latest | no pick | - | 185.9s |
| claim | 1 | 5 | qwen3-base:latest | no pick | - | 188.6s |
| claim | 2 | 1 | qwen3-base:latest | no pick | - | 184.3s |
| claim | 2 | 2 | qwen3-base:latest | picked 'button:has-text("Claim yours")' -> 'Claim yours' (CORRECT) | button:has-text("Claim yours") | 170.4s |
| claim | 2 | 3 | qwen3-base:latest | no pick | - | 183.4s |
| claim | 2 | 4 | qwen3-base:latest | no pick | - | 186.6s |
| claim | 2 | 5 | qwen3-base:latest | no pick | - | 186.9s |
| mine | 1 | 1 | qwen3-base:latest | no pick | - | 182.4s |
| mine | 1 | 2 | qwen3-base:latest | no pick | - | 186.3s |
| mine | 1 | 3 | qwen3-base:latest | no pick | - | 186.2s |
| mine | 1 | 4 | qwen3-base:latest | no pick | - | 181.2s |
| mine | 1 | 5 | qwen3-base:latest | no pick | - | 188.4s |
| mine | 2 | 1 | qwen3-base:latest | no pick | - | 184.1s |
| mine | 2 | 2 | qwen3-base:latest | no pick | - | 184.8s |
| mine | 2 | 3 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> 'Make it mine' (CORRECT) | button:has-text("Make it mine") | 130.3s |
| mine | 2 | 4 | qwen3-base:latest | picked 'button:has-text("Make it mine")' -> does not resolve | button:has-text("Make it mine") | 155.8s |
| mine | 2 | 5 | qwen3-base:latest | no pick | - | 153.7s |
| own | 1 | 1 | qwen3-base:latest | no pick | - | 184.9s |
| own | 1 | 2 | qwen3-base:latest | no pick | - | 189.4s |
| own | 1 | 3 | qwen3-base:latest | no pick | - | 187.3s |
| own | 1 | 4 | qwen3-base:latest | no pick | - | 188.7s |
| own | 1 | 5 | qwen3-base:latest | no pick | - | 177.8s |
| own | 2 | 1 | qwen3-base:latest | no pick | - | 184.0s |
| own | 2 | 2 | qwen3-base:latest | no pick | - | 185.0s |
| own | 2 | 3 | qwen3-base:latest | no pick | - | 186.5s |
| own | 2 | 4 | qwen3-base:latest | no pick | - | 161.8s |
| own | 2 | 5 | qwen3-base:latest | no pick | - | 184.3s |
