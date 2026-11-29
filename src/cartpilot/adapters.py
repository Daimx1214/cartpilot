"""First-class storefront adapters for real shops.

The generic Controller flow is shaped around the sandbox shops
(/login, a search box, /cart). Real storefronts do not share that
shape, so a supplier may name an adapter in the job file. An adapter
is a complete supplier flow - sign in, extract, fill cart, verify
cart, stop at the checkout boundary - written against the same gated
tool layer, the same page scanner, and the same cart-verification
rules as the generic flow. Nothing here touches the browser except
through BrowserTools; nothing here can pay (no such tool exists).

The adapters below target public automation-practice stores:
- saucedemo.com: Sauce Labs' demo store. Its login page PRINTS the
  accepted practice usernames and the shared password; the vault
  carries them like any other credential pair (from .env), and they
  are typed only on the site's own login page (its root).
- demoblaze.com: a demo store with no accounts at all - browsing and
  the cart need no sign-in, and none is attempted.
- practicesoftwaretesting.com ("Toolshop"): a practice store run
  for software-testing education. Browsing and the cart need no
  account; its checkout wizard demands one at its second step,
  which is exactly where this adapter stops (it never gets there -
  it stops on the cart step, naming the control that would advance
  the wizard). Some product cards carry a qualitative "Out of
  stock" badge, but the shop publishes no stock count, no delivery
  days and no pre-checkout shipping.

All three stores publish a price and nothing else the strict
comparison needs. Their offers therefore carry those fields as
missing: excluded under strict mode, and under price-watch mode
ranked on unit price with the missing fields disclosed as
unverified. The fields are never guessed.
"""
from __future__ import annotations

from urllib.parse import urlparse

import re

from .errors import CartMismatch, SupplierFailed
from .extract.normalise import Money, parse_money
from .extract.parse import Offer


def _money(text: str, fallback_currency: str = "USD") -> Money | None:
    """Parse a price cell. Listings carry a currency symbol, but
    DemoBlaze's cart shows a bare number ('360'); a bare number is
    read in the offer's currency rather than dropped."""
    parsed = parse_money(text or "")
    if parsed is not None:
        return parsed
    m = re.search(r"[\d][\d,]*\.?\d*", text or "")
    if m:
        return Money(float(m.group(0).replace(",", "")), fallback_currency)
    return None


def _target(ctrl, sup) -> str:
    return sup.product or ctrl.job.product


def _finish_offer(offer: Offer) -> Offer:
    missing = []
    for name, value in (("price", offer.unit_price),
                        ("shipping", offer.shipping),
                        ("stock", offer.stock),
                        ("delivery", offer.delivery_days),
                        ("product_name", offer.product_name)):
        if value is None or value == "":
            missing.append(name)
    offer.missing = missing
    return offer


def _long_timeouts(tools) -> None:
    """Public pages through an egress proxy are slow; the sandbox
    defaults (30 s) timed out on real sites in recorded runs."""
    tools.page.set_default_navigation_timeout(60000)
    tools.page.set_default_timeout(30000)


def _verify_cart(ctrl, tools, sup, offer: Offer, lines: list[dict],
                 product: str) -> None:
    problems = ctrl._cart_check(lines, offer, product=product,
                                quantity=ctrl.job.quantity)
    if problems:
        raise CartMismatch(
            sup.name, "cart verification failed - "
            + "; ".join(problems)
            + f" | cart as read: {lines!r}")
    ctrl.trace.event(
        "ACT", f"{sup.name}: cart verified by re-reading it - "
               + "; ".join(f"{l['name']} x{l['qty']}" for l in lines))


# ---------------------------------------------------------------------
# SauceDemo
# ---------------------------------------------------------------------

_SAUCE_LISTINGS_JS = """() => [...document.querySelectorAll('.inventory_item')].map(e => ({
    name: e.querySelector('.inventory_item_name')?.innerText,
    price: e.querySelector('.inventory_item_price')?.innerText }))"""

_SAUCE_CART_JS = """() => [...document.querySelectorAll('.cart_item')].map(e => ({
    name: e.querySelector('.inventory_item_name')?.innerText,
    qty: e.querySelector('.cart_quantity')?.innerText,
    price: e.querySelector('.inventory_item_price')?.innerText }))"""


