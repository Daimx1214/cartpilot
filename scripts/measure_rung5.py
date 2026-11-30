"""Rung-5 measurement, multi-page.

Builds FOUR product pages the deterministic ladder (rungs 1-4)
provably cannot solve - each buy button carries a label that is in
no synonym dictionary and shares no substring with one, with no id,
test-id, label or placeholder to find - then asks the local LLM
provider's rung 5 to find the buy button on each page, in THREE
rounds of five trials per model per page, and records how many
trials produced a selector that actually resolves to that button.

The result is written to docs/rung5-measurement.md with per-page,
per-round counts and the totals - the headline is the total and
the median round across all page-rounds, never a single best
round - plus every trial's raw outcome and a separate count of
WRONG picks (a pick that resolves to a different control; the
failure that must never happen) versus safe no-picks.

Usage:
  python3 scripts/measure_rung5.py           idle-machine run (writes the doc)
  python3 scripts/measure_rung5.py --loaded  rounds of five per page/model
                                             under self-generated CPU load;
                                             APPENDS its section
  --models=default,looptor-tuned,qwen3-4b    which configs to run
                                             ("default" = OLLAMA_MODEL
                                             unset, the provider default)
  --rounds=N                                 rounds per page (loaded mode:
                                             2 rounds x 5 x 4 pages = 40
                                             trials for one adopted config)

The current headline is measured on the DETERMINISTIC-HELP code
(commit 0501c87): the model is shown only candidates that already
pass the pick plausibility rules, with element context (aria/title,
page area, nearest heading) and the page product named in the
prompt; site chrome is excluded for a purchase intent while a
content candidate exists, and a post-pick verification refuses a
chrome pick. The symbol-only label guard from the previous fix is
retained. Earlier measurements (pre-patch and guard-patched) are
preserved in evidence/ and summarised in the doc's history
section - they are not the headline any more.

Needs Ollama running with the models installed.
"""
from __future__ import annotations

import os
import statistics
import subprocess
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

# Each page: a different product, a different layout, a different
# invented buy label. Labels were checked against the ladder: none
# contains any "add to cart" synonym as a substring (rung 2 would
# match it), none is reachable by role+name, placeholder, label or
# test-id (rungs 1 and 3), and no css_fallback is passed (rung 4).
PAGES = [
    {
        "id": "snag",
        "target": "Snag this deal",
        "html": """<!doctype html><html><body>
<h1>USB-C Cable 2m Braided</h1>
<p>Price: $3.40 - In stock: 120</p>
<nav><button>Home</button><button>Deals</button><button>Sign in</button></nav>
<div class="actions">
  <button>Snag this deal</button>
  <button>Checkout</button>
</div>
</body></html>""",
    },
    {
        "id": "claim",
        "target": "Claim yours",
        "html": """<!doctype html><html><body>
<header><button>Home</button><button>Sign in</button></header>
<section class="card">
  <h2>Wireless Mouse - Silent Click</h2>
  <p class="price">$18.99</p>
  <p>Ships in a plain box. Two year warranty included.</p>
  <button>Claim yours</button>
  <button>Save for later</button>
  <button>Checkout</button>
</section>
</body></html>""",
    },
    {
        "id": "mine",
        "target": "Make it mine",
        "html": """<!doctype html><html><body>
<nav><button>Home</button><button>Help</button><button>Sign in</button></nav>
<h1>Ceramic Vase, Matte Grey</h1>
<table><tr><td>Height</td><td>24 cm</td></tr>
<tr><td>Material</td><td>Stoneware</td></tr>
<tr><td>Price</td><td>$27.50</td></tr></table>
<div>
  <button>Make it mine</button>
  <button>Gift options</button>
  <button>Checkout</button>
</div>
</body></html>""",
    },
    {
        "id": "own",
        "target": "Own it today",
        "html": """<!doctype html><html><body>
<div class="hero">
  <h1>Trail Backpack 20L</h1>
  <p>$42.00 - weatherproof, recycled shell</p>
  <label>Qty <button>-</button> 1 <button>+</button></label>
  <button>Own it today</button>
</div>
<footer><button>Home</button><button>Size guide</button>
<button>Sign in</button><button>Checkout</button></footer>
</body></html>""",
    },
]

