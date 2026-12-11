import pandas as pd

import export_utils


def good_table():
    """A made-up table with two valid groups."""
    return pd.DataFrame({
        "purpose": ["sale", "rent"],
        "type_group": ["flat", "flat"],
        "area": ["Test Area", "Test Area"],
        "listings": [40, 35],
        "median_price_per_sq_yd": [100.0, 2.0],
        "p25_price_per_sq_yd": [80.0, 1.5],
        "p75_price_per_sq_yd": [120.0, 2.5],
        "median_price_pkr": [5000000.0, 90000.0],
        "median_area_sq_yd": [50.0, 45.0],
    })


def test_good_table_has_no_problems():
    assert export_utils.area_table_problems(good_table()) == []


def test_wrong_columns_are_reported():
    table = good_table().rename(columns={"area": "listing_title"})
    assert export_utils.area_table_problems(table) == ["columns differ from the expected list"]


def test_small_group_is_reported():
    table = good_table()
    table.loc[0, "listings"] = 29
    assert export_utils.area_table_problems(table) == ["a group has fewer than 30 listings"]


def test_duplicate_key_is_reported():
    table = good_table()
    table.loc[1, ["purpose", "type_group", "area"]] = ["sale", "flat", "Test Area"]
    problems = export_utils.area_table_problems(table)
    assert "the same purpose, type group and area appears twice" in problems


def test_missing_value_is_reported():
    table = good_table()
    table.loc[0, "median_area_sq_yd"] = None
    assert "table has missing values" in export_utils.area_table_problems(table)


def test_unknown_purpose_is_reported():
    table = good_table()
    table.loc[0, "purpose"] = "lease"
    problems = export_utils.area_table_problems(table)
    assert "purpose has a value other than sale or rent" in problems


def test_wrong_quantile_order_is_reported():
    table = good_table()
    table.loc[0, "p25_price_per_sq_yd"] = 150.0
    assert "p25, median and p75 are not in order" in export_utils.area_table_problems(table)


def test_empty_table_is_reported():
    table = good_table().iloc[0:0]
    assert "table is empty" in export_utils.area_table_problems(table)
