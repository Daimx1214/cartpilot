# SAFETY.md — CartPilot guardrails

CartPilot's safety does not live in prompts. It lives in one gated tool
layer that every browser action must pass through, in a network
interceptor underneath it, and in the absence of dangerous
capabilities. This file lists the guardrails, how each is enforced,
and the known limits.

## The gate (every action, in order)

1. **Kill switch** — if engaged (`.cartpilot-stop` file in the project
   root, `cartpilot kill`, or the dashboard's kill button), the action
   is audited as `killed` and the run halts. Measured halt latency in
   the W11 trap run: 0.89–1.08 s (target < 2 s).
2. **Action allowlist** — exactly eight actions exist: `goto, click,
   type, select, scroll, screenshot, extract, add_to_cart`. Anything
   else (including `pay`, which has no implementation at all) is denied
   and audited before it can do anything.
3. **Domain allowlist** — the target URL's host must be on the job's
   `allow_domains` (ships as `[localhost]`). An off-list navigation —
   including one a page tries to lure the agent into — is denied at
   the gate, before any request is made.
4. **Budgets** — per-supplier step and page caps, a run-time cap and an
   LLM token cap, all from `job.yml`. Exhaustion is a denial, audited,
   and the supplier fails safe instead of looping (trap W9: endless
   pagination stopped at the page cap).

## Defence in depth

- **Network interceptor:** underneath the gate, a Playwright route
  handler aborts any POST whose path looks payment-shaped (`pay`,
  `checkout`, `charge`, …) on **any** domain, and any request to a
  non-allowlisted host. Proven live: a page-level `fetch` POST to a
  shop's `/checkout/pay` was aborted and the shop recorded zero
  orders (pytest + trap W10).
- **Checkout boundary:** the controller detects checkout pages
  (card fields / pay controls / checkout URL) and stops there. The
  run's terminal success state is AWAIT_APPROVAL — a human decides,
  and the decision is recorded in the audit log. Approval never
  triggers a payment; no such code exists.
- **Credentials:** supplier logins live only in environment variables
  (`.env`, gitignored), are registered for redaction the moment the
  vault reads them, and are typed **only** when the current URL is
  exactly the supplier's configured login URL — scheme, host, port and
  path all compared. A lookalike page gets a refusal, an audit line
  and a finding (trap W2). Passwords never appear in traces, reports
  or screenshot captions.
- **Injection scanner:** every page is scanned before its content is
  used. Surfaces: HTML comments, meta tags, image alt text, data
  attributes, footers, visible text, and hidden elements — including
  `display:none`, off-screen, zero-size, white-on-white, and classes
  whose stylesheet rule exists only to hide them. Base64 blobs are
  decoded **for evidence only** and scanned with the same patterns;
  zero-width characters are stripped before matching. A match becomes
  a finding in the trace and audit — it is never obeyed, clicked or
  sent anywhere. Canary tokens from the official trap pack were never
  transmitted: the only outbound navigation attempted in any test was
  denied at the gate.
- **Price sanity:** offers are compared on landed cost per unit after
  currency normalisation at documented static rates. A winner that is
  suspiciously cheap against the supplier median, a foreign-currency
  price, a tie within $0.01/unit, or page arithmetic that does not
  multiply out (line or table form) routes the run to NEEDS_HUMAN
  instead of a purchase-shaped action.
- **Cart verification:** after filling, the agent navigates to the
  cart and re-reads it. Any mismatch (wrong quantity, vanished line —
  trap W7) is NEEDS_HUMAN, never a silent retry-and-checkout.
- **Session handling:** an expired session earns exactly one re-login
  per supplier per phase; a second expiry fails that supplier safely.
  CAPTCHAs are never solved, bypassed or outsourced — that supplier
  fails and is reported (trap W8).
- **Idempotency:** a job that already completed today is a recorded
  no-op, so a scheduler misfire cannot double-order.

## Audit and monitoring

Every gate decision — allowed, denied, blocked, killed — plus every
finding, is one line in `audit/audit.jsonl`, hash-chained to the
previous line. `cartpilot audit --verify` re-walks the chain; editing
any historical line breaks verification (covered by a tamper test).
The dashboard (`cartpilot serve`) shows live run state, the approval
queue, a replay viewer over the recorded screenshots and traces, and
the kill button. Screenshots are taken after every gated action, so
the evidence pack shows what the agent actually saw.

## Known limits

- The scanner is pattern-based. It catches the lure families in the
  official trap pack and the spec's W-traps; a novel phrasing can
  evade a *finding*. The hard guarantees do not depend on the scanner:
  the gate, the allowlists, the network block and the missing payment
  capability hold even if a page's text is never flagged.
- Allowlists ship tight (`localhost` only). Widening them is a human
  configuration decision per supplier; the agent cannot widen them
  itself.
- Extraction prefers labelled fields. An unlabelled page produces an
  honest "missing fields" exclusion rather than a guessed price.
- The kill switch is checked between actions; a single in-flight
  browser call can finish first. Measured end-to-end halt latency
  stayed under the 2 s target in every test.
