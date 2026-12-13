"""Tests for recommender. All numbers and names are made up."""
import pandas as pd
import pytest

from recommender import (
    RESULT_COLUMNS,
    budget_fit,
    rank_score,
    recommend_areas,
)

# Budget fit only: the base for testing one need at a time
NO_NEEDS = {
    "availability": 0,
    "budget_fit": 1,
    "low_price": 0,
    "yield": 0,
    "growth": 0,
    "central": 0,
    "data": 0,
}


def profile_row(**changes):
    """One made-up profile row (sale flat) with every column the recommender reads."""
    row = {
        "purpose": "sale",
        "type_group": "flat",
        "area": "Area A",
        "area_root": "Area A",
        "listings": 100,
        "median_price_per_sq_yd": 100.0,
        "p25_price_per_sq_yd": 90.0,
        "p75_price_per_sq_yd": 110.0,
        "median_area_sq_yd": 100.0,
        "dist_centre_km": 5.0,
        "gross_yield_percent": 5.0,
        "yield_quality": "ok",
        "growth_place": "Area A",
        "growth_scope": "area",
        "growth_ratio": 2.0,
        "growth_confidence": "high",
    }
    row.update(changes)
    return row


def sale_profiles():
    """Four made-up sale flat areas. Typical prices at size 100: 10,000 to 20,000."""
    return pd.DataFrame(
        [
            profile_row(),
            profile_row(
                area="Area B",
                listings=50,
                median_price_per_sq_yd=200.0,
                p25_price_per_sq_yd=180.0,
                p75_price_per_sq_yd=220.0,
                dist_centre_km=10.0,
                gross_yield_percent=3.0,
                growth_ratio=3.0,
            ),
            profile_row(
                area="Area C",
                listings=30,
                median_price_per_sq_yd=150.0,
                p25_price_per_sq_yd=135.0,
                p75_price_per_sq_yd=165.0,
                dist_centre_km=2.0,
                gross_yield_percent=4.0,
                yield_quality="noisy",
                growth_ratio=1.5,
                growth_confidence="low",
            ),
            profile_row(
                area="Area D",
                listings=40,
                median_price_per_sq_yd=120.0,
                p25_price_per_sq_yd=108.0,
                p75_price_per_sq_yd=132.0,
                dist_centre_km=20.0,
                gross_yield_percent=None,
                yield_quality=None,
                growth_ratio=None,
                growth_confidence=None,
            ),
        ]
    )


def rent_profiles():
    """Two made-up rent areas with the same price but different growth."""
    return pd.DataFrame(
        [
            profile_row(purpose="rent", area="Area A", growth_ratio=2.0),
            profile_row(purpose="rent", area="Area B", growth_ratio=3.0),
        ]
    )


def test_rank_score_direction_ties_and_missing():
    assert list(rank_score([10, 20, 30], True)) == [0.0, 0.5, 1.0]
    assert list(rank_score([10, 20, 30], False)) == [1.0, 0.5, 0.0]
    assert list(rank_score([10, 10, 30], True)) == [0.25, 0.25, 1.0]
    scores = rank_score([10, None, 30], True)
    assert scores[0] == 0.0 and scores[2] == 1.0 and pd.isna(scores[1])
    single = rank_score([7, None], True)
    assert single[0] == 0.5 and pd.isna(single[1])


def test_budget_fit_labels_and_scores():
    assert budget_fit(8000, 9000, 10000, 11000) == (None, 0.0)
    assert budget_fit(9500, 9000, 10000, 11000) == ("tight", 0.25)
    assert budget_fit(10000, 9000, 10000, 11000) == ("fits", 0.5)
    assert budget_fit(10500, 9000, 10000, 11000) == ("fits", 0.75)
    assert budget_fit(12000, 9000, 10000, 11000) == ("comfortable", 1.0)
    assert budget_fit(10000, 10000, 10000, 10000) == ("comfortable", 1.0)


def test_areas_below_the_low_price_are_left_out():
    result = recommend_areas(sale_profiles(), "sale", "flat", 12000)
    # Area B (low 18,000) and Area C (low 13,500) are out of reach.
    assert sorted(result["area"]) == ["Area A", "Area D"]
    assert list(result.columns) == RESULT_COLUMNS
    assert list(result["rank"]) == [1, 2]


def test_wanted_size_changes_the_price_range():
    result = recommend_areas(sale_profiles(), "sale", "flat", 25000, size_sq_yd=200)
    area_a = result[result["area"] == "Area A"].iloc[0]
    assert area_a["size_used_sq_yd"] == 200
    assert area_a["price_mid_pkr"] == 20000
    assert area_a["budget_fit"] == "comfortable"
    assert "Area B" not in list(result["area"])  # its low price at size 200 is 36,000


def test_default_size_is_the_typical_size_of_each_area():
    profiles = sale_profiles()
    profiles.loc[0, "median_area_sq_yd"] = 150.0
    result = recommend_areas(profiles, "sale", "flat", 100000)
    area_a = result[result["area"] == "Area A"].iloc[0]
    assert area_a["size_used_sq_yd"] == 150.0
    assert area_a["price_mid_pkr"] == 15000


def test_low_price_need_prefers_cheaper_areas():
    weights = dict(NO_NEEDS, low_price=1)
    result = recommend_areas(sale_profiles(), "sale", "flat", 100000, weights=weights)
    assert list(result["area"]) == ["Area A", "Area D", "Area C", "Area B"]
    assert result.iloc[0]["reason"] == "Strong on: lower price per sq yd than most areas"


