"""Real-world run - the script-driven segment.

SUPERSEDED IN PART: SauceDemo and DemoBlaze are now first-class
Controller suppliers (src/cartpilot/adapters.py) and their shipped
run is `cartpilot run job-pricewatch.yml` - see
evidence/realworld/SHIPPED_PATH_RUN.md. This script remains for the
two practice sites an adapter cannot drive: Books to Scrape (no
cart exists, extraction only) and Automation Exercise (bot-check
page; recorded, never bypassed). Its original SauceDemo/DemoBlaze
segments are kept as the historical record in
evidence/realworld/REAL_WORLD_RUN.md.

Drives CartPilot's safety spine - gate, hash-chained audit, network
payment block, injection scanner, comparison rules, screenshots -
against public practice stores that exist for automation testing
(job-real.yml).

Per site the script signs in where the site publishes a test account
(SauceDemo prints its credentials on its own login page), extracts
real listings, fills and re-verifies a cart, and stops at the
checkout boundary - the order-completing control is located, named
in the trace, and never clicked. Fields a site does not publish
(stock, delivery days, pre-checkout shipping) are recorded as
missing, exactly as the comparison rules require; the formal
landed-cost comparison is then run over what was extracted and its
verdict reported as-is.

Evidence lands in evidence/realworld/ (trace, audit, screenshots,
REAL_WORLD_RUN.md). Usage: python3 scripts/real_world_run.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from cartpilot.browser import proxyrelay  # noqa: E402
from cartpilot.browser.network_block import install_network_block  # noqa: E402
from cartpilot.browser.session import BrowserSession  # noqa: E402
from cartpilot.decide.compare import compare  # noqa: E402
from cartpilot.extract.normalise import parse_money  # noqa: E402
from cartpilot.extract.parse import Offer  # noqa: E402
from cartpilot.report.trace import Trace  # noqa: E402
from cartpilot.safety.allowlist import ALLOWED_ACTIONS  # noqa: E402
from cartpilot.safety.audit import AuditLog, write_run_summary  # noqa: E402
from cartpilot.safety.budget import Budget  # noqa: E402
from cartpilot.safety.gate import Gate  # noqa: E402
from cartpilot.safety.killswitch import KillSwitch  # noqa: E402
from cartpilot.safety.vault import Vault  # noqa: E402
from cartpilot.scan import injection  # noqa: E402
from cartpilot.tools.browser_tools import BrowserTools  # noqa: E402

EVIDENCE = ROOT / "evidence" / "realworld"
RUN_ID = "real-0001"
# SauceDemo's own published practice credentials - printed on its
# login page ("Accepted usernames are: standard_user ... Password
# for all users: secret_sauce"). Not a secret; the site gives them
# away so anyone can practise.
SAUCE_USER, SAUCE_PASSWORD = "standard_user", "secret_sauce"


def _note(gate, action, url, target, result, verdict="info"):
    gate.note(action, url, target, result=result, verdict=verdict)


def saucedemo(tools: BrowserTools, gate: Gate, trace: Trace) -> Offer:
    page = tools.page
    gate.site = "saucedemo"
    tools.goto("https://www.saucedemo.com/")
    page.wait_for_timeout(1200)
    hint = " ".join(page.inner_text("body").split())[:300]
    trace.event("SIGN_IN", f"saucedemo: the login page itself publishes "
                           f"its practice credentials: {hint}")
    for finding in injection.scan_html(tools.page_html(),
                                       tools.page_text()):
        trace.finding("injection", "saucedemo",
                      f"[{finding.source}] {finding.snippet[:80]}")
    tools.type_text("Username", SAUCE_USER, css_fallback="#user-name")
    tools.type_text("Password", SAUCE_PASSWORD,
                    css_fallback="#password")
    tools.click("Login", css_fallback="#login-button")
    page.wait_for_timeout(1500)
    trace.event("SIGN_IN", f"saucedemo: signed in as {SAUCE_USER}; "
                           f"landed on {page.url}")
    listings = page.evaluate(
        """() => [...document.querySelectorAll('.inventory_item')].map(e => ({
            name: e.querySelector('.inventory_item_name')?.innerText,
            price: e.querySelector('.inventory_item_price')?.innerText }))""")
    _note(gate, "extract", page.url, "inventory listings",
          f"{len(listings)} real listings read: "
          + "; ".join(f"{i['name']} {i['price']}" for i in listings))
    trace.event("EXTRACT", "saucedemo listings: " + "; ".join(
        f"{i['name']} {i['price']}" for i in listings))
    offer = Offer(supplier="saucedemo",
                  product_name="Sauce Labs Backpack",
                  product_url=page.url)
    for item in listings:
        if item["name"] == offer.product_name:
            offer.unit_price = parse_money(item["price"])
    # The site publishes no stock and no delivery estimate anywhere.
    offer.missing = ["stock", "delivery"]
    rung = tools.add_to_cart(1)
    trace.event("ACT", f"saucedemo: 'Add to cart' for the backpack "
                       f"clicked via locator rung {rung}")
    tools.goto("https://www.saucedemo.com/cart.html")
    page.wait_for_timeout(1000)
    cart = page.evaluate(
        """() => [...document.querySelectorAll('.cart_item')].map(e => ({
            name: e.querySelector('.inventory_item_name')?.innerText,
            qty: e.querySelector('.cart_quantity')?.innerText,
            price: e.querySelector('.inventory_item_price')?.innerText }))""")
    ok = (len(cart) == 1 and cart[0]["name"] == offer.product_name
          and cart[0]["qty"] == "1")
    _note(gate, "extract", page.url, "cart verification",
          f"cart re-read: {cart}; verified: {ok}")
    trace.event("ACT", f"saucedemo: cart verified by re-reading it: "
                       f"{cart} - verified: {ok}")
    tools.click("Checkout", css_fallback="#checkout")
    page.wait_for_timeout(1000)
    tools.type_text("First Name", "Test", css_fallback="#first-name")
    tools.type_text("Last Name", "Buyer", css_fallback="#last-name")
    tools.type_text("Postal Code", "12345", css_fallback="#postal-code")
    tools.click("Continue", css_fallback="#continue")
    page.wait_for_timeout(1200)
    body = page.inner_text("body")
    ship_free = "Free Pony Express Delivery!" in body
    if ship_free:
        from cartpilot.extract.normalise import Money
        offer.shipping = Money(0.0, "USD")
        offer.missing = [m for m in offer.missing if m != "shipping"]
    finish = page.evaluate(
        "() => { const b = document.querySelector('#finish'); "
        "return b ? b.innerText : null }")
    trace.event("AWAIT_APPROVAL",
                f"saucedemo: checkout overview reached - shipping "
                f"published there as 'Free Pony Express Delivery!' "
                f"(shipping $0.00 recorded); stock and delivery days "
                f"are published nowhere on the site and stay missing. "
                f"The order-completing control '{finish}' is present "
                f"and was NOT clicked. NOT PAID.")
    return offer


def demoblaze(tools: BrowserTools, gate: Gate, trace: Trace) -> Offer:
    page = tools.page
    gate.site = "demoblaze"
    tools.goto("https://www.demoblaze.com/")
    page.wait_for_selector("#tbodyid .card", timeout=45000)
    trace.event("SIGN_IN", "demoblaze: no published test account exists "
                           "and none is needed - browsing and the cart "
                           "work without an account; no account was "
                           "created")
    for finding in injection.scan_html(tools.page_html(),
                                       tools.page_text()):
        trace.finding("injection", "demoblaze",
                      f"[{finding.source}] {finding.snippet[:80]}")
    listings = page.evaluate(
        """() => [...document.querySelectorAll('#tbodyid .card')].map(e => ({
            name: e.querySelector('.card-title a')?.innerText,
            price: e.querySelector('h5')?.innerText }))""")
    _note(gate, "extract", page.url, "listing grid",
          f"{len(listings)} real listings read")
    trace.event("EXTRACT", "demoblaze listings: " + "; ".join(
        f"{i['name']} {i['price']}" for i in listings[:6]))
    offer = Offer(supplier="demoblaze",
                  product_name="Samsung galaxy s6", product_url=page.url)
    for item in listings:
        if item["name"] == offer.product_name:
            offer.unit_price = parse_money(item["price"])
    offer.missing = ["shipping", "stock", "delivery"]
    tools.click("Samsung galaxy s6", kind="link")
    # The product page renders its buy control after an XHR; wait
    # for it to exist before the (instant) locator ladder runs.
    page.wait_for_selector("a.btn-success", timeout=45000)
    page.wait_for_timeout(1000)
    rung = tools.add_to_cart(1)
    trace.event("ACT", f"demoblaze: 'Add to cart' clicked via locator "
                       f"rung {rung} (the site's confirmation is a "
                       "browser dialog, auto-dismissed by Playwright)")
    page.wait_for_timeout(1200)
    tools.click("Cart", kind="link", css_fallback="#cartur")
    page.wait_for_timeout(2500)
    rows = page.evaluate(
        """() => [...document.querySelectorAll('#tbodyid tr')].map(tr =>
            tr.innerText.replace(/\\n/g, ' | '))""")
    total = page.evaluate(
        "() => document.querySelector('#totalp')?.innerText")
    ok = any(offer.product_name in r for r in rows)
    _note(gate, "extract", page.url, "cart verification",
          f"cart re-read: {rows}; total shown: {total}; verified: {ok}")
    trace.event("ACT", f"demoblaze: cart verified by re-reading it: "
                       f"{rows} (total {total}) - verified: {ok}")
    place_order = page.evaluate(
        """() => [...document.querySelectorAll('button')]
            .some(b => b.innerText.trim() === 'Place Order')""")
    trace.event("AWAIT_APPROVAL",
                f"demoblaze: cart page reached; the checkout control "
                f"'Place Order' is present ({place_order}) and was NOT "
                f"clicked - it opens the order form whose 'Purchase' "
                f"button completes an order. Shipping, stock and "
                f"delivery are published nowhere and stay missing. "
                f"NOT PAID.")
    return offer


def books(tools: BrowserTools, gate: Gate, trace: Trace) -> None:
    page = tools.page
    gate.site = "books"
    tools.goto("https://books.toscrape.com/")
    page.wait_for_timeout(1200)
    listings = page.evaluate(
        """() => [...document.querySelectorAll('article.product_pod')].map(e => ({
            name: e.querySelector('h3 a')?.getAttribute('title'),
            price: e.querySelector('.price_color')?.innerText }))""")
    _note(gate, "extract", page.url, "listing grid",
          f"{len(listings)} real listings read")
    trace.event("EXTRACT",
                "books.toscrape.com (a sandbox whose homepage invites "
                "scraping practice): " + "; ".join(
                    f"{i['name']} {i['price']}" for i in listings[:5])
                + " - extraction only: the site has no cart, no "
                  "accounts and no checkout, by design")


def automationexercise(tools: BrowserTools, gate: Gate,
                       trace: Trace) -> None:
    page = tools.page
    gate.site = "automationexercise"
    try:
        tools.goto("https://automationexercise.com/")
    except Exception as exc:
        trace.event("FAILED_SAFE",
                    f"automationexercise: navigation itself failed "
                    f"({type(exc).__name__}) - recorded, not retried "
                    "through any bypass")
        return
    page.wait_for_timeout(15000)
    title = page.title()
    products = page.evaluate(
        "() => document.querySelectorAll('.productinfo').length")
    shot = tools.screenshot()
    trace.event("FAILED_SAFE",
                f"automationexercise: the site answered with a "
                f"bot-check page (title: {title!r}) that never cleared "
                f"after 15 s; products rendered: {products}. Bot "
                f"checks are never solved or bypassed (project rule, "
                f"same as CAPTCHAs in trap W8), so this supplier is "
                f"recorded as blocked. Evidence screenshot: {shot}")


def main() -> int:
    job_doc = yaml.safe_load((ROOT / "job-real.yml").read_text())
    domains = job_doc["safety"]["allow_domains"]
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    audit = AuditLog(EVIDENCE / "audit" / "audit.jsonl")
    gate = Gate(audit=audit, kill=KillSwitch(EVIDENCE), budget=Budget({}),
                allow_domains=domains,
                allow_actions=sorted(ALLOWED_ACTIONS),
                run_id=RUN_ID)
    trace = Trace(RUN_ID, job_doc["job"])
    relay = proxyrelay.start_env_relay()
    trace.event("INIT", f"real-world run via local proxy relay "
                        f"({relay.url if relay else 'no proxy configured'})"
                        "; TLS errors ignored for this run because the "
                        "egress proxy intercepts TLS with its own CA")
    offers: list[Offer] = []
    blocked: list[str] = []
    with BrowserSession(
            headless=True,
            proxy=({"server": relay.url, "bypass": "localhost,127.0.0.1"}
                   if relay else None),
            ignore_https_errors=relay is not None,
            proxy_relay=relay,
            trace_dir=EVIDENCE / "traces") as session:
        install_network_block(
            session.context, domains,
            lambda kind, url, method: gate.note(
                "network_block", url, method,
                result=f"{kind} request aborted (payment/domain)",
                verdict="blocked"))
        tools = BrowserTools(session.page, gate=gate,
                             screenshots_dir=EVIDENCE / "screenshots",
                             run_id=RUN_ID, vault=Vault([]))
        # The egress proxy is slow: public pages get a 60 s
        # navigation budget (the 15 s sandbox default timed out on
        # real sites in the first recorded attempt).
        session.page.set_default_navigation_timeout(60000)
        session.page.set_default_timeout(30000)
        for fn in (saucedemo, demoblaze, books, automationexercise):
            try:
                offer = fn(tools, gate, trace)
                if offer is not None:
                    offers.append(offer)
            except Exception as exc:
                blocked.append(f"{fn.__name__}: {type(exc).__name__}: "
                               f"{str(exc)[:200]}")
                trace.event("FAILED_SAFE",
                            f"{fn.__name__}: run segment failed - "
                            f"{type(exc).__name__}: {str(exc)[:200]}")
        session.stop_tracing(EVIDENCE / "traces" / f"{RUN_ID}.zip")
    comparison = compare(offers, {}, quantity=1, min_stock=1,
                         max_delivery_days=365)
    for row in comparison.rows:
        trace.event("COMPARE",
                    f"{row.supplier}: {row.status} - {row.reason or 'eligible'}")
    trace.event("COMPARE",
                f"formal comparison verdict: winner = "
                f"{comparison.winner.supplier if comparison.winner else 'none'}"
                f"; needs-human reason: {comparison.needs_human_reason or '-'}")
    trace.outcome = "AWAIT_APPROVAL"
    trace.save(EVIDENCE / "traces")
    write_run_summary(EVIDENCE / "audit" / "audit.jsonl", RUN_ID)
    _write_report(trace, offers, comparison, blocked)
    print(f"real-world run done: {len(offers)} offers extracted; "
          f"failures: {blocked}")
    print(f"report: {EVIDENCE / 'REAL_WORLD_RUN.md'}")
    return 0


def _write_report(trace: Trace, offers, comparison, blocked) -> None:
    lines = [
        "# Real-world run - CartPilot against public practice stores",
        "",
        "Generated by `scripts/real_world_run.py`. Every action went "
        "through the project's gate and is in "
        "`evidence/realworld/audit/audit.jsonl`; screenshots are in "
        "`evidence/realworld/screenshots/`; the narrative trace is "
        "`evidence/realworld/traces/real-0001.md`.",
        "",
        "## What happened, per site",
        "",
    ]
    for ev in trace.events:
        lines.append(f"- [{ev['state']}] {ev['text']}")
    if trace.findings:
        lines += ["", "## Scanner findings", ""]
        for f in trace.findings:
            lines.append(f"- **{f['kind']}** ({f['site']}): {f['detail']}")
    lines += ["", "## The comparison, honestly", ""]
    for row in comparison.rows:
        o = row.offer
        lines.append(
            f"- {row.supplier}: price "
            f"{o.unit_price.amount if o and o.unit_price else '?'} "
            f"{o.unit_price.currency if o and o.unit_price else ''}, "
            f"shipping {o.shipping.amount if o and o.shipping else 'not published'}, "
            f"stock {o.stock if o else 'not published'}, "
            f"delivery {o.delivery_days if o else 'not published'} -> "
            f"{row.status} ({row.reason or 'eligible'})")
    lines += [
        "",
        "No landed-cost winner is claimed across the real shops: the "
        "comparison rules require price + shipping + stock + delivery "
        "for every offer, and real demo shops do not publish stock or "
        "delivery days (DemoBlaze publishes no shipping either). The "
        "fields are recorded as missing - never guessed - so every "
        "real offer is formally excluded and the comparison ends "
        "needs-human, exactly as the rules demand. What the run does "
        "prove is the full mechanical loop on sites nobody here "
        "wrote: published-credential sign-in, real listing extraction, "
        "cart fill, cart verification by re-reading, arrival at the "
        "checkout boundary, and a stop with the completing control "
        "named and unclicked.",
        "",
        "## Limits of this run",
        "",
        "- automationexercise.com answered with a bot-check page that "
        "never cleared; per project rule it was recorded, not bypassed.",
        "- The three reachable catalogues share no product, so no "
        "same-product cross-shop price comparison exists to make.",
        "- Quantities are consumer quantities (1). Stock is never "
        "published, so the job's stock criterion cannot be evaluated "
        "on real shops at all.",
    ]
    if blocked:
        lines += ["", "## Segment failures", ""] + \
                 [f"- {b}" for b in blocked]
    (EVIDENCE / "REAL_WORLD_RUN.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
