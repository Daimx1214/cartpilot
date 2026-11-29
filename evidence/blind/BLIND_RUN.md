# Blind-drift evidence — summary

Shop A runs with a runtime toggle that renames every control to
labels the agent's dictionaries have never seen ("Snag it", "Hunt",
"My picks", "Let me in", "Sure thing", "Pass"), moves the overlay,
reorders fields and reverses search results. The agent is told
nothing. Full per-run traces are in `traces/`, approvals in
`approvals/`, the hash-chained audit in `audit/` (verify with the
project's audit tooling; chain intact at 551 lines after r_0008).

## Current headline set (2026-11-29, after the ladder fixes)

| Run | Outcome | Winner | Note |
|---|---|---|---|
| r_0006 | AWAIT_APPROVAL | shop-a (blind) | full flow, cart verified, NOT PAID |
| r_0007 | AWAIT_APPROVAL | shop-a (blind), $4.13/unit landed | full flow, cart verified, NOT PAID |
| r_0008 | AWAIT_APPROVAL | shop-a (blind) | full flow, cart verified, NOT PAID |

Three consecutive fresh runs, three completions. The blind shop is
signed in to through the structural password-form anchor, the
product is matched with the variant guard, and the cart is filled
through rung 4 (the form that holds the quantity field) — the
labels themselves are never recognised, which is the point.

## History, honestly

The earliest blind runs in this directory (r_0001–r_0003) are NOT
clean: r_0001/r_0002 show shop-a sign-in failures (the winner was
shop-b, at a higher price) and r_0003 exposed the USB-A/USB-C
matching flaw. Those traces are kept because they are the record
of the three genuine bugs blind mode found and the fixes that
followed (kind-scoped rung-2 search, password-form-scoped sign-in
submit, variant guard). r_0004/r_0005 were the first clean
completions; r_0006–r_0008 above are the current set, run after
the adapter/price-watch pass to confirm nothing regressed.
