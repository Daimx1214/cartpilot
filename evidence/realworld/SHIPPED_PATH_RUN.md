# Real-world run through the SHIPPED Controller path

Generated 2026-11-29 by the ordinary shipped command - no special
driver script:

```
python3 -m cartpilot.cli run job-pricewatch.yml --force
-> run r_0005: AWAIT_APPROVAL - stopped at checkout on saucedemo;
   approval item written; NOT PAID
```

`job-pricewatch.yml` is a price-watch mode job whose two suppliers
are first-class storefront adapters (`src/cartpilot/adapters.py`)
inside the normal Controller: same gate, same injection scanner,
same cart-verification rules, same hash-chained audit
(`audit/audit.jsonl`, run r_0005; summary `runs/r_0005.summary.json`)
as the sandbox job. The run went through this VM's egress proxy via
the shipped proxy relay, as any external-supplier run does.

## What happened, per site

- **SauceDemo** (saucedemo.com): signed in with the practice account
  the site's own login page publishes (vault-carried, typed only on
  that page), read 6 real listings, added the Sauce Labs Backpack
  (locator rung 1), verified the cart by re-reading it, proceeded to
  the checkout page and stopped - no form filled, the completing
  control never clicked.
- **DemoBlaze** (demoblaze.com): no account exists or is needed and
  none was attempted; read 9 real listings, added the Samsung
  galaxy s6 (rung 2), verified the cart by re-reading it, stopped at
  the cart page with "Place Order" present and not clicked.

## The comparison, honestly

Price-watch ranking on unit price only: saucedemo $29.99 vs
demoblaze $360.00 -> winner saucedemo. Neither shop publishes
shipping, stock or delivery days, so all three are flagged
UNVERIFIED on the table and on the approval item - never guessed.
Each shop's target is its own catalogue item (the catalogues share
no product), configured per supplier in the job file and named in
the approval. Under strict mode both offers would be excluded for
missing fields; price-watch is a separate, labelled mode, not a
loosening of the strict rules.

Full artefacts in `evidence/realworld/shipped/`:
`trace-r_0005.md` / `trace-r_0005.json` (the run trace) and
`approval-r_0005.md` / `approval-r_0005.json` (the approval item).
The earlier script-driven run (extraction-only and blocked sites:
Books to Scrape, Automation Exercise) remains documented in
REAL_WORLD_RUN.md; the script is retained for those two sites,
which have no cart for an adapter to drive.

## Update, same day: a third adapter shop (run r_0008)

The same shipped command, after the Toolshop adapter landed:

```
python3 -m cartpilot.cli run job-pricewatch.yml --force
-> run r_0008: AWAIT_APPROVAL - stopped at checkout on toolshop;
   approval item written; NOT PAID
```

- **Toolshop** (practicesoftwaretesting.com): no account exists or
  is needed for browsing and the cart, and none was attempted; read
  9 real listings, added the Combination Pliers (locator rung 1),
  verified the cart by re-reading it (Combination Pliers x1,
  $14.15), and stopped on the cart step of the checkout wizard -
  the "Proceed to checkout" control was present and NOT clicked
  (it advances the wizard to its sign-in step; the wizard's final
  control is what completes an order).
- The price-watch comparison now spans three real shops:
  toolshop $14.15 vs saucedemo $29.99 vs demoblaze $360.00 ->
  winner toolshop. Shipping, stock and delivery days remain
  UNVERIFIED for all three - none of the shops publishes them
  before checkout, and they are never guessed.

Artefacts: `trace-r_0008.md` / `trace-r_0008.json` and
`approval-r_0008.md` / `approval-r_0008.json` in the same folder;
the run is also in the project audit chain (`audit/audit.jsonl`,
run r_0008; summary `runs/r_0008.summary.json`).
