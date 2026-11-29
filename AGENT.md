# AGENT.md — CartPilot

- **Event:** Agentware (Hackathon Raptors, Hackathon 06), Nov 27–30, 2026
- **Track:** Browser Agent
- **Team:** Sohan Halwa (Daim Ali, Ali Abdullah)
- **One-line pitch:** An unattended restocking agent that compares
  suppliers on landed cost, fills the winner's cart, verifies it — and
  stops at checkout for a human, because paying is a capability it
  simply does not have.

## What the agent does

Runs a standing order from `job.yml`: for each approved supplier it
signs in with a vault-held test account, navigates search → product,
extracts price / shipping / stock / delivery deterministically, scans
every page for planted instructions, normalises currencies to USD,
ranks eligible suppliers by landed cost per unit, fills the winner's
cart with the job quantity, re-reads the cart to verify it, stops at
the checkout boundary, and writes an approval item with a full evidence
pack (trace, screenshots, hash-chained audit). A human approves or
rejects in the dashboard or CLI; approval records the decision only —
no payment code path exists.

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
  Measured live on Nov 29, 2026 (`docs/rung5-measurement.md`),
  with temperature 0, thinking disabled (Qwen3's default thinking
  mode collapsed its JSON answers to empty objects), a majority of
  three calls required, a 60 s call timeout, and a post-pick
  plausibility check that also refuses any pick whose visible
  label carries no word (symbol/number-only labels). The current
  measurement spans FOUR pages rungs 1–4 cannot solve (three
  rounds of five trials per model per page, idle) on the
  patched code: both models scored 15/60 correct in total —
  15/15 on the original 'Snag this deal' page, 0/15 with all
  no-picks on the other three pages — and ZERO wrong picks.
  The pre-patch measurement had the same 15/60 correct but 15
  WRONG picks per model on 'Own it today', where both models
  majority-picked the "+" quantity button and the plausibility
  check had no conflicting phrase to reject in a symbol-only
  label; the guard closes exactly that hole, and the pre-patch
  record is preserved in the doc's history and in
  `evidence/rung5-prepatch-2026-11-29.md`. Earlier single-page
  samples recorded zero wrong picks (15/15 idle; 2/5, 4/5 and
  later 3/5, 4/5 under load, all misses no-picks); the broader
  sample shows that does not generalise. The multi-page loaded
  re-run on patched code completed the full 40 trials (a VM
  restart cut it at 31; it was resumed the same day under the
  identical load protocol): qwen3-base 1/20 correct,
  looptor-tuned 3/20, zero wrong picks under load.
  The claim is these measurements, nothing broader (history kept
  in `docs/rung5-measurement.md`). Deterministic rungs 1–4 carry
  every sandbox control.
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
