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
  Measured live on Nov 29, 2026 (`docs/rung5-measurement.md`): on a
  test page rungs 1–4 cannot solve, median 5/5 (range 5–5, total
  15/15 over three rounds of five trials) correct picks with both
  the installed base model and the locally tuned model — with
  temperature 0, thinking disabled (Qwen3's default thinking mode
  collapsed its JSON answers to empty objects), a majority of
  three calls required, a 60 s call timeout, and a post-pick
  plausibility check. One page, small samples: the claim is that
  measurement, nothing broader — an independent re-run under heavy
  load the same day with the previous two-call rule scored 2/5 and
  4/5, all misses safe no-picks, and an ultra-strict audit re-run
  with the current rule under load scored 3/5 and 4/5, again zero
  wrong picks (history kept in `docs/rung5-measurement.md`). Deterministic rungs 1–4 carry every
  sandbox control.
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
pins and HMAC keying (key auto-generated by setup — exact detectability limits in
SAFETY.md), and an injection scanner that treats all page content as
data. Full detail: `SAFETY.md`.
