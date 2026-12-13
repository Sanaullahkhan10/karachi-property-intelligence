"""Tests for the diversity measures. All numbers and names are made up."""
import math

import pandas as pd
import pytest

from diversity_utils import (
    budget_grid,
    coverage_pct,
    measure,
    parent_mix_pct,
    ranked_lists,
)


def test_budget_grid_rises_with_the_typical_price():
    group = pd.DataFrame(
        {"median_price_per_sq_yd": [100.0, 200.0], "median_area_sq_yd": [100.0, 100.0]}
    )
    grid = budget_grid(group)
    assert len(grid) == 9
    assert grid == sorted(grid)
    # The middle budget is 1.2 times the middle typical price
    assert grid[4] == pytest.approx(18000.0)


def test_coverage_counts_each_area_once():
    lists = [["A", "B", "C"], ["A", "C", "D"]]
    assert coverage_pct(lists, 4, 1) == 25.0
    assert coverage_pct(lists, 4, 3) == 100.0


def test_parent_mix_is_lower_when_blocks_of_one_society_repeat():
    roots = {"A1": "A", "A2": "A", "B": "B"}
    assert parent_mix_pct([["A1", "A2"]], roots, 2) == 50.0
    assert parent_mix_pct([["A1", "B"]], roots, 2) == 100.0
    assert math.isnan(parent_mix_pct([["B"]], roots, 3))


def make_profiles(areas):
    """Made-up sale flat profile rows from (name, listings, price per sq yd) tuples."""
    rows = []
    for area, listings, price in areas:
        rows.append(
            {
                "purpose": "sale",
                "type_group": "flat",
                "area": area,
                "area_root": area,
                "listings": listings,
                "median_price_per_sq_yd": price,
                "p25_price_per_sq_yd": price * 0.9,
                "p75_price_per_sq_yd": price * 1.1,
                "median_area_sq_yd": 100.0,
                "dist_centre_km": 5.0,
                "gross_yield_percent": 5.0,
                "yield_quality": "ok",
                "growth_place": area,
                "growth_scope": "area",
                "growth_ratio": 2.0,
                "growth_confidence": "high",
            }
        )
    return pd.DataFrame(rows)


def test_both_orders_use_the_same_areas():
    profiles = make_profiles([("Small", 30, 100.0), ("Big", 90, 200.0)])
    lists = ranked_lists(profiles, "sale", "flat")
    for default, popular in zip(lists["default"], lists["popularity"]):
        assert sorted(default) == sorted(popular)
    assert lists["popularity"][-1] == ["Big", "Small"]


def test_a_group_is_measured_only_when_it_has_more_areas_than_the_list():
    two = make_profiles([("A", 30, 100.0), ("B", 40, 110.0)])
    assert measure(two).empty
    four = make_profiles([(name, 30, 100.0) for name in "ABCD"])
    table = measure(four)
    assert set(table["k"]) == {3}
    assert set(table["ranker"]) == {"default", "popularity"}
