"""Tests for the no_match message helpers in area_search (made-up numbers only)."""

from types import SimpleNamespace

import pandas as pd

from area_search import closest_to_budget, format_pkr, no_match_message


def make_group():
    """Three made-up areas: Beta is the cheapest, Gamma has a missing price."""
    return pd.DataFrame(
        {
            "area": ["Alpha", "Beta", "Gamma"],
            "median_area_sq_yd": [100.0, 200.0, 50.0],
            "p25_price_per_sq_yd": [1000.0, 400.0, float("nan")],
        }
    )


def make_parsed(budget, purpose="rent", size=None):
    """A small stand-in for ParsedQuery with only the fields the message needs."""
    return SimpleNamespace(budget_pkr=budget, purpose=purpose, size_sq_yd=size)


def test_format_pkr_rounds_half_up():
    assert format_pkr(497915.5) == "PKR 497,916"
    assert format_pkr(1234.4) == "PKR 1,234"


def test_closest_area_uses_typical_size():
    best = closest_to_budget(make_group())
    assert best["area"] == "Beta"
    assert best["low_price"] == 80000.0
    assert best["size"] == 200.0


def test_closest_area_uses_the_user_size():
    best = closest_to_budget(make_group(), 300.0)
    assert best["area"] == "Beta"
    assert best["low_price"] == 120000.0
    assert best["size"] == 300.0


def test_area_with_missing_price_is_skipped():
    group = make_group()
    assert closest_to_budget(group[group["area"] == "Gamma"]) is None


def test_message_names_closest_area_and_size():
    parsed = make_parsed(50000.0)
    message = no_match_message(parsed, "house for rent", "3 areas", make_group())
    assert "below the lowest typical price in the searched areas" in message
    assert "Closest: Beta, about PKR 80,000 per month for 200 sq yd." in message
    assert "budget of PKR 50,000 per month buys about 125 sq yd" in message


def test_sale_message_has_no_period():
    parsed = make_parsed(50000.0, purpose="sale")
    message = no_match_message(parsed, "flat for sale", "3 areas", make_group())
    assert "per month" not in message
    assert "Closest: Beta, about PKR 80,000 for 200 sq yd." in message


def test_message_stays_short_when_budget_is_not_below_the_closest_price():
    parsed = make_parsed(90000.0)
    message = no_match_message(parsed, "house for rent", "3 areas", make_group())
    assert "Closest" not in message
