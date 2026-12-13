"""Tests for the near budget estimate and the step 6.6a rule (made-up numbers only)."""
import math

import pandas as pd
import pytest

from availability import matching_listings, near_budget_share
from run_availability_eval import adopt_matching, order_by_matching


def test_share_matches_a_hand_calculation():
    # p25 and p75 chosen so that the spread of the log price is exactly 1
    low = 100 * math.exp(-0.6745)
    high = 100 * math.exp(0.6745)
    assert near_budget_share(100, low, 100, high) == pytest.approx(0.1393, abs=0.001)


def test_share_is_highest_near_the_area_prices():
    near = near_budget_share(110, 80, 100, 125)
    assert near > near_budget_share(500, 80, 100, 125)
    assert near > near_budget_share(20, 80, 100, 125)


@pytest.mark.parametrize("bad", [0, -5, float("nan")])
def test_share_is_zero_for_bad_input(bad):
    assert near_budget_share(bad, 80, 100, 125) == 0.0
    assert near_budget_share(100, bad, 100, 125) == 0.0


def test_identical_prices_do_not_break():
    assert 0.0 <= near_budget_share(100, 100, 100, 100) <= 1.0


def test_matching_listings_uses_count_and_size():
    profiles = pd.DataFrame(
        {
            "area": ["Small", "Big"],
            "listings": [40, 80],
            "median_area_sq_yd": [100.0, 100.0],
            "p25_price_per_sq_yd": [80.0, 80.0],
            "median_price_per_sq_yd": [100.0, 100.0],
            "p75_price_per_sq_yd": [125.0, 125.0],
        }
    )
    typical = matching_listings(profiles, 11000)
    assert typical["Big"] == pytest.approx(2 * typical["Small"])
    assert matching_listings(profiles, 11000, size_sq_yd=100) == typical
    assert matching_listings(profiles, 11000, size_sq_yd=500)["Big"] < typical["Big"]


def test_order_breaks_ties_by_listings_then_name():
    areas = ["C", "B", "A"]
    matching = {"A": 1.0, "B": 1.0, "C": 5.0}
    listings = {"A": 30, "B": 50, "C": 30}
    assert order_by_matching(areas, matching, listings) == ["C", "B", "A"]


def test_adoption_rule():
    assert adopt_matching(2.0, 0)
    assert not adopt_matching(1.9, 0)
    assert not adopt_matching(10.0, 1)


def test_estimate_below_half_a_listing_counts_as_zero():
    profiles = pd.DataFrame(
        {
            "area": ["Far"],
            "listings": [100],
            "median_area_sq_yd": [100.0],
            "p25_price_per_sq_yd": [80.0],
            "median_price_per_sq_yd": [100.0],
            "p75_price_per_sq_yd": [125.0],
        }
    )
    assert matching_listings(profiles, 100000)["Far"] == 0.0