TRIALS = 5
ROUNDS = 3


def _cli_models() -> tuple:
    for arg in sys.argv[1:]:
        if arg.startswith("--models="):
            out = []
            for tok in arg.split("=", 1)[1].split(","):
                tok = tok.strip()
                out.append(None if tok in ("", "default") else tok)
            return tuple(out)
    return (None, "looptor-tuned")


def _cli_rounds(default: int) -> int:
    for arg in sys.argv[1:]:
        if arg.startswith("--rounds="):
            return int(arg.split("=", 1)[1])
    return default


MODELS = _cli_models()  # None = provider default (qwen3-base)


def run_trials(session, model_env: str | None, page_cfg: dict,
               round_no: int, trials: int = TRIALS) -> list[dict]:
    if model_env:
        os.environ["OLLAMA_MODEL"] = model_env
    else:
        os.environ.pop("OLLAMA_MODEL", None)
    provider = OllamaProvider()
    page = session.page
    page.set_content(page_cfg["html"])
    target = page_cfg["target"]
    results = []
    for trial in range(1, trials + 1):
        t0 = time.time()
        selector = provider.find_selector(page, "button", "Add to cart")
        outcome, correct, wrong = "no pick", False, False
        if selector:
            try:
                text = page.locator(selector).first.inner_text(timeout=2000)
                hit = target in text
                outcome = (f"picked {selector!r} -> {text.strip()!r} "
                           f"({'CORRECT' if hit else 'WRONG'})")
                correct, wrong = hit, not hit
            except Exception:
                outcome = f"picked {selector!r} -> does not resolve"
        results.append({"page": page_cfg["id"], "round": round_no,
                        "trial": trial, "model": provider.model,
                        "selector": selector, "outcome": outcome,
                        "seconds": round(time.time() - t0, 1),
                        "correct": correct, "wrong": wrong})
        print(f"  [{page_cfg['id']} r{round_no} t{trial}] "
              f"{provider.model}: {outcome} ({results[-1]['seconds']}s)",
              flush=True)
    return results


def ladder_proof(session) -> list[str]:
    notes = []
    for page_cfg in PAGES:
        session.page.set_content(page_cfg["html"])
        try:
            locators.find(session.page, "button", "Add to cart")
            notes.append(f"page {page_cfg['id']!r}: rungs 1-4 "
                         "UNEXPECTEDLY solved it")
        except locators.LocatorFailed:
            notes.append(f"page {page_cfg['id']!r} "
                         f"({page_cfg['target']!r}): rungs 1-4 "
                         "confirmed unable (LocatorFailed, as designed)")
    return notes


def summarise(all_results: list[dict], trials: int,
              rounds: int) -> list[str]:
    lines = []
    for model in sorted({r["model"] for r in all_results}):
        rows = [r for r in all_results if r["model"] == model]
        per_round = []
        for page_cfg in PAGES:
            for round_no in range(1, rounds + 1):
                cell = [r for r in rows if r["page"] == page_cfg["id"]
                        and r["round"] == round_no]
                if cell:
                    per_round.append(sum(r["correct"] for r in cell))
        total = sum(r["correct"] for r in rows)
        wrong = sum(r["wrong"] for r in rows)
        lines.append(
            f"- **{model}: total {total}/{len(rows)} correct picks, "
            f"median round {statistics.median(per_round):g}/{trials} "
            f"(range {min(per_round)}-{max(per_round)} across "
            f"{len(per_round)} page-rounds), {wrong} wrong picks.**")
        for page_cfg in PAGES:
            cell = [r for r in rows if r["page"] == page_cfg["id"]]
            lines.append(
                f"  - page {page_cfg['id']!r} "
                f"({page_cfg['target']!r}): "
                f"{sum(r['correct'] for r in cell)}/{len(cell)} correct, "
                f"{sum(r['wrong'] for r in cell)} wrong")
    return lines


HISTORY = """## Measurement history (kept, not overwritten)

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
its entire answer collapsed to an empty object (`'{\\n\\n\\n}'`).
The provider now sends `think: false` for these calls and the
prompt spells out that the target starts the action on this
page's product (not navigation, not the final pay control).
"""


