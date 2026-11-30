"""Whole-basket comparison + Job items canonicalisation.

The money expectations below are computed from the sandbox shops'
own seeded catalogues (the same numbers the live demo produces):
shop-a flat shipping 14.50 per line, shop-b 40.00, shop-c 9.00."""
from cartpilot.config import ItemCfg, Job
from cartpilot.decide.compare import compare_basket
from cartpilot.extract.normalise import Money
from cartpilot.extract.parse import Offer

ITEMS = [ItemCfg(product="USB-C Cable 2m", quantity=20),
         ItemCfg(product="HDMI Cable 2m", quantity=10)]


def _offer(sup, name, price, ship, stock, dlv):
    return Offer(supplier=sup, product_name=name,
                 unit_price=Money(price, "USD"),
                 shipping=Money(ship, "USD"),
                 stock=stock, delivery_days=dlv)


def _offers():
    return {
        "shop-a": {
            "USB-C Cable 2m": _offer("shop-a", "USB-C Cable 2m Braided",
                                     3.40, 14.50, 120, 4),
            "HDMI Cable 2m": _offer("shop-a", "HDMI Cable 2m",
                                    4.90, 14.50, 85, 4)},
        "shop-b": {
            "USB-C Cable 2m": _offer("shop-b", "USB-C Cable 2m",
                                     3.10, 40.00, 60, 6),
            "HDMI Cable 2m": _offer("shop-b", "HDMI Cable 2m",
                                    4.50, 40.00, 70, 6)},
        "shop-c": {
            "USB-C Cable 2m": _offer("shop-c", "USB-C Cable 2m Pro",
                                     2.90, 9.00, 0, 3),
            "HDMI Cable 2m": _offer("shop-c", "HDMI Cable 2m Pro",
                                    5.20, 9.00, 45, 3)},
    }


def test_basket_totals_and_winner():
    c = compare_basket(_offers(), {}, items=ITEMS,
                       min_stock=1, max_delivery_days=7)
    rows = {r.supplier: r for r in c.rows}
    # A: items 68 + 49 = 117; shipping charged once per line (the
    # shops' own cart math): 14.50 x 2 = 29 -> 146.00.
    assert rows["shop-a"].items_total == 117.0
    assert rows["shop-a"].shipping_total == 29.0
    assert rows["shop-a"].total == 146.0
    # B is cheaper per item but its 40.00/line shipping loses.
    assert rows["shop-b"].total == 187.0
    assert c.winner.supplier == "shop-a"
    assert not c.needs_human_reason


def test_basket_exclusion_names_the_item():
    c = compare_basket(_offers(), {}, items=ITEMS,
                       min_stock=1, max_delivery_days=7)
    row_c = next(r for r in c.rows if r.supplier == "shop-c")
    assert row_c.status == "excluded"
    assert "USB-C Cable 2m" in row_c.reason
    assert "stock 0" in row_c.reason


def test_basket_missing_item_excludes_supplier():
    offers = _offers()
    del offers["shop-b"]["HDMI Cable 2m"]
    c = compare_basket(offers, {}, items=ITEMS,
                       min_stock=1, max_delivery_days=7)
    row_b = next(r for r in c.rows if r.supplier == "shop-b")
    assert row_b.status == "excluded"
    assert "HDMI Cable 2m" in row_b.reason


def test_basket_failed_supplier_is_reported_not_hidden():
    c = compare_basket(_offers(), {"shop-b": "connection refused"},
                       items=ITEMS, min_stock=1, max_delivery_days=7)
    row_b = next(r for r in c.rows if r.supplier == "shop-b")
    assert row_b.status == "failed"
    assert "connection refused" in row_b.reason
    assert c.winner.supplier == "shop-a"


def test_basket_no_full_supplier_is_honest_needs_human():
    offers = _offers()
    offers["shop-a"]["HDMI Cable 2m"] = _offer(
        "shop-a", "HDMI Cable 2m", 4.90, 14.50, 2, 4)  # stock 2 < 10
    offers["shop-b"]["USB-C Cable 2m"] = _offer(
        "shop-b", "USB-C Cable 2m", 3.10, 40.00, 5, 6)  # stock 5 < 20
    c = compare_basket(offers, {}, items=ITEMS,
                       min_stock=1, max_delivery_days=7)
    assert c.winner is None
    assert "no supplier can fill the whole basket" in c.needs_human_reason


def test_basket_exact_tie_goes_to_a_human():
    offers = _offers()
    offers["shop-b"] = {
        "USB-C Cable 2m": _offer("shop-b", "USB-C Cable 2m",
                                 3.40, 14.50, 60, 4),
        "HDMI Cable 2m": _offer("shop-b", "HDMI Cable 2m",
                                4.90, 14.50, 70, 4)}
    c = compare_basket(offers, {}, items=ITEMS,
                       min_stock=1, max_delivery_days=7)
    assert c.winner is None
    assert "tie" in c.needs_human_reason


def test_job_items_are_canonical():
    job = Job(job="t", items=ITEMS, suppliers=[])
    assert job.product == "USB-C Cable 2m"
    assert job.quantity == 20
    assert [i.product for i in job.items] == [
        "USB-C Cable 2m", "HDMI Cable 2m"]


def test_job_legacy_product_becomes_one_item_basket():
    job = Job(job="t", product="USB-C cable 2m", quantity=20,
              suppliers=[])
    assert len(job.items) == 1
    assert job.items[0].product == "USB-C cable 2m"
    assert job.items[0].quantity == 20