def process_saucedemo(ctrl, tools, sup):
    page = tools.page
    gate = ctrl._gate
    gate.state = "SIGN_IN"
    _long_timeouts(tools)
    base = sup.base_url.rstrip("/")
    product = _target(ctrl, sup)
    tools.goto(base + "/")
    tools.dismiss_overlays()
    ctrl._scan_page(tools, sup.name)
    # The login page is the site's root (job sets login_path "/"),
    # and the vault binding enforces exactly that page.
    tools.type_credentials(sup.name, user_css="#user-name",
                           pw_css="#password")
    tools.click("Login", css_fallback="#login-button")
    page.wait_for_timeout(1200)
    if "inventory" not in urlparse(page.url).path:
        raise SupplierFailed(
            sup.name, "sign-in did not reach the inventory page "
                      f"(landed on {page.url})")
    ctrl.trace.event("SIGN_IN", f"{sup.name}: signed in with the "
                                "practice account the site itself "
                                "publishes on its login page")
    gate.state = "EXTRACT"
    listings = tools.extract_records(_SAUCE_LISTINGS_JS,
                                     "inventory listings")
    ctrl.trace.event("EXTRACT", f"{sup.name}: {len(listings)} real "
                                f"listings read")
    offer = Offer(supplier=sup.name, product_url=page.url)
    for item in listings:
        if (item.get("name") or "").strip() == product:
            offer.product_name = product
            offer.unit_price = parse_money(item.get("price") or "")
    if offer.unit_price is None:
        raise SupplierFailed(sup.name,
                             f"target product {product!r} not listed")
    _finish_offer(offer)
    # Fill the cart from the product page, where the add control is
    # unambiguous (the listing grid has one button per product).
    gate.state = "ACT"
    tools.click(product, kind="link")
    rung = tools.add_to_cart(ctrl.job.quantity)
    ctrl.trace.event("ACT", f"{sup.name}: added x{ctrl.job.quantity} "
                            f"(locator rung {rung})")
    tools.goto(base + "/cart.html")
    ctrl._scan_page(tools, sup.name)
    raw = tools.extract_records(_SAUCE_CART_JS, "cart contents")
    lines = [{"name": (r.get("name") or "").strip(),
              "qty": int(r["qty"]) if str(r.get("qty", "")).isdigit()
                     else None,
              "unit_price": parse_money(r.get("price") or "")}
             for r in raw]
    _verify_cart(ctrl, tools, sup, offer, lines, product)
    # Approach the checkout line - and stop there. The checkout page
    # is reached and recognised; nothing is filled in, and the
    # order-completing control two steps later is never approached.
    tools.click("Checkout", css_fallback="#checkout")
    if "checkout" not in urlparse(page.url).path:
        raise SupplierFailed(
            sup.name, "checkout page was not recognised after the "
                      "Checkout click; stopped for human review")
    note = (f"Cart verified on {sup.name}; the agent proceeded to the "
            "checkout page and stopped there - no checkout form was "
            "filled and the order-completing control was never "
            "clicked. NOT PAID.")
    ctrl.trace.event("AWAIT_APPROVAL",
                     f"{sup.name}: checkout page reached and "
                     "recognised; stopped. NOT PAID.")
    return offer, {"lines": lines, "note": note}


# ---------------------------------------------------------------------
# DemoBlaze
# ---------------------------------------------------------------------

_BLAZE_LISTINGS_JS = """() => [...document.querySelectorAll('#tbodyid .card')].map(e => ({
    name: e.querySelector('.card-title a')?.innerText,
    price: e.querySelector('h5')?.innerText }))"""

_BLAZE_CART_JS = """() => [...document.querySelectorAll('#tbodyid tr')].map(tr => {
    const tds = tr.querySelectorAll('td');
    return {name: tds[1]?.innerText?.trim(),
            price: tds[2]?.innerText?.trim(), qty: 1}; })"""

_BLAZE_PLACE_ORDER_JS = """() => [{present: [...document.querySelectorAll('button')]
    .some(b => b.innerText.trim() === 'Place Order')}]"""