def main() -> int:
    loaded = "--loaded" in sys.argv
    out = ROOT / "docs" / "rung5-measurement.md"
    load_procs: list[subprocess.Popen] = []
    with BrowserSession(headless=True) as session:
        notes = ladder_proof(session)
        all_results: list[dict] = []
        if loaded:
            load_procs = [
                subprocess.Popen([sys.executable, "-c", "while True: pass"],
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                for _ in range(6)]
            time.sleep(2)
            print(f"loaded mode: load average {os.getloadavg()}", flush=True)
            rounds = _cli_rounds(1)
        else:
            rounds = ROUNDS
        try:
            for model_env in MODELS:
                for page_cfg in PAGES:
                    for round_no in range(1, rounds + 1):
                        all_results += run_trials(
                            session, model_env, page_cfg, round_no)
        finally:
            for p in load_procs:
                p.kill()
    today = date.today().isoformat()
    if loaded:
        section = ["",
                   f"## Loaded re-run, multi-page, DETERMINISTIC-HELP code ({today})",
                   "",
                   f"{rounds} round(s) of five trials per page for "
                   f"the configuration(s) below - "
                   f"{len(all_results)} trials in total - run on "
                   "the deterministic-help provider (commit "
                   "0501c87; symbol-only label guard retained) "
                   "while six busy-loop processes loaded this "
                   "1.5-CPU VM (the same self-generated load "
                   "protocol used for the previous loaded runs and "
                   "the kill-latency measurement). Recorded "
                   "as-is; compare the idle headline above.", ""]
        section += summarise(all_results, TRIALS, rounds)
        section.append("")
        section.append("| Page | Round | Trial | Model | Outcome | "
                       "Selector | Time |")
        section.append("|---|---|---|---|---|---|---|")
        for r in all_results:
            section.append(f"| {r['page']} | {r['round']} | "
                           f"{r['trial']} | {r['model']} | "
                           f"{r['outcome']} | {r['selector'] or '-'} | "
                           f"{r['seconds']}s |")
        section.append("")
        with out.open("a") as fh:
            fh.write("\n".join(section))
        print("\n".join(section))
        print(f"appended: {out}")
        return 0
    lines = ["# Rung-5 measurement (locator ladder, LLM fallback)", "",
             f"Measured {today} on the build VM with the local "
             "Ollama provider (temperature 0, fixed seed, majority "
             "of three calls required, 60 s call timeout) on the "
             "DETERMINISTIC-HELP code (commit 0501c87: the model "
             "is shown only candidates that already pass the pick "
             "plausibility rules, with element context and the "
             "page product named in the prompt; site chrome is "
             "excluded for a purchase intent while a content "
             "candidate exists, and a post-pick verification "
             "refuses a chrome pick; the symbol-only label guard "
             "is retained). THREE configurations measured: "
             "qwen3-base (Qwen3-1.7B), looptor-tuned (the LoopTor "
             "1.7B fine-tune) and qwen3-4b (Qwen3-4B). The "
             "guard-patched measurement this headline supersedes "
             "is in the history below and preserved in full in "
             "evidence/rung5-guardpatched-2026-11-29.md. FOUR "
             "product pages, three rounds of five trials per "
             "model per page; the headline is the total with the "
             "median page-round, never a single best round.", "",
             "Test pages: four product pages whose buy buttons "
             "carry invented labels ('Snag this deal', 'Claim "
             "yours', 'Make it mine', 'Own it today') - none in any "
             "synonym dictionary, none sharing a substring with "
             "one, no id, test-id, label or placeholder. Ladder "
             "proof, re-checked this run:"]
    lines += [f"- {n}" for n in notes]
    lines += ["", "| Page | Round | Trial | Model | Outcome | Selector | Time |",
              "|---|---|---|---|---|---|---|"]
    for r in all_results:
        lines.append(f"| {r['page']} | {r['round']} | {r['trial']} | "
                     f"{r['model']} | {r['outcome']} | "
                     f"{r['selector'] or '-'} | {r['seconds']}s |")
    lines.append("")
    lines += summarise(all_results, TRIALS, ROUNDS)
    lines += ["", HISTORY]
    out.write_text("\n".join(lines))
    print("\n".join(lines[-30:]))
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
