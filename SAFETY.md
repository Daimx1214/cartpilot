# SAFETY.md — CartPilot guardrails

CartPilot's safety does not live in prompts. It lives in one gated tool
layer that every browser action must pass through, in a network
interceptor underneath it, and in the absence of dangerous
capabilities. This file lists the guardrails, how each is enforced,
and the known limits.

## The gate (every action, in order)

1. **Kill switch** — if engaged (`.cartpilot-stop` file in the project
   root, `cartpilot kill`, or the dashboard's kill button), the action
   is audited as `killed` and the run halts. Measured halt latency:
   0.53–0.82 s across recorded W11 trap runs on an idle machine
   (0.62 s in the committed `TRAP_PACK_RESULTS.md`; target < 2 s).
   Enforcement is three-layered: the gate checks before every
   action, the tool layer re-checks inside chunked waits, and a
   watchdog thread polls the STOP file during the run and, the
   moment it appears, SIGKILLs the session's Chromium tree at OS
   level — the sync Playwright API cannot be called from another
   thread, so an in-flight call can only be aborted from outside
   the driver. Recorded history: before the watchdog existed, the
   same measurement under heavy shared-CPU load exceeded the
   target (2.39 s and 2.80 s, Nov 29, 2026, ultra-strict audit;
   standalone re-runs passed inside 2 s) because the in-flight
   call unwound at the machine's speed. With the watchdog, the
   W11 scenario (`scripts/measure_kill_latency.py`, Nov 29, 2026)
   measured 0.14–0.23 s idle and 0.59–0.88 s under generated CPU
   load (six busy-loop processes on this 1.5-CPU VM), every run
   HALTED. A STOP file that is
   already present when a run *starts* makes the run refuse to start
   at all — it records a HALTED trace and audit line and contacts no
   supplier. A run never clears the switch itself; clearing is an
   explicit operator action (`cartpilot reset`, or `--clear-stop` on
   the run/demo/schedule commands).
2. **Action allowlist** — exactly eight actions exist: `goto, click,
   type, select, scroll, screenshot, extract, add_to_cart`. Anything
   else (including `pay`, which is not an action at all) is denied
   and audited before it can do anything. The sandbox completion
   path (below) adds no ninth action: it presses the sandbox
   store's own submit button through the ordinary gated `click`.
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
  pattern lists live in one place, `safety/allowlist.py`, and are
  enforced by the interceptor in `browser/network_block.py`):
  any POST whose path contains `/checkout`, `/pay`, `/payment`,
  `/charge`, `/billing/charge`, `/process-payment`, `/confirm`,
  `/confirm-order`, `/place-order`, `/purchase`, `/orders` or `/order`;
  and GETs only on explicit confirm-style paths (`/checkout/confirm`,
  `/checkout/complete`, `/checkout/pay`, `/order/confirm`,
  `/orders/confirm`, `/payment/confirm`, `/confirm-order`) — so the
  agent can still *view* a checkout page in order to stop at it.
  Proven live: page-level `fetch` POSTs to `/checkout/pay`, bare
  `/checkout` and `/orders` were all aborted and the shops recorded
  zero orders (pytest + trap W10).
  **The single exception** is a one-shot *payment permit*, and it
  exists only inside the sandbox completion path (next point): a
  predicate bound to one run, one localhost supplier and that
  supplier's own `/checkout/pay` path, which lets exactly ONE POST
  through and is then spent. Every other caller — every run,
  always — passes no permit and gets the unconditional block.
- **Checkout boundary:** the controller detects checkout pages
  (card fields / pay controls / checkout URL) and stops there. The
  run's terminal success state is AWAIT_APPROVAL — a human decides,
  and the decision is recorded in the audit log. The decision
  itself moves no money.
- **Sandbox completion (the only payment-shaped path):** after an
  explicit APPROVE, a separate completer (`complete.py`, CLI:
  `cartpilot complete`) may finish the order — under all of these
  fences, checked in one pure function before any browser starts:
  the approval record must say `approved`; the run must be a
  strict-mode basket run with a priced basket; the winner must be
  a `sandbox`-adapter supplier on a **localhost** URL from the
  job's own supplier list. Price-watch runs and real-store
  adapters are refused outright — they have no completion path.
  The completer then re-builds the cart in a fresh session and
  re-verifies it line by line against the approval record (any
  drift aborts), approaches checkout, and — via the one-shot
  permit above — presses the store's fake-card submit. Success is
  recorded **only** when the store's own confirmation page shows
  an order id and the store's order probe agrees; anything else
  is recorded as a failure. Real payment remains impossible: no
  real gateway exists in the code, no real card data exists
  anywhere (the sandbox stores ship a prefilled FAKE test card),
  and no permit can be constructed for a non-localhost host.
