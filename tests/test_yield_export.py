import pandas as pd

import export_yield_utils


def good_table():
    """A made-up table with two valid groups (yields 6.0 and 9.0)."""
    return pd.DataFrame({
        "area": ["Area A", "Area B"],
        "type_group": ["flat", "house"],
        "sale_listings": [12, 20],
        "rent_listings": [15, 11],
        "median_sale_per_sq_yd": [100000.0, 200000.0],
        "median_rent_per_sq_yd": [500.0, 1500.0],
        "gross_yield_percent": [6.0, 9.0],
    })


def test_good_table_has_no_problems():
    assert export_yield_utils.yield_table_problems(good_table()) == []


def test_wrong_columns_are_reported():
    table = good_table().rename(columns={"area": "listing_title"})
    assert export_yield_utils.yield_table_problems(table) == [
        "columns differ from the expected list"
    ]


def test_small_sale_group_is_reported():
    table = good_table()
    table.loc[0, "sale_listings"] = 9
    assert export_yield_utils.yield_table_problems(table) == [
        "a group has fewer than 10 sale or rent listings"
    ]


def test_small_rent_group_is_reported():
    table = good_table()
    table.loc[1, "rent_listings"] = 9
    assert export_yield_utils.yield_table_problems(table) == [
        "a group has fewer than 10 sale or rent listings"
    ]


def test_plot_group_is_reported():
    table = good_table()
    table.loc[0, "type_group"] = "plot"
    assert export_yield_utils.yield_table_problems(table) == ["plot rows are not allowed"]


def test_duplicate_key_is_reported():
    table = good_table()
    table.loc[1, ["area", "type_group"]] = ["Area A", "flat"]
    problems = export_yield_utils.yield_table_problems(table)
    assert "the same area and type group appears twice" in problems


def test_missing_value_is_reported():
    table = good_table()
    table.loc[0, "median_rent_per_sq_yd"] = None
    assert "table has missing values" in export_yield_utils.yield_table_problems(table)


def test_wrong_yield_is_reported():
    table = good_table()
    table.loc[0, "gross_yield_percent"] = 9.9
    assert export_yield_utils.yield_table_problems(table) == [
        "gross yield does not match the medians"
    ]


def test_zero_median_is_reported():
    table = good_table()
    table.loc[0, "median_rent_per_sq_yd"] = 0.0
    problems = export_yield_utils.yield_table_problems(table)
    assert "a median price per sq yd is zero or negative" in problems


def test_empty_table_is_reported():
    table = good_table().iloc[0:0]
    assert "table is empty" in export_yield_utils.yield_table_problems(table)
