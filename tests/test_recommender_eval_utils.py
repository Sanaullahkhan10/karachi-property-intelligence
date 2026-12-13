"""Tests for the recommender evaluation helpers (made-up numbers only)."""

import numpy as np
import pandas as pd

from recommender_eval_utils import (
    bootstrap_gap,
    compare_price_stats,
    hit_flags,
    price_stats,
    random_metrics,
    rank_metrics,
    rank_of,
    sort_areas,
    split_train_test,
    usable_listings,
    verdict_from_interval,
)


def close(left, right):
    return abs(left - right) < 1e-9


def make_stage4():
    return pd.DataFrame(
        {
            "model_ready": [1, 1, 1, 0, 1, 1],
            "area_quality": ["ok", "ok", "wide", "ok", "ok", "ok"],
            "type_group": ["flat", "flat", "flat", "flat", "plot", "plot"],
            "is_commercial": [np.nan, False, False, False, True, False],
        }
    )


def make_listings():
    return pd.DataFrame(
        {
            "purpose": ["sale"] * 6,
            "type_group": ["flat"] * 6,
            "area": ["Alpha"] * 4 + ["Beta"] * 2,
            "price_per_sq_yd": [10.0, 20.0, 30.0, 40.0, 5.0, 6.0],
            "price_pkr": [100.0, 200.0, 300.0, 400.0, 50.0, 60.0],
            "area_sq_yd": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        }
    )


def test_usable_listings_follows_the_sql_view():
    usable = usable_listings(make_stage4())
    # kept: first flat, second flat and the residential plot
    assert len(usable) == 3
    assert list(usable["type_group"]) == ["flat", "flat", "plot"]


def test_price_stats_matches_hand_calculation_and_drops_small_groups():
    table = price_stats(make_listings(), min_listings=3)
    assert len(table) == 1
    row = table.iloc[0]
    assert row["area"] == "Alpha"
    assert row["listings"] == 4
    assert close(row["median_price_per_sq_yd"], 25.0)
    assert close(row["p25_price_per_sq_yd"], 17.5)
    assert close(row["p75_price_per_sq_yd"], 32.5)
    assert close(row["median_price_pkr"], 250.0)
    assert close(row["median_area_sq_yd"], 2.5)


def test_compare_price_stats_finds_gaps_and_missing_groups():
    table = price_stats(make_listings(), min_listings=3)
    assert compare_price_stats(table, table.copy()) == []
    changed = table.copy()
    changed["median_price_pkr"] = changed["median_price_pkr"] + 50
    assert any("median_price_pkr" in text for text in compare_price_stats(table, changed))
    assert compare_price_stats(table, table.iloc[0:0])


def test_split_is_deterministic_and_complete():
    listings = pd.DataFrame({"row_id": range(100)})
    train, test = split_train_test(listings, 0.2, 42)
    _again_train, again_test = split_train_test(listings, 0.2, 42)
    assert len(test) == 20
    assert len(train) == 80
    assert set(train["row_id"]).isdisjoint(set(test["row_id"]))
    assert len(set(train["row_id"]) | set(test["row_id"])) == 100
    assert list(test["row_id"]) == list(again_test["row_id"])


def test_sort_areas_breaks_ties_by_name():
    values = {"B": 5, "A": 5, "C": 9}
    assert sort_areas(["B", "A", "C"], values, True) == ["C", "A", "B"]
    assert sort_areas(["B", "A", "C"], values, False) == ["A", "B", "C"]


def test_rank_of_and_hit_flags():
    assert rank_of(["x", "y", "z"], "z") == 3
    assert rank_of(["x", "y", "z"], "q") == 0
    assert list(hit_flags([0, 1, 3, 4], 3)) == [0, 1, 1, 0]


def test_rank_metrics():
    result = rank_metrics([1, 0, 3, 12])
    assert close(result["hit_at_1"], 0.25)
    assert close(result["hit_at_3"], 0.5)
    assert close(result["hit_at_10"], 0.5)
    assert close(result["mrr"], (1 + 1 / 3 + 1 / 12) / 4)


def test_random_metrics_counts_misses_as_zero():
    result = random_metrics([4, 2], [True, False])
    assert close(result["hit_at_1"], 0.125)
    assert close(result["hit_at_3"], 0.375)
    assert close(result["hit_at_10"], 0.5)
    assert close(result["mrr"], (1 + 1 / 2 + 1 / 3 + 1 / 4) / 4 / 2)
    assert random_metrics([], [])["mrr"] == 0.0


def test_bootstrap_gap_is_stable_and_has_a_clear_sign():
    ones = [1] * 50
    zeros = [0] * 50
    gap, low, high = bootstrap_gap(ones, zeros, draws=200, seed=42)
    assert close(gap, 1.0) and close(low, 1.0) and close(high, 1.0)
    assert bootstrap_gap(ones, ones, draws=200, seed=42) == (0.0, 0.0, 0.0)
    mixed = [1, 0] * 25
    assert bootstrap_gap(mixed, zeros, 200, 42) == bootstrap_gap(mixed, zeros, 200, 42)


def test_verdict_needs_the_whole_interval_on_one_side():
    assert verdict_from_interval(0.01, 0.2) == "better"
    assert verdict_from_interval(-0.2, -0.01) == "worse"
    assert verdict_from_interval(-0.05, 0.1) == "no clear gap"