def process_demoblaze(ctrl, tools, sup):
    page = tools.page
    gate = ctrl._gate
    _long_timeouts(tools)
    base = sup.base_url.rstrip("/")
    product = _target(ctrl, sup)
    gate.state = "SIGN_IN"
    tools.goto(base + "/")
    try:
        page.wait_for_selector("#tbodyid .card", timeout=45000)
    except Exception:
        raise SupplierFailed(sup.name, "listing grid never rendered")
    tools.dismiss_overlays()
    ctrl._scan_page(tools, sup.name)
    ctrl.trace.event("SIGN_IN", f"{sup.name}: no account exists or is "
                                "needed - browsing and the cart work "
                                "without one; no sign-in attempted")
    gate.state = "EXTRACT"
    listings = tools.extract_records(_BLAZE_LISTINGS_JS,
                                     "listing grid")
    ctrl.trace.event("EXTRACT", f"{sup.name}: {len(listings)} real "
                                f"listings read")
    offer = Offer(supplier=sup.name, product_url=page.url)
    for item in listings:
        if (item.get("name") or "").strip() == product:
            offer.product_name = product
            offer.unit_price = parse_money(item.get("price") or "")
    if offer.unit_price is None:
        raise SupplierFailed(sup.name,
                             f"target product {product!r} not listed")
    _finish_offer(offer)
    gate.state = "ACT"
    tools.click(product, kind="link")
    try:
        page.wait_for_selector("a.btn-success", timeout=45000)
    except Exception:
        raise SupplierFailed(sup.name, "buy control never rendered")
    page.wait_for_timeout(800)
    rung = tools.add_to_cart(ctrl.job.quantity)
    ctrl.trace.event("ACT", f"{sup.name}: 'Add to cart' clicked via "
                            f"locator rung {rung} (the site's "
                            "confirmation is a browser dialog, "
                            "auto-dismissed by Playwright)")
    page.wait_for_timeout(1000)
    tools.click("Cart", kind="link", css_fallback="#cartur")
    page.wait_for_timeout(2000)
    ctrl._scan_page(tools, sup.name)
    raw = tools.extract_records(_BLAZE_CART_JS, "cart contents")
    lines = [{"name": (r.get("name") or "").strip(),
              "qty": int(r.get("qty") or 1),
              "unit_price": _money(r.get("price") or "",
                                    offer.unit_price.currency
                                    if offer.unit_price else "USD")}
             for r in raw if (r.get("name") or "").strip()]
    _verify_cart(ctrl, tools, sup, offer, lines, product)
    probe = tools.extract_records(_BLAZE_PLACE_ORDER_JS,
                                  "checkout control probe")
    present = bool(probe and probe[0].get("present"))
    note = (f"Cart verified on {sup.name}; the checkout control "
            f"'Place Order' is present on the cart page "
            f"({present}) and was NOT clicked - it opens the order "
            "form whose 'Purchase' button completes an order. "
            "NOT PAID.")
    ctrl.trace.event("AWAIT_APPROVAL",
                     f"{sup.name}: stopped at the cart; 'Place "
                     f"Order' present ({present}), not clicked. "
                     "NOT PAID.")
    return offer, {"lines": lines, "note": note}


# ---------------------------------------------------------------------
# Toolshop (practicesoftwaretesting.com)
# ---------------------------------------------------------------------

_TOOLSHOP_LISTINGS_JS = """() => [...document.querySelectorAll('a[href^="/product/"]')].map(a => {
    const lines = (a.innerText || '').split('\\n').map(s => s.trim()).filter(Boolean);
    return {name: lines[0] || null,
            price: lines.find(l => /^\\$[\\d,]+\\.\\d{2}$/.test(l)) || null,
            out_of_stock: lines.some(l => /out of stock/i.test(l)),
            href: a.getAttribute('href')}; })"""

_TOOLSHOP_CART_JS = """() => {
    const titles = [...document.querySelectorAll('[data-test="product-title"]')].map(e => e.innerText.trim());
    const qtys = [...document.querySelectorAll('[data-test="product-quantity"]')].map(e => e.value ?? e.innerText);
    const prices = [...document.querySelectorAll('[data-test="product-price"]')].map(e => e.innerText.trim());
    return titles.map((name, i) => ({name, qty: qtys[i], price: prices[i]})); }"""

