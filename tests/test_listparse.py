"""The deterministic shopping-list parser (master prompt §2/§13):
quantities are required, nothing is invented, unparseable segments
are named errors, duplicates merge."""
from cartpilot.extract.listparse import parse_shopping_list


def test_master_prompt_example():
    p = parse_shopping_list(
        "Order 20 wireless mouse, 15 keyboards, and 10 USB cables")
    assert p.ok
    assert [(i.product, i.quantity) for i in p.items] == [
        ("wireless mouse", 20), ("keyboards", 15), ("USB cables", 10)]


def test_newlines_and_semicolons():
    p = parse_shopping_list("20 USB-C cable 2m\n10 HDMI cable 2m; 3 USB hub")
    assert p.ok
    assert [i.quantity for i in p.items] == [20, 10, 3]


def test_trailing_x_and_leading_x():
    p = parse_shopping_list("USB-C cable 2m x 20, 5 x HDMI cable 2m")
    assert p.ok
    assert [(i.product, i.quantity) for i in p.items] == [
        ("USB-C cable 2m", 20), ("HDMI cable 2m", 5)]


def test_number_words_and_articles():
    p = parse_shopping_list("two keyboards, a mouse, an adapter")
    assert p.ok
    assert [i.quantity for i in p.items] == [2, 1, 1]


def test_missing_quantity_is_a_named_error_not_a_guess():
    p = parse_shopping_list("20 USB-C cable 2m, HDMI cable")
    assert not p.ok
    assert len(p.errors) == 1
    assert "HDMI cable" in p.errors[0]
    # The parseable item is still returned, but .ok is False, so no
    # caller can run on a partially-understood list by accident.
    assert [(i.product, i.quantity) for i in p.items] == [
        ("USB-C cable 2m", 20)]


def test_gibberish_segment_is_an_error():
    p = parse_shopping_list("20 cables, ???")
    assert not p.ok
    assert "???" in p.errors[0]


def test_duplicates_merge_with_a_note():
    p = parse_shopping_list("10 USB cable, 5 USB cable")
    assert p.ok
    assert [(i.product, i.quantity) for i in p.items] == [("USB cable", 15)]
    assert any("merged" in n for n in p.notes)


def test_empty_list_is_an_error():
    assert not parse_shopping_list("   ").ok
    assert not parse_shopping_list("").ok


def test_absurd_quantity_is_an_error():
    p = parse_shopping_list("5000 cables")
    assert not p.ok
    assert any("5000" in e for e in p.errors)


def test_filler_verbs_are_stripped():
    p = parse_shopping_list("Please buy 4 monitors and get 2 stands")
    assert p.ok
    assert [(i.product, i.quantity) for i in p.items] == [
        ("monitors", 4), ("stands", 2)]


def test_dozen_and_colon_forms():
    p = parse_shopping_list("a dozen USB cables, HDMI cable 2m: 10")
    assert p.ok
    assert [(i.product, i.quantity) for i in p.items] == [
        ("USB cables", 12), ("HDMI cable 2m", 10)]
    p2 = parse_shopping_list("2 dozen screws")
    assert p2.ok and p2.items[0].quantity == 24
