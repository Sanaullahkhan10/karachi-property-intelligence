"""Tests for similar_areas. All numbers and names are made up."""
import pandas as pd
import pytest

from similar_areas import RESULT_COLUMNS, find_similar_areas, standardise


def profile_row(**changes):
    """One made-up profile row (sale flat) with the columns similar_areas reads."""
    row = {
        "purpose": "sale",
        "type_group": "flat",
        "area": "Target",
        "area_root": "Root T",
        "listings": 100,
        "median_price_per_sq_yd": 100.0,
        "median_area_sq_yd": 100.0,
        "dist_centre_km": 5.0,
    }
    row.update(changes)
    return row


def make_profiles():
    return pd.DataFrame(
        [
            profile_row(),
            profile_row(area="Twin", area_root="Root W", listings=60),
            profile_row(
                area="Near",
                area_root="Root N",
                median_price_per_sq_yd=110.0,
                median_area_sq_yd=110.0,
                dist_centre_km=6.0,
            ),
            profile_row(
                area="Far",
                area_root="Root F",
                median_price_per_sq_yd=400.0,
                median_area_sq_yd=400.0,
                dist_centre_km=30.0,
            ),
            profile_row(area="Sibling", area_root="Root T", median_price_per_sq_yd=101.0),
            profile_row(purpose="rent", area="Rent only", area_root="Root R"),
            profile_row(type_group="house", area="House only", area_root="Root H"),
        ]
    )


def test_closest_area_comes_first_and_columns_are_right():
    result = find_similar_areas(make_profiles(), "sale", "flat", "Target")
    assert list(result["area"]) == ["Twin", "Near", "Far"]
    assert list(result["rank"]) == [1, 2, 3]
    assert list(result.columns) == RESULT_COLUMNS


def test_identical_area_has_similarity_100_and_price_gap_zero():
    result = find_similar_areas(make_profiles(), "sale", "flat", "Target")
    twin = result.iloc[0]
    assert twin["similarity"] == 100.0
    assert twin["price_vs_target_pct"] == 0.0
    assert result["similarity"].is_monotonic_decreasing


def test_price_gap_sign_and_size():
    result = find_similar_areas(make_profiles(), "sale", "flat", "Target")
    far = result[result["area"] == "Far"].iloc[0]
    assert far["price_vs_target_pct"] == 300.0  # 400 is 4 times 100


def test_same_root_is_left_out_unless_asked():
    default = find_similar_areas(make_profiles(), "sale", "flat", "Target")
    assert "Sibling" not in list(default["area"])
    with_siblings = find_similar_areas(
        make_profiles(), "sale", "flat", "Target", exclude_same_root=False
    )
    assert "Sibling" in list(with_siblings["area"])
    assert "Target" not in list(with_siblings["area"])


def test_other_purpose_and_type_group_are_never_mixed():
    result = find_similar_areas(make_profiles(), "sale", "flat", "Target", top_n=10)
    assert "Rent only" not in list(result["area"])
    assert "House only" not in list(result["area"])


def test_name_match_ignores_case_and_top_n_limits_rows():
    result = find_similar_areas(make_profiles(), "sale", "flat", "tArGeT", top_n=2)
    assert list(result["area"]) == ["Twin", "Near"]


def test_unknown_area_and_bad_inputs_raise():
    with pytest.raises(ValueError):
        find_similar_areas(make_profiles(), "sale", "flat", "Nowhere")
    with pytest.raises(ValueError):
        find_similar_areas(make_profiles(), "buy", "flat", "Target")
    with pytest.raises(ValueError):
        find_similar_areas(make_profiles(), "sale", "flat", "Target", top_n=0)


def test_group_with_only_the_target_gives_an_empty_table():
    result = find_similar_areas(make_profiles(), "rent", "flat", "Rent only")
    assert result.empty and list(result.columns) == RESULT_COLUMNS


def test_standardise_makes_zero_mean_and_handles_constant_columns():
    table = pd.DataFrame({"a": [1.0, 2.0, 3.0], "b": [5.0, 5.0, 5.0]})
    scaled = standardise(table)
    assert abs(scaled["a"].mean()) < 1e-12
    assert list(scaled["b"]) == [0.0, 0.0, 0.0]
