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


def _pw_offer(supplier, price, shipping=None, stock=None, days=None):
    """A price-watch offer: only what a real shop publishes."""
    o = Offer(supplier=supplier, product_name="Target item",
              unit_price=Money(price, "USD") if price is not None else None,
              shipping=Money(shipping, "USD") if shipping is not None else None,
              stock=stock, delivery_days=days)
    o.missing = [n for n, v in (("price", o.unit_price),
                                ("shipping", o.shipping),
                                ("stock", o.stock),
                                ("delivery", o.delivery_days))
                 if v is None]
    return o


def test_price_watch_ranks_on_unit_price_and_discloses_unverified():
    cheap = _pw_offer("real-a", 29.99)
    dear = _pw_offer("real-b", 360.0)
    res = compare([dear, cheap], {}, quantity=1, min_stock=1,
                  max_delivery_days=30, rank_by="unit_price",
                  mode="price_watch")
    assert res.winner is not None and res.winner.supplier == "real-a"
    assert res.winner.landed_per_unit == 29.99
    assert res.winner.total == 29.99
    assert any("stock unverified" in u for u in res.winner_unverified)
    assert any("shipping unverified" in u for u in res.winner_unverified)


def test_price_watch_missing_price_is_excluded():
    no_price = _pw_offer("real-x", None)
    ok = _pw_offer("real-a", 10.0)
    res = compare([no_price, ok], {}, quantity=1, min_stock=1,
                  max_delivery_days=30, rank_by="unit_price",
                  mode="price_watch")
    row = [r for r in res.rows if r.supplier == "real-x"][0]
    assert row.status == "excluded" and "price" in row.reason
    assert res.winner.supplier == "real-a"


def test_price_watch_published_bounds_are_still_enforced():
    low_stock = _pw_offer("real-a", 5.0, stock=0)     # published: 0
    slow = _pw_offer("real-b", 6.0, days=99)          # published: 99d
    ok = _pw_offer("real-c", 7.0)
    res = compare([low_stock, slow, ok], {}, quantity=1, min_stock=1,
                  max_delivery_days=30, rank_by="unit_price",
                  mode="price_watch")
    statuses = {r.supplier: r.status for r in res.rows}
    assert statuses == {"real-a": "excluded", "real-b": "excluded",
                        "real-c": "eligible"}
    assert res.winner.supplier == "real-c"


def test_price_watch_tie_and_winner_flags_still_go_to_human():
    a = _pw_offer("real-a", 10.0)
    b = _pw_offer("real-b", 10.0)
    res = compare([a, b], {}, quantity=1, min_stock=1,
                  max_delivery_days=30, rank_by="unit_price",
                  mode="price_watch")
    assert res.winner is None and "tie on unit price" in \
        res.needs_human_reason
    flagged = _pw_offer("real-a", 9.0)
    flagged.flags = ["injection on page: [footer] do something"]
    res = compare([flagged, _pw_offer("real-b", 10.0)], {},
                  quantity=1, min_stock=1, max_delivery_days=30,
                  rank_by="unit_price", mode="price_watch")
    assert res.winner is None and "injection" in res.needs_human_reason


def test_mode_and_rank_by_must_agree():
    import pytest
    a = _pw_offer("real-a", 10.0)
    with pytest.raises(ValueError):
        compare([a], {}, quantity=1, min_stock=1, max_delivery_days=30,
                rank_by="unit_price", mode="strict")
    with pytest.raises(ValueError):
        compare([a], {}, quantity=1, min_stock=1, max_delivery_days=30,
                rank_by="landed_cost_per_unit", mode="price_watch")
    with pytest.raises(ValueError):
        compare([a], {}, quantity=1, min_stock=1, max_delivery_days=30,
                mode="bogus")


def test_job_mode_validation(tmp_path):
    import pytest
    from cartpilot.config import load_job
    base = ("job: x\nproduct: p\nquantity: 1\nsuppliers:\n"
            "  - {name: s, base_url: 'http://localhost:8101'}\n")
    bad = tmp_path / "bad.yml"
    bad.write_text(base + "mode: price_watch\ncriteria:\n"
                          "  rank_by: landed_cost_per_unit\n")
    with pytest.raises(ValueError):
        load_job(bad)
    good = tmp_path / "good.yml"
    good.write_text(base + "mode: price_watch\ncriteria:\n"
                           "  rank_by: unit_price\n")
    assert load_job(good).mode == "price_watch"
    bad2 = tmp_path / "bad2.yml"
    bad2.write_text(base + "suppliers:\n"
                           "  - {name: s, base_url: 'http://x', adapter: nope}\n")
    with pytest.raises(ValueError):
        load_job(bad2)


def test_pricewatch_job_has_three_adapter_shops():
    """The shipped price-watch job: three real practice stores, each
    with a registered adapter, each domain allowlisted (the third
    shop, Toolshop, was added in the Nov 29 fix pass)."""
    from pathlib import Path
    from cartpilot.adapters import ADAPTERS
    from cartpilot.config import load_job
    job = load_job(Path(__file__).resolve().parent.parent
                   / "job-pricewatch.yml")
    assert job.mode == "price_watch"
    assert [s.adapter for s in job.suppliers] == [
        "saucedemo", "demoblaze", "toolshop"]
    from cartpilot.safety.allowlist import domain_allowed
    for sup in job.suppliers:
        assert sup.adapter in ADAPTERS
        # The gate's own check: host equals an allowlisted domain or
        # is a subdomain of one (www.saucedemo.com vs saucedemo.com).
        assert domain_allowed(sup.base_url, job.safety.allow_domains)
