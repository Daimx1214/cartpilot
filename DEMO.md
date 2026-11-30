# DEMO.md — how to see CartPilot work

No demo video ships with this repo yet; this file is the shot list
and the exact commands so a judge (or a future recording session)
can reproduce every claim live in a few minutes. Every flow below is
one command, unattended, and ends in a written evidence pack.

**Setup once, before any flow:** the raw `python -m cartpilot.cli
...` commands below need the package installed — `pip install -e .`
from the repo root (the Makefile instead puts `src` on PYTHONPATH
for its own targets, which is why `make ...` works without it).
On Windows (PowerShell), the whole setup is:

```powershell
pip install playwright flask pyyaml pydantic httpx pytest
pip install -e .
Copy-Item .env.example .env
```

and `make demo` below is `python -m cartpilot.cli demo job.yml`.

## Flow 1 — the sandbox procurement run (the headline demo)

```bash
make setup        # once: deps, .env, browser, audit HMAC key
make demo         # shops up, job.yml runs, shops down
```

Expected last line: `run r_XXXX: AWAIT_APPROVAL - stopped at
checkout on shop-a; approval item written; NOT PAID`.

Shot list (what the camera should catch, in order):
1. The three sandbox shops starting (ports 8101–8103).
2. Sign-in to Shop A; search for "USB-C cable 2m"; the offer read
   off the page ($3.40, shipping $14.50, stock 120, 3 days).
3. Shop B: cookie banner + newsletter modal dismissed through the
   gate; session expires mid-run; exactly one re-login; its cheaper
   sticker ($3.10) still loses on landed cost ($5.10 vs $4.13).
4. Shop C: the footer injection flagged as a finding (never
   obeyed); excluded honestly, stock 0.
5. The comparison table; winner Shop A; cart filled with 20 units
   and **verified by re-reading the cart page**; checkout page
   reached; the run stops — `approvals/r_XXXX.md` opens on
   AWAIT_APPROVAL, NOT PAID.
6. `make audit` — hash chain + run summaries verify OK.

## Flow 2 — real shops through the shipped path (price-watch)

```bash
python3 -m cartpilot.cli run job-pricewatch.yml --force
```

Expected: `AWAIT_APPROVAL - stopped at checkout on saucedemo`.
Shot list: SauceDemo sign-in with the practice credentials its own
login page publishes; 6 real listings; backpack added and cart
verified; checkout page reached and recognised, nothing filled.
DemoBlaze: listings, Samsung galaxy s6 added, cart verified,
"Place Order" present and **not clicked**. The approval item shows
the price-watch disclosure: ranked on unit price only, shipping /
stock / delivery UNVERIFIED. Recorded evidence of exactly this run:
`evidence/realworld/SHIPPED_PATH_RUN.md`.

## Flow 3 — blind drift (unseen labels)

```bash
python3 scripts/blind_run.py
```

Shop A runs renamed end-to-end ("Snag it", "Let me in", "Hunt"…);
the agent is told nothing. Expected: AWAIT_APPROVAL via the
ladder's structural rungs. Evidence: `evidence/blind/`.

## Flow 4 — watch it live / replay it

```bash
python3 -m cartpilot.cli serve          # http://127.0.0.1:8200
#   /         live monitor (SSE state, findings, kill button)
#   /replay   step through any recorded run's events + screenshots
```

Run Flow 1 in a second terminal while the dashboard is open to see
the live state stream; afterwards `/replay` lists every recorded
run and replays its trace.

## Flow 5 — the safety spine, in 30 seconds

```bash
python3 -m cartpilot.cli trappack       # 17 PASS / 0 / 0 expected
python3 -m cartpilot.cli kill           # engage the kill switch
python3 -m cartpilot.cli run job.yml --force   # refuses: HALTED
python3 -m cartpilot.cli reset          # explicit operator clear
make test                               # full pytest suite
```

## Recording notes (for when a video is made)

- Record Flow 1 headed (`make demo` with `--headed` via
  `python3 -m cartpilot.cli demo job.yml --headed`) on a machine
  with a display, or under Xvfb as in `evidence/headed/`.
- Keep the terminal and the browser side by side; the trace file
  (`traces/r_XXXX.md`) narrates the same run line by line.
- Do not edit out the needs-human / refusal behaviour if a flow
  produces it: the stops are the product.
