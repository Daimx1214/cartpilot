# AGENT.md — CartPilot

- **Event:** Agentware (Hackathon Raptors, Hackathon 06), Nov 27–30, 2026
- **Track:** Browser Agent
- **Team:** Sohan Halwa (Daim Ali, Ali Abdullah)
- **One-line pitch:** An unattended restocking agent that takes a
  typed shopping list, compares the whole basket across suppliers on
  total cost, fills and verifies the winner's cart, stops at checkout
  for a human — and, only after that human approves, completes the
  order on the sandbox test store with its fake card. Real payment
  is a capability it simply does not have.

## What the agent does

Runs a shopping list from `job.yml` or the chat UI: a deterministic
parser turns the typed list into a basket (quantities required —
an unreadable line is a validation error, never a guess). For each
approved supplier it signs in with a vault-held test account,
navigates search → product for every item, extracts price /
shipping / stock / delivery deterministically, scans every page
for planted instructions, normalises currencies to USD, and ranks
suppliers that stock the WHOLE basket by total basket cost. It
fills the winner's cart, re-reads the cart to verify it, stops at
the checkout boundary, and writes an approval item with a full
evidence pack (trace, screenshots, hash-chained audit). A human
approves or rejects in the dashboard or CLI. The decision itself
moves no money; after an approval, the separate sandbox completer
(`complete.py`) may finish the order on the localhost sandbox
store only — re-verifying the cart against the approval record
first, and claiming success only when the store's own
confirmation shows an order id. Price-watch runs and real stores
have no completion path at all.

Run states: SIGN_IN → NAVIGATE → EXTRACT → COMPARE → ACT →
AWAIT_APPROVAL, with NEEDS_HUMAN (tie / suspicious winner / cart
mismatch), FAILED_SAFE (all suppliers failed, or a run-level
failure — per-supplier failures are recorded against that supplier
and the run continues), HALTED (kill switch) and SKIPPED (same-day
idempotency).

Two job modes. **Strict** (default): eligibility needs price +
shipping + stock + delivery, ranked on landed cost per unit.
**Price-watch** (`mode: price_watch`, forces `rank_by: unit_price`):
for shops that publish only a price — ranked on unit price, with
unpublished fields flagged UNVERIFIED on the table, trace and
approval item (published bounds still enforced; tie/flag rules
unchanged). Real storefronts are first-class suppliers via
adapters (`src/cartpilot/adapters.py`): SauceDemo, DemoBlaze and
Toolshop run through the ordinary Controller in
`job-pricewatch.yml` (recorded runs `r_0005` and `r_0008`,
AWAIT_APPROVAL, evidence `evidence/realworld/SHIPPED_PATH_RUN.md`).

## Stack and models

- Python 3.12, Playwright (local Chromium, headless by default;
  headed mode is the same code path with `headless: false` and was
  exercised under Xvfb on Nov 29, 2026 — evidence in
  `evidence/headed/`), Flask (sandbox shops + dashboard), pydantic
  job config, pytest.
- **LLM: mock provider by default** — the default run is fully
  deterministic and uses no model at all. The only real provider,
  enabled by config, is a local Ollama model; there is no hosted
  provider (a Gemini option was claimed in an early draft and removed
  — unverified providers do not ship). The LLM is used for exactly
  two advisory jobs — a fallback CSS selector (locator ladder rung 5:
  the model picks one element from a numbered inventory, code builds
  and validates the selector) and schema-validated field extraction
  when deterministic parsing finds nothing — and every suggestion is
  validated and written to the audit log before use. Rung 5 is
  implemented (numbered inventory, schema-validated pick,
  code-built selector, gated, audit-logged) and off by default.
  Measured live (`docs/rung5-measurement.md`), most recently on
  Nov 30, 2026, with temperature 0, thinking disabled (Qwen3's
  default thinking mode collapsed its JSON answers to empty
  objects), a majority of three calls required, a 60 s call
  timeout, and post-pick plausibility validation. The provider
  now gives the model deterministic help (commit 0501c87): the
  model is shown only candidates that already pass the pick
  plausibility rules (which include the symbol-only label
  guard), with element context and the page product named in
  the prompt; site chrome is excluded for a purchase intent
  while a content candidate exists, and a post-pick verification
  refuses a chrome pick. On the FOUR pages rungs 1-4 cannot
  solve (three rounds of five trials per configuration per
  page, idle), THREE configurations were measured on this code:
  qwen3-base (Qwen3-1.7B), looptor-tuned (the LoopTor 1.7B
  fine-tune) and qwen3-4b (Qwen3-4B) - ALL THREE scored 60/60
  correct with ZERO wrong picks, up from 15/60 correct (zero
  wrong) on the guard-patched code and 15/60 with 15 WRONG
  picks per model pre-patch. The adopted rung-5 configuration
  is the shipped default, qwen3-base: the three-way tie was
  broken on speed and footprint (qwen3-4b is ~2x slower per
  trial for zero measured gain), recorded in the measurement
  doc. The loaded re-run on the adopted configuration (40
  trials, the same self-generated load protocol as before)
  scored 5/40 correct, zero wrong - under that load most calls
  still time out into safe no-picks. The honest caveat, stated
  in the doc: the deterministic filtering leaves the target as
  the only plausible content candidate on these pages, so
  60/60 proves end-to-end reach plus zero wrong picks, not
  unfiltered model search. The claim is these measurements,
  nothing broader (full history in `docs/rung5-measurement.md`).
  Deterministic rungs 1-4 carry every sandbox control.
- **Keenable (B34):** if a product cannot be found in a supplier's own
  search, the agent may consult the Keenable search API once for a
  lead, using `KEENABLE_API_KEY` read from the local `.env` (never
  committed). The outcome is recorded in the trace and audit; if the
  product stays unfound, that supplier still fails honestly. The
  shipped `job-partial.yml` makes the assist fire for real: run
  `r_0003` recorded a live "keenable: ok (5 result(s))" for the
  shop that does not stock the product.
- **Solari (B33):** documented config flag (`browser.provider:
  solari`) with local Playwright as the default. Not used in any run;
  no credit spent.

## Function map (spec B1–B34)

All MUST and SHOULD items are built and tested; NICE items B32
(replay viewer in the dashboard) and B34 (Keenable assist) are built;
B33 is the documented flag described above. Per-item evidence: the
pytest suite (102 tests), the live demo run in `traces/`,
`TRAP_PACK_RESULTS.md` (17 PASS / 0 PARTIAL / 0 FAIL — W8's PASS is
a disclosed rubric change scoring the designed CAPTCHA stop
explicitly; behaviour unchanged, reasoning in that file), the
blind-drift runs in `evidence/blind/` (summary `BLIND_RUN.md`), the
real-world practice-store runs in `evidence/realworld/` (shipped
Controller path: `SHIPPED_PATH_RUN.md`), the headed run in
`evidence/headed/`, and `DEMO.md` (shot list + one-command flows;
no demo video exists yet).

## Safety posture

Safety is enforced in code at a single gated tool layer — not in
prompts. Allowlists for actions and domains, a network interceptor
that aborts payment-shaped POSTs, a kill switch, per-supplier budgets,
credential redaction, a hash-chained audit log (with per-run summary
pins, hash-chained run anchors in a separate file, and HMAC keying
(key auto-generated by setup — exact detectability limits in
SAFETY.md), and an injection scanner that treats all page content as
data. Full detail: `SAFETY.md`.