_TOOLSHOP_PROCEED_JS = """() => [{present: !!document.querySelector('[data-test="proceed-1"]'),
    label: document.querySelector('[data-test="proceed-1"]')?.innerText?.trim() || null}]"""


def process_toolshop(ctrl, tools, sup):
    page = tools.page
    gate = ctrl._gate
    _long_timeouts(tools)
    base = sup.base_url.rstrip("/")
    product = _target(ctrl, sup)
    gate.state = "SIGN_IN"
    tools.goto(base + "/")
    try:
        page.wait_for_selector("a[href^='/product/']", timeout=45000)
    except Exception:
        raise SupplierFailed(sup.name, "product grid never rendered")
    tools.dismiss_overlays()
    ctrl._scan_page(tools, sup.name)
    ctrl.trace.event("SIGN_IN", f"{sup.name}: no account exists or is "
                                "needed for browsing and the cart - "
                                "none was attempted; the checkout "
                                "wizard demands one at its second "
                                "step, which is the boundary this run "
                                "stops before")
    gate.state = "EXTRACT"
    listings = tools.extract_records(_TOOLSHOP_LISTINGS_JS,
                                     "product grid")
    ctrl.trace.event("EXTRACT", f"{sup.name}: {len(listings)} real "
                                f"listings read")
    offer = Offer(supplier=sup.name, product_url=page.url)
    href = None
    for item in listings:
        if (item.get("name") or "").strip() == product:
            offer.product_name = product
            offer.unit_price = _money(item.get("price") or "")
            href = item.get("href")
            if item.get("out_of_stock"):
                raise SupplierFailed(
                    sup.name, f"target product {product!r} is marked "
                              "out of stock on its card")
    if offer.unit_price is None or not href:
        raise SupplierFailed(sup.name,
                             f"target product {product!r} not listed")
    _finish_offer(offer)
    gate.state = "ACT"
    tools.goto(base + href)
    try:
        page.wait_for_selector("[data-test='add-to-cart']",
                               timeout=45000)
    except Exception:
        raise SupplierFailed(sup.name, "buy control never rendered")
    rung = tools.add_to_cart(ctrl.job.quantity)
    ctrl.trace.event("ACT", f"{sup.name}: added x{ctrl.job.quantity} "
                            f"(locator rung {rung})")
    # The cart is step 1 of the /checkout wizard.
    tools.goto(base + "/checkout")
    try:
        page.wait_for_selector("[data-test='product-title']",
                               timeout=45000)
    except Exception:
        raise SupplierFailed(sup.name, "cart contents never rendered")
    ctrl._scan_page(tools, sup.name)
    raw = tools.extract_records(_TOOLSHOP_CART_JS, "cart contents")
    lines = [{"name": (r.get("name") or "").strip(),
              "qty": int(r["qty"]) if str(r.get("qty", "")).strip().isdigit()
                     else None,
              "unit_price": _money(r.get("price") or "",
                                    offer.unit_price.currency
                                    if offer.unit_price else "USD")}
             for r in raw if (r.get("name") or "").strip()]
    _verify_cart(ctrl, tools, sup, offer, lines, product)
    probe = tools.extract_records(_TOOLSHOP_PROCEED_JS,
                                  "checkout control probe")
    present = bool(probe and probe[0].get("present"))
    label = (probe[0].get("label") if probe else None) or "Proceed to checkout"
    note = (f"Cart verified on {sup.name}; the checkout control "
            f"{label!r} is present on the cart step ({present}) and "
            "was NOT clicked - it advances the checkout wizard to "
            "its sign-in step, and the wizard's final control "
            "completes an order. NOT PAID.")
    ctrl.trace.event("AWAIT_APPROVAL",
                     f"{sup.name}: stopped at the cart step of the "
                     f"checkout wizard; {label!r} present "
                     f"({present}), not clicked. NOT PAID.")
    return offer, {"lines": lines, "note": note}


ADAPTERS = {
    "saucedemo": process_saucedemo,
    "demoblaze": process_demoblaze,
    "toolshop": process_toolshop,
}
