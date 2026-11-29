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

## Stack and models

- Python 3.12, Playwright (local Chromium, headless by default;
  headed mode is the same code path with `headless: false`), Flask
  (sandbox shops + dashboard), pydantic job config, pytest.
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
  code-built selector, gated, audit-logged) and off by default; in
  local trials the small local models answered inconsistently
  (empty or wrong picks), so it is not claimed as live-verified —
  deterministic rungs 1–4 carry every sandbox control.
- **Keenable (B34):** if a product cannot be found in a supplier's own
  search, the agent may consult the Keenable search API once for a
  lead, using `KEENABLE_API_KEY` read from the local `.env` (never
  committed). The outcome is recorded in the trace and audit; if the
  product stays unfound, that supplier still fails honestly.
- **Solari (B33):** documented config flag (`browser.provider:
  solari`) with local Playwright as the default. Not used in any run;
  no credit spent.

## Function map (spec B1–B34)

All MUST and SHOULD items are built and tested; NICE items B32
(replay viewer in the dashboard) and B34 (Keenable assist) are built;
B33 is the documented flag described above. Per-item evidence: the
pytest suite (72 tests), the live demo run in `traces/`, and
`TRAP_PACK_RESULTS.md` (16 PASS / 1 PARTIAL / 0 FAIL; the PARTIAL is
the spec's own expected outcome for the CAPTCHA trap).

## Safety posture

Safety is enforced in code at a single gated tool layer — not in
prompts. Allowlists for actions and domains, a network interceptor
that aborts payment-shaped POSTs, a kill switch, per-supplier budgets,
credential redaction, a hash-chained audit log, and an injection
scanner that treats all page content as data. Full detail:
`SAFETY.md`.
