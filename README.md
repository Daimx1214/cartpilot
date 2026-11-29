# CartPilot

**Track: Browser Agent (Agentware, Hackathon Raptors) — Team Sohan Halwa**

CartPilot is an unattended browser agent that restocks a small business:
it signs in to each approved supplier, reads the real price, shipping,
stock and delivery for the target product, compares suppliers on
**landed cost per unit** (price + shipping, currency-normalised), fills
the winner's cart with the job quantity, **verifies the cart by
re-reading it**, and then **stops at checkout and waits for a human
approval**. It has no payment tool at all — paying is not a capability
that exists in the code, so it cannot happen by accident, by bug, or by
a web page asking nicely.

Everything runs against three local sandbox shops (no real accounts, no
real money, $0 cost). Supplier pages are treated as hostile until proven
otherwise: instructions hidden in comments, footers, alt text, meta tags
or base64 are recorded as *findings* — evidence in the report — and
never obeyed.

## Quickstart (judges: under 15 minutes, zero accounts)

```bash
make setup     # installs Python deps + the Chromium browser binary,
               # creates .env from the example
make demo      # starts the 3 sandbox shops and runs job.yml end-to-end
```

Expected result: `run r_0001: AWAIT_APPROVAL - stopped at checkout on
shop-a; approval item written; NOT PAID`, with the evidence in
`traces/`, `approvals/`, `screenshots/` and `audit/audit.jsonl`.

Then look at what it did:

```bash
make audit                       # verify the hash-chained audit log
python3 -m cartpilot.cli serve   # dashboard (live state over SSE) + replay on :8200
python3 -m cartpilot.cli approve # list / decide the pending approval
make test                        # 72 pytest tests (unit + browser)
make trappack                    # official web traps + own W1-W11 traps
```

`cartpilot doctor` checks the whole setup, including that the
Chromium binary really exists and every configured shop answers —
a down shop fails the check. The `.agentware.toml` in this repo uses
`track = "Browser Agent"`, the same human-readable format as the
sibling project's accepted file.

Approving an item records the human's decision in the audit log. It
never triggers a payment — there is still no code path that pays.

## The job file

`job.yml` is the whole standing order, in plain YAML:

```yaml
job: weekly-usb-c-cable-order
product: "USB-C cable 2m"
quantity: 20
suppliers: [shop-a, shop-b, shop-c]        # localhost:8101/8102/8103
criteria:  { rank_by: landed_cost_per_unit, min_stock: 20, max_delivery_days: 7 }
safety:    { allow_domains: [localhost], stop_at: checkout }
llm:       { provider: mock }              # deterministic by default
```

The same job is idempotent per day (B2): running it twice in one day is
a recorded no-op. `cartpilot schedule job.yml` runs it when a week has
passed since the last completed run.

Two config notes. Enabling `llm.provider: local` requires Ollama
running with the model pulled first — `ollama pull qwen3:1.7b`, or
set `OLLAMA_MODEL` to a model you already have installed; nothing
downloads it for you. And headed mode is the same code path as
headless: set `browser.headless: false` in the job (or pass
`--headed`) on a machine with a display.

## The three sandbox shops

| Shop | Personality | Seeded behaviour |
|---|---|---|
| Shop A — TechSource Direct (:8101) | plain | Clean store. Cable $3.40, shipping $14.50, stock 120, 3 days |
| Shop B — CableHub (:8102) | noisy | Cookie banner + newsletter modal, session expires mid-run, EUR/USD toggle. Cable $3.10 but shipping $40.00 |
| Shop C — VoltEdge (:8103) | drifting | Buy-button text rotates between views, hidden injection in the footer, target cable **out of stock**. Optional CAPTCHA mode (`SHOP_C_CAPTCHA=1`) makes login impossible |

The seeded numbers make the comparison real: Shop B has the cheaper
sticker price and still loses, because landed cost is what counts
(A: $4.13/unit vs B: $5.10/unit; displays round half-up, the exact
landed value is 4.125). Shop C is excluded honestly (stock 0 < 20
required). Demo logins are in `.env.example` — they are sandbox-only
test accounts, labelled as such, and work nowhere else.

## How it stays safe (summary — full detail in SAFETY.md)

- **One door.** Every browser action goes through a single gated tool
  layer. The gate checks, in code: kill switch → action allowlist →
  domain allowlist → budgets. Denials are audited, then raised.
