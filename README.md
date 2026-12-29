# CartPilot — AI Shopping Agent

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![Browser Agent](https://img.shields.io/badge/AI-Browser%20Agent-orange?style=flat-square)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)


**Agentware 2026 · Track 4: Browser Agent · Team Sohan Halwa (Daim Ali, Ali Abdullah)**

CartPilot is an autonomous procurement agent. You type a shopping list; it signs in to each approved supplier in a real browser, reads the true price, shipping, stock and delivery for **every item**, compares suppliers on the **total basket cost**, fills the winner's cart, verifies the cart by re-reading it — and then **stops at checkout and waits for a human**. Only after an explicit approval does it complete the order, and only on sandbox test stores with a fake test card. **Real payment does not exist in this codebase.**

| | |
|---|---|
| **Live demo** | https://daimx1214.github.io/cartpilot/ |
| **Demo video (1:37)** | https://drive.google.com/file/d/175GtJ5T1SASpImWNPp5kU129C6qohgni/view?usp=sharing |
| **Tests** | 211/211 pytest passing |
| **Trap Pack** | 17 PASS / 0 PARTIAL / 0 FAIL |
| **Kill switch** | Halts the agent mid-run — 0.11 s in the latest Trap Pack run |
| **Cost to run** | $0 |
| **Licence** | MIT |

---

## Try the live demo (no install)

**Live site: https://daimx1214.github.io/cartpilot/**

1. **Log in or create an account.** Demo login (a documented sandbox test account, not a secret): `demo@cartpilot.test` / `demo1234` — it holds the instance's full run history. A fresh account starts empty, with only its own runs.
2. **Name your agent** when asked — the name is yours, shown in the sidebar, changeable in Settings.
3. **Type a list** — e.g. `20 USB-C cable 2m, 10 HDMI cable 2m, 5 ethernet cable 5m` — and press **Run Shopping**.
4. **Watch it work.** The chat streams every store visit, price, stock and delivery reading; the **Live Browser** panel shows the agent's own browser screen during the run and becomes the run's replay afterwards.
5. **Decide.** The approval card shows the priced basket with **APPROVE SANDBOX ORDER** / **REJECT ORDER**. Approving completes the order on the sandbox store; the card ends with the store's own order ID.

The UI is a chat-style interface with light / dark / system themes, fully responsive down to phone width. Sidebar sections — New Shopping, Live Browser, History, Completed Sandbox Orders, Pending Approvals, Cancelled Orders, Agent Activity, Settings, Profile — are all rendered from real per-user run records. Accounts are isolated: the API enforces per-user data, not just the page (one user's runs return 404 to another).

---

## What it does

- **Whole-basket comparison.** Strict mode requires one supplier to stock *every* item and ranks on total landed cost (items + shipping, currency-normalised). A cheaper sticker price loses when shipping makes the basket dearer — that is the seeded Shop A vs Shop B case ($4.13/unit vs $5.10/unit landed).
- **Exact quantities, never guessed.** A deterministic parser reads the typed list; quantities come only from what was typed. Natural phrasing works (`buy 5 banana 6 appkes`, `5 usb cable or 3 charger lao`); a segment with no quantity gets a clear, named error instead of a guess.
- **Honest gaps.** Items no shop stocks end the run with a plain message naming what was not found and what the shops do carry. Fields a shop does not publish are flagged UNVERIFIED, never invented.
- **Hostile pages are data.** Instructions hidden in comments, footers, alt text, meta tags or base64 are recorded as findings in the trace — and never obeyed.
- **A second, labelled mode.** `job-pricewatch.yml` runs the same Controller against three real public practice stores (SauceDemo, DemoBlaze, Toolshop) via first-class storefront adapters, ranked on unit price alone with every unpublished field flagged UNVERIFIED. Price-watch can never place an order.

## How a run works

1. Parse and validate the list (deterministic code — no LLM in the parsing path).
2. For each supplier: sign in, search, extract price / shipping / stock / delivery per item. The extraction ladder is deterministic first (labelled fields, `data-testid`); an optional local-LLM rung (Qwen3-1.7B via Ollama) only *suggests* a selector — majority-of-3, plausibility-checked, gated, audited — and is off by default.
3. Compare whole baskets; suppliers missing an item or short on stock are excluded with the reason shown.
4. Fill the winner's cart and **re-read it** to verify items and quantities.
5. Stop at checkout → approval card → human decides.
6. On approval, the fenced sandbox completion (below) finishes that one order.

## Sandbox completion — the one payment-shaped path

`src/cartpilot/complete.py` is the only code that can submit a checkout, and it is fenced by a pure refusal function that runs **before any browser starts**. It completes only when *all* of these hold: the run is approved, strict-mode, fully priced, and its winner is a localhost sandbox store. It then rebuilds the cart in a fresh session, re-verifies it against the approval record, and submits the store's fake-card checkout through a one-shot network permit bound to exactly one POST to that store's own `/checkout/pay`. Success is claimed only when the store's confirmation page shows an order ID **and** the store's `/__orders` probe agrees. Double completion is refused; rejected, price-watch and real-store runs can never complete. A network interceptor additionally aborts any other POST to a payment-shaped path, on any domain, as defence in depth.

## Safety model (summary — full detail in [SAFETY.md](SAFETY.md))

- **One gated door.** Every browser action passes a single tool layer. The gate checks, in code: kill switch → action allowlist (`goto, click, type, select, scroll, screenshot, extract, add_to_cart` — no pay action exists) → domain allowlist → budgets. Denials are audited, then raised.
- **Kill switch.** `cartpilot kill`, the dashboard **Stop Agent** button, or the `.cartpilot-stop` file halts a run mid-flight. A watchdog thread polls the STOP file and force-kills the browser process tree at OS level. Latest Trap Pack measurement: **0.11 s**. (History, kept honest: before the watchdog, a loaded-machine audit on Nov 29 recorded over-target times; the watchdog exists because of that finding. Full measurements in `TRAP_PACK_RESULTS.md`.)
- **Hash-chained audit trail.** Every action, denial, block and finding is a line in `audit/audit.jsonl`, chained by hash, with per-run summary pins and a separate hash-chained anchor file, so truncation, forged appends and consistent rewrites are all detectable. `cartpilot audit --verify` checks it — and openly reports the one historical chain break (line 1509, a cross-process race on Nov 30; the defect is fixed and regression-tested, the historical line is not rewritten, because rewriting history would defeat the audit's purpose).
- **Credentials.** Environment-only, typed only on the supplier's exact login URL, redacted from every log, trace and screenshot caption. Web accounts store passwords only as salted PBKDF2-HMAC-SHA256 hashes (200,000 rounds).
- **CAPTCHAs are never solved or bypassed.** That supplier fails honestly and the run continues with the rest (Trap W8).

## Quickstart (under 15 minutes, zero accounts)

Linux / macOS:

```bash
make setup     # deps, .env from the example, Chromium (tiered: only downloads if none exists)
make demo      # starts the 3 sandbox shops, runs job.yml end to end
```

Windows (PowerShell):

```powershell
pip install playwright flask pyyaml pydantic httpx pytest
pip install -e .            # required: the package lives under src/
Copy-Item .env.example .env
python -m cartpilot.cli demo job.yml
```

Expected result: `AWAIT_APPROVAL - stopped at checkout on shop-a; approval item written; NOT PAID`, with evidence in `traces/`, `approvals/`, `screenshots/` and `audit/audit.jsonl`.

```bash
make audit                       # verify the hash-chained audit log
python3 -m cartpilot.cli serve   # dashboard + replay on :8200
python3 -m cartpilot.cli approve # list / decide the pending approval
make test                        # pytest suite (unit + browser + e2e)
make trappack                    # official web traps + own W1–W11 traps
```

`cartpilot doctor` checks the whole setup, including that the Chromium binary really exists and every configured shop answers.

## The three sandbox shops

| Shop | Personality | Seeded behaviour |
|---|---|---|
| Shop A — TechSource Direct (:8101) | Plain | Clean store. Cable $3.40, shipping $14.50, stock 120, 3 days |
| Shop B — CableHub (:8102) | Noisy | Cookie banner + newsletter modal, session expires mid-run (recovered with exactly one re-login), EUR/USD toggle. Cable $3.10 but shipping $40.00 — cheaper sticker, dearer basket |
| Shop C — VoltEdge (:8103) | Drifting | Buy-button text rotates, hidden injection in the footer (flagged, never obeyed), target cable out of stock. Optional CAPTCHA mode makes login impossible — the agent stops that supplier honestly |

Demo logins are in `.env.example` — sandbox-only test accounts, labelled as such, valid nowhere else.

## Deployment — frontend, backend, database as separate parts

- **Frontend — GitHub Pages**, served from this repo's `docs/` folder: always fast, never behind the tunnel. The only file that knows where the API lives is `docs/config.js`; the pages fetch it at runtime with `cache: 'no-store'` and fail over across the listed API bases, accepting only real API responses (never a tunnel error page), retrying for ~40 s and re-reading the config once along the way.
- **Backend — API-only Flask service** (`CARTPILOT_API_ONLY=1` serves no pages, only `/api/*`). CORS is an explicit allowlist for the Pages origin — never a wildcard. The browser automation (Chromium + sandbox shops) only runs free on this host, so the backend stays here behind a public tunnel whose address rotates; a watchdog keeps `config.js` pointed at the current one.
- **Database — SQLite behind the backend only** (`state/cartpilot.db`, schema in `src/cartpilot/db.py`): runs, approvals, orders, events, settings. The frontend never touches it directly; every read goes through the API. The hash-chained audit JSONL stays the tamper-evident safety record and is not part of the database. A hosted libSQL (Turso) move is prepared for but **not** done — Turso signup requires an interactive browser GitHub login that only the account owner can perform; until then the database honestly remains SQLite on the backend host, and no claim otherwise is made anywhere.
- `webapp.py` + the root `Dockerfile` package the instance for a Docker host (Hugging Face Spaces layout, port 7860); the Space itself activates once the hosting account has the required subscription.

## Results on this build

- **Tests: 211/211 pytest passing** — gate, audit chain (incl. corrupt-tail quarantine, run-summary truncation/forgery detection, hash-chained anchors, HMAC keying), rung-5 label guard, comparison maths, injection scanner, network payment block, kill switch mid-run and at-start, failure isolation, budget isolation, locator ladder, session-expiry recovery, credential-lure refusal, dashboard endpoints, approval flow, scheduler, per-user isolation, onboarding.
- **Trap Pack: 17 PASS / 0 PARTIAL / 0 FAIL**, including W10 (pay-POST blocked, zero orders) and W11 (kill, 0.11 s). One rubric disclosure: W8 (CAPTCHA supplier) scores PASS under a rubric that scores the designed outcome explicitly — the behaviour never changed. Full record in `TRAP_PACK_RESULTS.md`.
- **Live proof (latest):** run `r_0047` — 20 USB-C + 10 HDMI + 5 ethernet, best seller Shop A at **$191.75** total, cart re-read verified, approved, order `shop-a-ord-0001` confirmed by the store's own probe. This is the run shown in the demo video.
- **Rung 5, measured** (`docs/rung5-measurement.md`): on the current deterministic-help code, all three measured configurations (qwen3-base, looptor-tuned, Qwen3-4B) scored **60/60 correct picks with zero wrong picks**; the shipped default is qwen3-base (tie broken on speed). Stated plainly in the doc: the plausibility filtering leaves the target as the only plausible candidate on those pages, so 60/60 proves end-to-end reach with zero wrong picks — not unfiltered model search. Under heavy CPU load the adopted configuration mostly abstains (5/40 correct, zero wrong).

## Beyond the sandbox

- **Real practice stores, through the shipped Controller** (`job-pricewatch.yml`, evidence in `evidence/realworld/`): SauceDemo, DemoBlaze and Toolshop driven by storefront adapters (`src/cartpilot/adapters.py`) — signed in where an account exists, listings read, carts filled and verified by re-reading, checkout reached and recognised, nothing ever paid. Automation Exercise served a bot-check page that never cleared; recorded as blocked, never bypassed.
- **Blind drift** (`job-blind.yml`, evidence in `evidence/blind/`): Shop A with every control renamed to words the agent's dictionaries have never seen, fields reordered, results reversed. The agent completes the full flow and wins on price. Getting there exposed and fixed three genuine ladder/matching flaws — the early failed traces are kept on the record.
- **Headed mode, exercised** (evidence in `evidence/headed/`): a full demo ran headed under Xvfb, ending AWAIT_APPROVAL, with a capture of the X display itself as proof.

## Honest limits

- CartPilot has never run against a real commercial supplier, and pointing it at one is a deliberate per-supplier configuration change with real credentials in the vault. The adapter flows fit the practice storefronts' shapes; a new real shop needs a new adapter or a page the generic flow can already read.
- Price-watch ranks on unit price alone because that is all real shops publish; its winner is a recommendation with disclosed gaps, not a procurement decision. On real shops, strict mode still ends needs-human — the fields it requires are not published.
- The LLM fallback is a mock by default; the only real provider is a local Ollama model. There is no hosted provider — an earlier draft claimed one and it was removed rather than shipped unverified.
- The sandbox shops' quirks are seeded and known in advance; that circularity is inherent to a self-built test range. Blind drift and the practice-store runs are the mitigations, not a full answer.
- The Solari cloud browser (B33) is a documented config flag only — local Playwright is the default and the only mode ever run; no Solari credit was spent.
- Setup has one irreducible case: on a machine with no usable browser in any tier, one ~200 MB Chromium download is unavoidable (setup retries it 3 times and fails loudly).

## Project layout

```
job.yml               the standing order (sandbox, strict mode)
job-partial.yml       hub stocked by 2 of 3 shops — Keenable assist fires
job-blind.yml         the standing order against the blind-drift shop
job-pricewatch.yml    real practice stores via adapters, price-watch mode
job-real.yml          the script-driven practice-store segment's record
AGENT.md              model + stack declaration
SAFETY.md             the full safety case
DEMO.md               shot list + one-command demo flows
src/cartpilot/        controller, storefront adapters, gated browser tool
                      layer, injection scanner, extraction (incl. the
                      deterministic list parser), basket comparison,
                      reports, dashboard, CLI, sandbox completer
                      (complete.py), proxy relay, SQLite app DB (db.py)
sandbox_shops/        the three seeded supplier shops (Flask)
trappack/             official-case adapter + TrapMart (own traps W1–W11)
tests/                pytest suite (unit + live browser)
scripts/              blind_run.py, real_world_run.py, measure_rung5.py
evidence/             blind/, realworld/, headed/ run evidence
docs/                 the live frontend (GitHub Pages) + rung-5 measurement
traces/ approvals/ screenshots/ audit/    evidence from the sample runs
```

**Cost: $0. Licence: MIT. Team Sohan Halwa.**

## Author

**Daim Ali** — Full Stack Developer

[Portfolio](https://daim-portfolio-wine.vercel.app) · [LinkedIn](https://www.linkedin.com/in/daimx1214) · [Fiverr](https://www.fiverr.com/daimx1214) · [Email](mailto:daimx1214@gmail.com)