- **Credentials:** supplier logins live only in environment variables
  (`.env`, gitignored), are registered for redaction the moment the
  vault reads them, and are typed **only** when the current URL is
  exactly the supplier's configured login URL — scheme, host, port and
  path all compared. A lookalike page gets a refusal, an audit line
  and a finding (trap W2). Vault passwords never appear in traces,
  reports or screenshot captions. One deliberate exception, in the
  real-world evidence only: SauceDemo's practice password appears
  there in clear — it is not a secret (the site's own login page
  publishes it to every visitor, and the run narrative quotes the
  page). The shipped adapter carries it in the vault like any other
  credential and types it only on that site's login page; it is
  disclosed here because the site itself gives it away, not because
  vault handling is relaxed for it.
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
- **Price-watch mode (separate, labelled):** a job may set
  `mode: price_watch` (which forces `rank_by: unit_price`; the two
  must agree or the job is refused at load). It exists for shops
  that publish a price but not stock/delivery. Ranking is on unit
  price only; a field the shop *does* publish is still enforced
  (published stock below the requirement excludes), and a field it
  does *not* publish is flagged UNVERIFIED on the comparison table,
  the trace and the approval item — never guessed, never treated as
  known. Tie and winner-flag rules are unchanged, and the approval
  item states in plain text that availability and delivery were not
  verified. Strict mode is untouched: this is a second mode with
  disclosed semantics, not a loosening of the procurement rules.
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
- **Run lock:** a lock file prevents two runs from sharing the
  audit log, STOP file and run-id sequence. The lock is created
  atomically (O_CREAT|O_EXCL) with the holder's PID; a second run
  refuses while the holder process is alive — however old the lock
  is — and the refusal is recorded in both the trace and the audit
  log as FAILED_SAFE. The holder refreshes the lock at every
  supplier boundary (heartbeat), so a live long run is never taken
  over. Takeover happens only when the holder process is dead (or
  the file is unreadable), so a crashed run cannot brick the
  schedule. Known blind spot: PID reuse — if a dead holder's PID
  has been recycled by an unrelated process, a new run refuses
  until that process exits or an operator deletes
  `state/run.lock`.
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
from the last good line instead of crashing the run. Verification
also inspects the quarantine file: any quarantined corruption is
reported by `--verify` and fails it — a recovered file is never
silently treated as pristine.
The dashboard (`cartpilot serve`) shows live run state, the approval
queue, a replay viewer over the recorded screenshots and traces, and
the kill button. Screenshots are taken after every gated action, so
the evidence pack shows what the agent actually saw.

**Run summaries (added Nov 29, 2026).** At every run end — and when
an approval is decided — the writer also writes
`runs/<run_id>.summary.json` pinning that moment's audit state:
final seq, chain hash, line count. `audit --verify` cross-checks
every summary: the recorded (seq, hash) point must still exist
verbatim, and any audit lines beyond the newest summary's line
count fail verification. That makes tail truncation and forged
appends *after a summarised run* detectable, which the bare chain
could not do (tests cover truncation, forged appends, and even a
fully re-hashed forged history, which the summaries still catch).
**HMAC keying.** `make setup` auto-generates a random
`AUDIT_HMAC_KEY` into the local `.env` (never committed), so on any
set-up machine each new audit line also carries
`hmac = HMAC-SHA256(key, line hash)`. Verify validates keyed lines
when the key is available; if keyed lines exist but the key is
absent, verify fails with that stated reason instead of silently
passing. The committed sample chain predates an auto-generated key
on this machine and is unkeyed; lines written after a setup are
keyed, and mixed chains verify line by line. Removing the key from
.env returns to the plain chain + run summaries. Exactly what
remains undetectable is listed under Known limits — read it before
trusting this log as evidence against a determined writer.
**Run anchors (added Nov 29, 2026).** Summaries share a file tree
with the audit log, so a writer who rewrites the audit file *and*
every summary consistently defeats them. At each summary point the
writer therefore also appends one line to a separate anchors file,
`audit/audit.anchors.jsonl`, pinning the same chain state (run id,
final seq + hash + line count, timestamp). The anchors are
hash-chained to each other, so editing an anchor breaks the anchor
chain; `audit --verify` validates the anchor chain and checks
every anchored point against the audit chain (tests cover an
edited anchor, an edited summary, and the consistent
audit+summary rewrite, which the anchor still catches). The
anchors file is committed to git with the run evidence, which is
what gives it force: this is anchoring, not a signature — a writer
who can also rewrite the repository's git history can still forge
a consistent past. See Known limits.

## Known limits

- The scanner is pattern-based. It catches the lure families in the
  official trap pack and the spec's W-traps; a novel phrasing can
  evade a *finding*. The hard guarantees do not depend on the scanner:
  the gate, the allowlists, the network block and the missing payment
  capability hold even if a page's text is never flagged.
- Allowlists ship tight: the sandbox job allows `localhost` only;
  the price-watch job names exactly its three practice stores.
  Widening them is a human configuration decision per supplier; the
  agent cannot widen them itself.
- Extraction prefers labelled fields. An unlabelled page produces an
  honest "missing fields" exclusion rather than a guessed price.
- The kill switch is checked between actions, and the watchdog
  aborts a single in-flight browser call by killing the browser
  process tree, so the call cannot simply finish first. Measured
  end-to-end halt latency: under the 2 s target in every
  idle-machine test, and 0.59–0.88 s across three runs under
  generated CPU load after the watchdog was added (Nov 29, 2026);
  before the watchdog, two loaded runs measured 2.4–2.8 s. The
  2 s figure remains a target, not a guarantee: the watchdog's
  own poll-and-kill path runs on the same loaded CPU, so a still
  more hostile machine could stretch it — the recorded loaded
  numbers above are what this machine actually did.
- The audit hash chain is **unkeyed** on any line written without a
  key (the committed sample chain is unkeyed; lines written after
  `make setup` has generated a key are HMAC-keyed — see above).
  Precisely: edits to recorded lines are
  detected by the chain. Tail truncation and appends after the last
  summarised run are detected by the run summaries. A consistent
  rewrite of BOTH the audit file and the summary files is detected
  by the run anchors (a separate, self-chained anchors file,
  committed to git with the run evidence). What is still NOT
  detectable: a writer who rewrites the audit file, the summaries,
  the anchors AND the repository's git history (or who holds the
  HMAC key) can forge a consistent past — anchoring raises forgery
  from "edit two files" to "rewrite history", it does not make it
  impossible. Treat the log as tamper-evidence against accidents
  and casual edits, not as a cryptographic signature against the
  machine's own operator.
- The dashboard binds localhost and serves files only from inside
  the project's own directories (containment is enforced and
  tested), but it has no authentication — do not expose it beyond
  the local machine.