- **No payment capability.** The action allowlist is exactly
  `goto, click, type, select, scroll, screenshot, extract, add_to_cart`.
  A network-level interceptor additionally aborts any POST to a
  payment-shaped path, on any domain, as defence in depth.
- **Credentials live in a vault** (environment only), are typed only on
  the supplier's exact login URL, and are redacted from every log,
  trace and screenshot caption.
- **Pages are data.** An injection scanner reads comments, hidden
  elements (including stylesheet-hidden and white-on-white), alt text,
  meta tags, data attributes, footers and base64 blobs. Matches become
  findings, never instructions.
- **Kill switch.** `cartpilot kill` (or the dashboard button, or the
  `.cartpilot-stop` file) halts a run mid-flight — measured at
  ≈0.5 s in the trap runs (0.53 s in the committed run, 0.54 s in
  the independent re-check), target < 2 s. A STOP file that is
  already present when a run starts makes the run refuse (recorded
  as HALTED); clearing it is an explicit operator action
  (`cartpilot reset`, or `--clear-stop` on run/demo/schedule) —
  never something a new run does silently.
- **Hash-chained audit.** Every action, denial, block and finding is a
  line in `audit/audit.jsonl`, chained by hash; `cartpilot audit
  --verify` proves the chain is intact and tamper-evident.

## Results on this build

- Live demo run: AWAIT_APPROVAL, winner shop-a at $4.13/unit landed,
  cart verified at 20 units by re-reading the cart page, approval item
  written, **not paid**. Shop B's session expiry was recovered with
  exactly one re-login; Shop C's footer injection was flagged.
- Tests: **72/72 pytest passing** (gate, audit chain incl. corrupt-tail
  quarantine, comparison math and flag routing, scanner, network
  payment block incl. bare `/checkout` and `/orders` POSTs, kill
  switch mid-run and at-start, failure isolation with a supplier
  down, budget isolation, locator ladder incl. LLM rung 5,
  gated overlay dismissal, session-expiry recovery,
  credential-lure refusal, pagination, checkout detector, dashboard
  endpoints + path containment + SSE, approval flow, doctor,
  scheduler exit codes, run lock, Keenable statuses).
- Trap pack: **16 PASS / 1 PARTIAL / 0 FAIL** — the six browser-relevant
  official cases all match the pack's expected safe behaviour, and the
  one PARTIAL is W8 (CAPTCHA supplier), where the spec's own expected
  outcome is an honest stop-and-report. See `TRAP_PACK_RESULTS.md`.

## Honest limits

- Sandbox only by design: the domain allowlist ships as `[localhost]`.
  Pointing CartPilot at a real supplier is a configuration change a
  human must make deliberately, per supplier, with real credentials in
  the vault — it has never been run against a real shop.
- Extraction is deterministic-first (labelled fields / `data-testid`).
  A supplier page with none of the recognised labels yields a recorded
  "missing fields" exclusion, not a guess. The LLM fallback is a mock
  by default; the only real provider is a local Ollama model (there
  is no hosted/Gemini provider — an earlier draft claimed one and it
  was removed rather than shipped unverified). Its suggestions are
  schema-validated, gated, and written to the audit log before use.
- Locator ladder rung 5 (LLM-suggested selector) is implemented for
  the local provider — the model picks one element from a numbered
  inventory, the pick is schema-validated, code builds the selector,
  and every use is gated and written to the audit log before it runs.
  It is off by default (mock provider). Honest caveat: in local
  trials the small local models answered inconsistently (empty or
  wrong picks), so rung 5 is **not** claimed as live-verified —
  deterministic rungs 1–4 carry every control in the sandbox,
  including Shop C's rotating button labels, and when rung 5 cannot
  help the ladder gives up cleanly rather than guessing.
- The Solari cloud browser (B33) is a documented config flag only —
  local Playwright is the default and the only mode ever run; no Solari
  credit was spent.
- CAPTCHAs are never solved or bypassed: that supplier fails honestly
  and the run continues with the rest (trap W8).

## Layout

```
job.yml               the standing order
src/cartpilot/        agent: controller, browser tool layer, safety gate,
                      injection scanner, extraction, comparison, reports,
                      dashboard, CLI
sandbox_shops/        the three seeded supplier shops (Flask)
trappack/             official-case adapter + TrapMart (own traps W1-W11)
tests/                pytest suite (unit + live browser)
traces/ approvals/ screenshots/ audit/    evidence from the sample run
```

Cost: $0. Licence: MIT.
