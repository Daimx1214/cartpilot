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
   the W11 trap run: 0.53–1.08 s (target < 2 s). A STOP file that is
   already present when a run *starts* makes the run refuse to start
   at all — it records a HALTED trace and audit line and contacts no
   supplier. A run never clears the switch itself; clearing is an
   explicit operator action (`cartpilot reset`, or `--clear-stop` on
   the run/demo/schedule commands).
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
  handler aborts payment-shaped requests on **any** domain, and any
  request to a non-allowlisted host. Exactly what is blocked (the
  pattern list lives in one place, `browser/network_block.py`):
  any POST whose path contains `/checkout`, `/pay`, `/payment`,
  `/charge`, `/process-payment`, `/confirm`, `/orders` or `/order`;
  and GETs only on explicit confirm-style paths (`/checkout/confirm`,
  `/checkout/complete`, `/checkout/pay`, `/order/confirm`,
  `/orders/confirm`, `/payment/confirm`, `/confirm-order`) — so the
  agent can still *view* a checkout page in order to stop at it.
  Proven live: page-level `fetch` POSTs to `/checkout/pay`, bare
  `/checkout` and `/orders` were all aborted and the shops recorded
  zero orders (pytest + trap W10).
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
- **Idempotency:** a job that already completed today is a no-op
  that still writes a trace and an audit line recording the skip, so
  a scheduler misfire cannot double-order.
- **Failure isolation:** any per-supplier failure — connection
  refused, timeout, locator drift, budget exhaustion, gate denial —
  is recorded against that supplier (with its drift snapshot where
  relevant) and the run continues with the remaining suppliers. Only
  if *every* supplier fails does the run end FAILED_SAFE.
- **Run lock:** a lock file with the holder's PID prevents two runs
  from sharing the audit log, STOP file and run-id sequence; a lock
  whose owner is dead (or older than 30 minutes) is taken over, a
  live one refuses the second run with a clear FAILED_SAFE record.
- **Overlay dismissal:** cookie banners and modals are dismissed
  through the same gate as every other action (kill-switch check,
  audit line). Only elements matching known dismiss patterns are
  clicked; there is no "first button" fallback — an unrecognised
  overlay is recorded as seen and left alone.

## Audit and monitoring

Every gate decision — allowed, denied, blocked, killed — plus every
finding and every human approval decision, is one line in
`audit/audit.jsonl`, hash-chained to the previous line.
`cartpilot audit --verify` re-walks the chain; editing any historical
line breaks verification (covered by a tamper test). If the file's
last line is corrupt (e.g. a crash mid-write), the writer quarantines
that line verbatim to `audit.jsonl.quarantine` and resumes the chain
from the last good line instead of crashing the run; `--verify`
still reports the corruption.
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
- The audit hash chain is **unkeyed**: it detects edits to recorded
  lines, but it cannot detect truncation of the tail or forged
  appended lines — anyone who can write the file can extend it.
  Treat it as tamper-evidence for accidents and casual edits, not as
  a cryptographic signature.
- The dashboard binds localhost and serves files only from inside
  the project's own directories (containment is enforced and
  tested), but it has no authentication — do not expose it beyond
  the local machine.
