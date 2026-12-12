"""Tests for feature_utils (made-up tables only)."""

import numpy as np
import pandas as pd

from feature_utils import (
    FEATURES_BY_FAMILY,
    build_feature_table,
    check_no_leakage,
    clean_parking,
    distance_km,
    find_centre,
    model_family,
    place_has_commercial,
)


def make_rows():
    # Five made-up listings: sale flat, sale plot, rent plot (no model), off-plan house, not model ready
    nan = np.nan
    return pd.DataFrame({
        "row_id": [1, 2, 3, 4, 5],
        "model_ready": [1, 1, 1, 1, 0],
        "purpose": ["sale", "sale", "rent", "sale", "sale"],
        "type_group": ["flat", "plot", "plot", "house", "house"],
        "area": ["Area A", "Area B", "Area B", "Area A", "Area A"],
        "area_quality": ["ok", "ok", "ok", "ok", "ok"],
        "price_check": ["ok", "not_checked", "ok", "ok", "ok"],
        "price_pkr": [10000000.0, 20000000.0, 50000.0, 30000000.0, 30000000.0],
        "area_sq_yd": [100.0, 200.0, 300.0, 400.0, 400.0],
        "latitude": [24.9, 24.8, nan, 24.9, 24.9],
        "longitude": [67.0, 67.1, nan, 67.0, 67.0],
        "bedrooms": [3.0, nan, nan, 4.0, 4.0],
        "bathrooms": [2.0, nan, nan, 3.0, 3.0],
        "floor_num": [2.0, nan, nan, nan, nan],
        "age_known": [1, 0, 0, 0, 0],
        "property_age": [5.0, nan, nan, nan, nan],
        "years_to_completion": [nan, nan, nan, 2.0, nan],
        "furnished_tag": [0, 0, 0, 1, 0],
        "parking_mentioned": [1, 0, 0, 1, 0],
        "parking_spaces": [2.0, nan, nan, 50.0, nan],
        "is_commercial": [1, 1, 0, 0, 0],
        "area_leaf": ["Bukhari Commercial Area", "Block 1", "Block 2", "Block 3", "Block 4"],
        "society_raw": ["DHA", "DHA", "DHA", "DHA", "DHA"],
        "phase_block_raw": ["Phase 6", None, None, None, None],
    })


def test_distance_one_degree_of_latitude():
    assert abs(distance_km(24.0, 67.0, 25.0, 67.0) - 111.19) < 0.1


def test_distance_to_itself_is_zero_and_missing_stays_missing():
    assert distance_km(24.9, 67.0, 24.9, 67.0) == 0
    missing = distance_km(pd.Series([np.nan]), pd.Series([np.nan]), 24.9, 67.0)
    assert missing.isna().all()


def test_find_centre_ignores_missing_coordinates():
    table = pd.DataFrame({"latitude": [24.0, 26.0, np.nan], "longitude": [66.0, 68.0, np.nan]})
    assert find_centre(table) == (25.0, 67.0)


def test_clean_parking_makes_big_values_missing():
    cleaned = clean_parking(pd.Series([0.0, 2.0, 10.0, 11.0, np.nan, 360.0]))
    assert cleaned.tolist()[:3] == [0.0, 2.0, 10.0]
    assert cleaned.isna().tolist() == [False, False, False, True, True, True]


def test_model_family():
    assert model_family("sale", "flat") == "sale_home"
    assert model_family("rent", "other") == "rent_home"
    assert model_family("sale", "plot") == "sale_plot"
    assert model_family("rent", "plot") == "rent_plot"


def test_place_has_commercial():
    assert place_has_commercial(make_rows()).tolist() == [1, 0, 0, 0, 0]


def test_no_price_feature_in_any_family():
    assert check_no_leakage(FEATURES_BY_FAMILY) == []


def test_leakage_check_finds_price_names():
    found = check_no_leakage({"x": ["log_area_sq_yd", "price_ratio", "price_per_sq_ft"]})
    assert found == ["price_ratio", "price_per_sq_ft"]


def test_build_feature_table():
    table = build_feature_table(make_rows(), 24.9, 67.0)
    # Row 3 is a rent plot (no model) and row 5 is not model ready
    assert table["row_id"].tolist() == [1, 2, 4]
    assert table["model_family"].tolist() == ["sale_home", "sale_plot", "sale_home"]
    assert abs(table["log_area_sq_yd"].iloc[0] - np.log(100)) < 1e-9
    assert abs(table["log_price"].iloc[0] - np.log(10000000)) < 1e-9
    # Rows 1 and 4 sit on the centre point
    assert table["dist_centre_km"].iloc[0] == 0
    assert table["dist_centre_km"].iloc[1] > 0
    assert table["off_plan"].tolist() == [0, 0, 1]
    assert table["parking_clean"].isna().tolist() == [False, True, True]
    # Row 1 is commercial only by place name, row 2 by title wording
    assert table["commercial_title"].tolist() == [0, 1, 0]