def test_growth_direction_is_reversed_for_rent():
    weights = dict(NO_NEEDS, growth=1)
    sale = sale_profiles().iloc[[0, 1]]
    best_for_sale = recommend_areas(sale, "sale", "flat", 100000, weights=weights)
    assert best_for_sale.iloc[0]["area"] == "Area B"
    rent = recommend_areas(rent_profiles(), "rent", "flat", 100000, weights=weights)
    assert rent.iloc[0]["area"] == "Area A"
    assert rent.iloc[0]["reason"] == "Strong on: slower past rent growth"


def test_yield_is_ignored_for_rent():
    weights = dict(NO_NEEDS, **{"yield": 1})
    result = recommend_areas(rent_profiles(), "rent", "flat", 100000, weights=weights)
    assert list(result["score"]) == [100.0, 100.0]
    assert "yield" not in result.iloc[0]["reason"]


def test_noisy_yield_and_low_confidence_growth_are_not_ranked():
    weights = dict(NO_NEEDS, **{"yield": 1})
    result = recommend_areas(sale_profiles(), "sale", "flat", 100000, weights=weights)
    scores = dict(zip(result["area"], result["score"]))
    # Area A has the best solid yield, Area B the worst; C and D have no solid yield (neutral).
    assert scores == {"Area A": 100.0, "Area C": 75.0, "Area D": 75.0, "Area B": 50.0}
    area_c = result[result["area"] == "Area C"].iloc[0]
    assert area_c["missing_signals"] == "yield"


def test_a_need_without_any_data_is_skipped():
    profiles = sale_profiles()
    profiles["gross_yield_percent"] = None
    profiles["yield_quality"] = None
    weights = dict(NO_NEEDS, **{"yield": 1})
    result = recommend_areas(profiles, "sale", "flat", 100000, weights=weights)
    assert set(result["score"]) == {100.0}
    assert set(result["missing_signals"]) == {""}


def test_ties_are_sorted_by_listings_then_area_name():
    result = recommend_areas(sale_profiles(), "sale", "flat", 100000, weights=NO_NEEDS)
    # Every area is comfortable, so only listings decide: A 100, B 50, D 40, C 30.
    assert list(result["area"]) == ["Area A", "Area B", "Area D", "Area C"]


def test_top_n_and_empty_results():
    assert len(recommend_areas(sale_profiles(), "sale", "flat", 100000, top_n=2)) == 2
    empty = recommend_areas(sale_profiles(), "sale", "flat", 1000)
    assert empty.empty and list(empty.columns) == RESULT_COLUMNS
    assert recommend_areas(sale_profiles(), "sale", "plot", 100000).empty


def test_bad_inputs_are_rejected():
    profiles = sale_profiles()
    with pytest.raises(ValueError):
        recommend_areas(profiles, "buy", "flat", 100000)
    with pytest.raises(ValueError):
        recommend_areas(profiles, "sale", "flat", 0)
    with pytest.raises(ValueError):
        recommend_areas(profiles, "sale", "flat", 100000, size_sq_yd=-5)
    with pytest.raises(ValueError):
        recommend_areas(profiles, "sale", "flat", 100000, weights={"fun": 1})
    with pytest.raises(ValueError):
        recommend_areas(profiles, "sale", "flat", 100000, weights={"yield": -1})


def test_rent_results_do_not_show_yield():
    result = recommend_areas(rent_profiles(), "rent", "flat", 100000)
    assert result["gross_yield_percent"].isna().all()
    assert result["yield_quality"].isna().all()


def near_and_cheap_profiles():
    """Two areas with equal listings: one priced near a 11,000 budget, one far below it."""
    return pd.DataFrame(
        [
            profile_row(area="Near"),
            profile_row(
                area="Cheap",
                median_price_per_sq_yd=40.0,
                p25_price_per_sq_yd=36.0,
                p75_price_per_sq_yd=44.0,
            ),
        ]
    )


def test_default_order_is_listings_near_the_budget():
    result = recommend_areas(near_and_cheap_profiles(), "sale", "flat", 11000)
    assert list(result["area"]) == ["Near", "Cheap"]
    assert result.iloc[0]["near_budget_estimate"] > result.iloc[1]["near_budget_estimate"]
    assert result.iloc[0]["reason"] == "Strong on: many listings close to your budget"
    assert result.iloc[1]["reason"] == "No listings estimated close to your budget"


def test_a_named_need_is_added_to_availability():
    weights = {"low_price": 2.0}
    result = recommend_areas(near_and_cheap_profiles(), "sale", "flat", 11000, weights=weights)
    assert list(result["area"]) == ["Cheap", "Near"]
    assert list(result["score"]) == [66.7, 33.3]


def test_all_weights_zero_are_rejected():
    zero = dict(NO_NEEDS, budget_fit=0)
    with pytest.raises(ValueError):
        recommend_areas(sale_profiles(), "sale", "flat", 100000, weights=zero)


def test_budget_far_above_every_area_orders_by_listings():
    result = recommend_areas(sale_profiles(), "sale", "flat", 10_000_000)
    assert list(result["area"]) == ["Area A", "Area B", "Area D", "Area C"]
    assert set(result["score"]) == {50.0}
    assert set(result["reason"]) == {"No listings estimated close to your budget"}


def test_a_single_area_says_it_is_the_only_one():
    result = recommend_areas(sale_profiles().head(1), "sale", "flat", 11000)
    assert result.iloc[0]["reason"] == "Only searched area within your budget"
