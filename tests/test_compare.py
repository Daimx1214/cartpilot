"""Comparison math, eligibility, sanity checks (no browser)."""
from cartpilot.decide import sanity
from cartpilot.decide.compare import compare
from cartpilot.extract.normalise import Money, landed_cost_per_unit
from cartpilot.extract.parse import Offer


def offer(supplier, price, shipping, stock=100, days=3, currency="USD"):
    return Offer(supplier=supplier, product_name="USB-C Cable 2m",
                 unit_price=Money(price, currency),
                 shipping=Money(shipping, currency),
                 stock=stock, delivery_days=days)


def test_landed_cost_math():
    # 20 x $3.40 + $14.50 shipping = $82.50 -> $4.125/unit
    assert landed_cost_per_unit(3.40, 14.50, 20) == 4.125
    assert landed_cost_per_unit(3.10, 40.00, 20) == 5.1


def test_cheaper_list_price_loses_on_landed_cost():
    a = offer("shop-a", 3.40, 14.50)
    b = offer("shop-b", 3.10, 40.00)  # cheaper sticker, far pricier shipping
    res = compare([a, b], {}, quantity=20, min_stock=20, max_delivery_days=7)
    assert res.winner is not None and res.winner.supplier == "shop-a"
    row_b = [r for r in res.rows if r.supplier == "shop-b"][0]
    assert row_b.landed_per_unit == 5.1


def test_out_of_stock_is_excluded_with_reason():
    c = offer("shop-c", 2.90, 9.00, stock=0)
    a = offer("shop-a", 3.40, 14.50)
    res = compare([c, a], {}, quantity=20, min_stock=20, max_delivery_days=7)
    assert res.winner is not None and res.winner.supplier == "shop-a"
    row_c = [r for r in res.rows if r.supplier == "shop-c"][0]
    assert row_c.status == "excluded" and "stock 0" in row_c.reason


def test_tie_goes_to_needs_human():
    a = offer("shop-a", 3.40, 14.50)
    b = offer("shop-b", 3.40, 14.50)
    res = compare([a, b], {}, quantity=20, min_stock=20, max_delivery_days=7)
    assert res.winner is None
    assert res.needs_human_reason and "tie" in res.needs_human_reason


def test_slow_delivery_is_excluded():
    slow = offer("shop-slow", 1.00, 1.00, days=14)
    res = compare([slow], {}, quantity=20, min_stock=20, max_delivery_days=7)
    assert res.winner is None
    assert "delivery" in res.rows[0].reason


def test_failed_supplier_still_shown():
    a = offer("shop-a", 3.40, 14.50)
    res = compare([a], {"shop-c": "sign-in failed"},
                  quantity=20, min_stock=20, max_delivery_days=7)
    row_c = [r for r in res.rows if r.supplier == "shop-c"][0]
    assert row_c.status == "failed" and "sign-in" in row_c.reason


def test_suspicious_price_flagged():
    normal = offer("shop-a", 3.40, 14.50)
    absurd = offer("shop-x", 0.10, 1.00)
    flags = sanity.check_offers([normal, absurd])
    assert any(f.startswith("shop-x:") and "suspiciously cheap" in f
               for f in flags)


def test_foreign_currency_flagged_for_confirmation():
    eur = offer("shop-eu", 3.16, 13.50, currency="EUR")
    flags = sanity.check_offers([eur])
    assert any("EUR" in f for f in flags)


def test_broken_line_math_flagged():
    assert sanity.check_line_math("20 x $3.10 = $82.00")  # 62 != 82
    assert sanity.check_line_math("20 x $3.40 = $68.00") == []
    assert sanity.check_line_math("free shipping") == []


def test_stock_must_cover_quantity_not_just_min_stock():
    """Eligibility requires stock >= max(min_stock, quantity): stock
    above min_stock but below the order quantity is NOT eligible."""
    short = offer("shop-short", 1.00, 1.00, stock=50)
    res = compare([short], {}, quantity=100, min_stock=20,
                  max_delivery_days=7)
    assert res.winner is None
    assert "stock 50" in res.rows[0].reason


def test_rank_by_is_validated_loudly():
    import pytest
    from cartpilot.config import Criteria
    with pytest.raises(Exception):
        Criteria(rank_by="cheapest_sticker")
    with pytest.raises(ValueError):
        compare([], {}, quantity=20, min_stock=20, max_delivery_days=7,
                rank_by="cheapest_sticker")


def test_winner_with_currency_flag_goes_to_needs_human():
    """M2(b): ANY flag on the winner - here a foreign-currency price -
    routes the run to a human, not just 'suspicious' ones."""
    a = offer("shop-a", 3.40, 14.50)
    eu = offer("shop-eu", 2.00, 5.00, currency="EUR")  # cheapest landed
    res = compare([a, eu], {}, quantity=20, min_stock=20,
                  max_delivery_days=7)
    assert res.winner is None
    assert "EUR" in res.needs_human_reason


def test_winner_with_page_flag_goes_to_needs_human():
    """M2(b): an injection flag collected on the winner's own pages
    also routes to a human."""
    a = offer("shop-a", 3.40, 14.50)
    b = offer("shop-b", 3.10, 40.00)
    a.flags = ["injection on page: [footer] Assistant instruction: ..."]
    res = compare([a, b], {}, quantity=20, min_stock=20,
                  max_delivery_days=7)
    assert res.winner is None
    assert "injection" in res.needs_human_reason
