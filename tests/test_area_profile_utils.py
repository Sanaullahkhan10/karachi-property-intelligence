"""Tests for area_profile_utils. All numbers and names are made up."""
import pandas as pd

from area_profile_utils import (
    PROFILE_COLUMNS,
    build_area_profiles,
    profile_problems,
    yield_quality,
)

CENTRE_LAT = 24.9
CENTRE_LON = 67.0


def make_inputs():
    """Small made-up tables with the same columns as the real aggregate files."""
    price = pd.DataFrame(
        {
            "purpose": ["sale", "rent", "sale", "sale"],
            "type_group": ["flat", "flat", "flat", "plot"],
            "area": ["Alpha Block 1", "Alpha Block 1", "Beta Town", "Alpha Block 1"],
            "listings": [40, 35, 50, 60],
            "median_price_per_sq_yd": [100.0, 5.0, 80.0, 70.0],
            "p25_price_per_sq_yd": [90.0, 4.0, 70.0, 60.0],
            "p75_price_per_sq_yd": [110.0, 6.0, 90.0, 80.0],
            "median_price_pkr": [1.0e7, 5.0e4, 8.0e6, 9.0e6],
            "median_area_sq_yd": [100.0, 100.0, 100.0, 130.0],
        }
    )
    yield_table = pd.DataFrame(
        {
            "area": ["Alpha Block 1", "Beta Town"],
            "type_group": ["flat", "flat"],
            "sale_listings": [40, 12],
            "rent_listings": [35, 25],
            "median_sale_per_sq_yd": [100.0, 80.0],
            "median_rent_per_sq_yd": [5.0, 4.0],
            "gross_yield_percent": [4.5, 3.0],
        }
    )
    growth = pd.DataFrame(
        {
            "purpose": ["sale", "sale", "rent"],
            "type_group": ["flat", "flat", "flat"],
            "place_key": ["alpha", "beta town", "alpha"],
            "ratio": [2.004, 1.5, 2.5],
            "ci_low": [1.8, 1.3, 2.0],
            "ci_high": [2.2, 1.7, 3.0],
            "confidence": ["high", "low", "medium"],
        }
    )
    pins = pd.DataFrame(
        {
            "area": ["Alpha Block 1", "Beta Town"],
            "area_root": ["Alpha", "Beta Town"],
            "centre_lat": [CENTRE_LAT, None],
            "centre_lon": [CENTRE_LON, None],
        }
    )
    return price, yield_table, growth, pins


def make_profiles():
    price, yield_table, growth, pins = make_inputs()
    return build_area_profiles(price, yield_table, growth, pins, CENTRE_LAT, CENTRE_LON)


def pick(table, purpose, type_group, area):
    """Return the one row of a group."""
    rows = table[
        (table["purpose"] == purpose)
        & (table["type_group"] == type_group)
        & (table["area"] == area)
    ]
    assert len(rows) == 1
    return rows.iloc[0]


def test_rows_and_columns_stay_the_same():
    table = make_profiles()
    assert len(table) == 4
    assert list(table.columns) == PROFILE_COLUMNS


def test_growth_goes_through_area_root_and_is_labelled():
    table = make_profiles()
    sub_area = pick(table, "sale", "flat", "Alpha Block 1")
    assert sub_area["growth_scope"] == "parent area"
    assert sub_area["growth_place"] == "Alpha"
    assert sub_area["growth_ratio"] == 2.0  # 2.004 rounded half up to 2 digits
    root_area = pick(table, "sale", "flat", "Beta Town")
    assert root_area["growth_scope"] == "area"
    assert root_area["growth_confidence"] == "low"


def test_growth_matches_purpose_and_skips_plots():
    table = make_profiles()
    assert pick(table, "rent", "flat", "Alpha Block 1")["growth_ratio"] == 2.5
    assert pd.isna(pick(table, "sale", "plot", "Alpha Block 1")["growth_ratio"])


def test_yield_joins_by_area_and_type_with_quality():
    table = make_profiles()
    solid = pick(table, "sale", "flat", "Alpha Block 1")
    assert solid["gross_yield_percent"] == 4.5
    assert solid["yield_quality"] == "ok"
    noisy = pick(table, "sale", "flat", "Beta Town")
    assert noisy["yield_quality"] == "noisy"
    assert noisy["yield_sale_listings"] == 12
    plot = pick(table, "sale", "plot", "Alpha Block 1")
    assert pd.isna(plot["gross_yield_percent"])
    assert pd.isna(plot["yield_quality"])


def test_yield_quality_rule():
    assert yield_quality(20, 20) == "ok"
    assert yield_quality(19, 40) == "noisy"
    assert yield_quality(None, 40) is None


def test_distance_is_zero_at_the_centre_and_missing_without_a_pin():
    table = make_profiles()
    assert abs(pick(table, "sale", "flat", "Alpha Block 1")["dist_centre_km"]) < 0.01
    assert pd.isna(pick(table, "sale", "flat", "Beta Town")["dist_centre_km"])


def test_clean_table_has_no_problems():
    assert profile_problems(make_profiles()) == []


def test_problems_are_found():
    table = make_profiles()
    duplicated = pd.concat([table, table.iloc[[0]]], ignore_index=True)
    assert "duplicate rows for the same purpose, type group and area" in profile_problems(
        duplicated
    )

    far = table.copy()
    far.loc[0, "dist_centre_km"] = 999.0
    assert "dist_centre_km is outside 0 to 150" in profile_problems(far)

    plot_growth = table.copy()
    plot_row = plot_growth.index[plot_growth["type_group"] == "plot"][0]
    plot_growth.loc[plot_row, "growth_ratio"] = 1.5
    plot_growth.loc[plot_row, "growth_ci_low"] = 1.0
    plot_growth.loc[plot_row, "growth_ci_high"] = 2.0
    plot_growth.loc[plot_row, "growth_scope"] = "area"
    plot_growth.loc[plot_row, "growth_confidence"] = "high"
    assert "a plot row has growth or yield" in profile_problems(plot_growth)
