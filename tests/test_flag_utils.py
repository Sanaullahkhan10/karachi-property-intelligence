"""Tests for src/flag_utils.py. All tables are small and made up (no real listings)."""
import numpy as np
import pandas as pd

from flag_utils import (
    NOT_COMMERCIAL_PATTERN,
    find_commercial,
    is_price_flagged,
    make_area_ratio,
    make_model_ready,
    make_price_check,
    make_price_check_reason,
    make_price_ratio,
    make_years_to_completion,
    reference_median,
)

LIMITS = {
    "low_limit": 0.33,
    "high_limit": 3.0,
    "plot_low_limit": 0.2,
    "plot_high_limit": 5.0,
    "area_ratio_suspect": 4.0,
}


def make_reference_table():
    """Return 16 made-up rows for the reference median tests."""
    columns = ["purpose", "type_group", "area", "area_root", "ref_split", "area_quality", "price_per_sq_yd"]
    records = [
        # rows 0 to 2: flats in area A (3 rows) get the area median
        ["sale", "flat", "A", "R", 0, "ok", 100.0],
        ["sale", "flat", "A", "R", 0, "ok", 200.0],
        ["sale", "flat", "A", "R", 0, "ok", 300.0],
        # rows 3 and 4: flats in area B (2 rows) fall back to root R (5 eligible rows)
        ["sale", "flat", "B", "R", 0, "ok", 400.0],
        ["sale", "flat", "B", "R", 0, "ok", 600.0],
        # row 5: a flat alone in area C and root S has no reference
        ["sale", "flat", "C", "S", 0, "ok", 1000.0],
        # row 6: not eligible, so it must not change any median
        ["sale", "flat", "A", "R", 0, "ok", 9999.0],
        # rows 7 to 9: plots in a small area have no area reference and no fallback
        ["sale", "plot", "P", "Q", 0, "small", 10.0],
        ["sale", "plot", "P", "Q", 0, "small", 20.0],
        ["sale", "plot", "P", "Q", 0, "small", 30.0],
        # rows 10 to 15: residential and commercial plots of area D are separate groups
        ["sale", "plot", "D", "Q", 0, "ok", 10.0],
        ["sale", "plot", "D", "Q", 0, "ok", 20.0],
        ["sale", "plot", "D", "Q", 0, "ok", 30.0],
        ["sale", "plot", "D", "Q", 1, "ok", 100.0],
        ["sale", "plot", "D", "Q", 1, "ok", 200.0],
        ["sale", "plot", "D", "Q", 1, "ok", 300.0],
    ]
    return pd.DataFrame(records, columns=columns)


def test_find_commercial_word_in_title_or_place():
    titles = pd.Series(["commercial plot", "residential plot", "plot for sale"])
    places = pd.Series(["clifton", "clifton", "bukhari commercial area"])
    result = find_commercial(titles, places, NOT_COMMERCIAL_PATTERN)
    assert result.tolist() == [1, 0, 1]


def test_find_commercial_ignores_near_and_non_phrases():
    titles = pd.Series([
        "plot near commercial market",
        "non commercial plot",
        "not commercial plot",
        "plot facing commercial area",
        "commercial plot near commercial market",
    ])
    places = pd.Series(["clifton"] * 5)
    result = find_commercial(titles, places, NOT_COMMERCIAL_PATTERN)
    assert result.tolist() == [0, 0, 0, 0, 1]


def test_reference_median_levels_and_values():
    table = make_reference_table()
    eligible = pd.Series([True] * 6 + [False] + [True] * 9)
    level, median = reference_median(table, eligible, 3)
    assert level.tolist() == ["area"] * 3 + ["area_root"] * 2 + ["none"] * 5 + ["area"] * 6
    assert median.iloc[:5].tolist() == [200.0, 200.0, 200.0, 300.0, 300.0]
    assert median.iloc[5:10].isna().all()
    assert median.iloc[10:].tolist() == [20.0, 20.0, 20.0, 200.0, 200.0, 200.0]


def test_reference_median_needs_enough_rows():
    table = make_reference_table()
    eligible = pd.Series([True] * 6 + [False] + [True] * 9)
    level, median = reference_median(table, eligible, 6)
    assert (level == "none").all()
    assert median.isna().all()


def test_make_price_ratio_only_for_rows_with_reference():
    price = pd.Series([100.0, 200.0, 300.0])
    reference = pd.Series([200.0, np.nan, 100.0])
    has_ref = pd.Series([True, False, True])
    ratio = make_price_ratio(price, reference, has_ref)
    assert ratio.iloc[0] == 0.5
    assert pd.isna(ratio.iloc[1])
    assert ratio.iloc[2] == 3.0


def test_make_area_ratio_uses_typical_area_for_same_bedrooms():
    table = pd.DataFrame({
        "purpose": ["sale"] * 8,
        "type_group": ["flat"] * 5 + ["plot", "flat", "flat"],
        "bedrooms": [2.0, 2.0, 2.0, 2.0, 3.0, np.nan, 12.0, 2.0],
        "area_sq_yd": [100.0, 100.0, 100.0, 400.0, 150.0, 500.0, 100.0, 100.0],
    })
    # row 4 has a group of 1 row, row 5 is a plot, row 6 has 12 bedrooms, row 7 is not eligible
    eligible = pd.Series([True] * 7 + [False])
    is_plot = table["type_group"] == "plot"
    result = make_area_ratio(table, eligible, is_plot, 3)
    assert result.iloc[:4].tolist() == [1.0, 1.0, 1.0, 4.0]
    assert result.iloc[4:].isna().all()


def test_make_price_check_reason_labels():
    usable = pd.Series([True, True, True, True, False, False])
    is_wide = pd.Series([False, False, False, True, False, True])
    eligible = usable & ~is_wide
    has_ref = pd.Series([True, False, True, False, False, False])
    result = make_price_check_reason(eligible, has_ref, usable, is_wide)
    assert result.tolist() == [
        "checked",
        "no_reference",
        "checked",
        "wide_area",
        "bad_area_or_price",
        "bad_area_or_price",
    ]


def test_make_price_check_labels():
    has_ref = pd.Series([True] * 8 + [False] + [True] * 4)
    ratio = pd.Series([1.0, 0.2, 0.2, 4.0, 0.25, 0.1, 4.0, 6.0, np.nan, 0.33, 3.0, 0.2, 4.0])
    area_ratio = pd.Series([1.0, 1.0, 5.0, 1.0, np.nan, np.nan, np.nan, np.nan, np.nan, 1.0, 1.0, np.nan, 5.0])
    is_plot = pd.Series([False] * 4 + [True] * 4 + [False] * 5)
    result = make_price_check(has_ref, ratio, area_ratio, is_plot, **LIMITS)
    assert result.tolist() == [
        "ok",                 # normal ratio
        "price_low",          # cheap, but the area is normal
        "area_unit_suspect",  # cheap and a very big area for its bedrooms
        "price_high",
        "ok",                 # plot at 0.25 is inside the wider plot limits
        "price_low",          # plot below 0.2
        "ok",                 # plot at 4.0 is inside the wider plot limits
        "price_high",         # plot above 5.0
        "not_checked",        # no reference
        "ok",                 # exactly on the low limit is still ok
        "ok",                 # exactly on the high limit is still ok
        "price_low",          # cheap and no area ratio
        "price_high",         # expensive rows are never unit suspects
    ]


def test_make_price_check_plot_is_never_unit_suspect():
    result = make_price_check(
        pd.Series([True]), pd.Series([0.1]), pd.Series([9.0]), pd.Series([True]), **LIMITS
    )
    assert result.tolist() == ["price_low"]


def test_is_price_flagged_and_make_model_ready():
    price_check = pd.Series(["ok", "price_low", "price_high", "area_unit_suspect", "not_checked", "ok"])
    usable = pd.Series([True, True, True, True, True, False])
    flagged = is_price_flagged(price_check)
    assert flagged.tolist() == [False, True, True, True, False, False]
    assert make_model_ready(usable, flagged).tolist() == [1, 0, 0, 0, 1, 0]


def test_make_years_to_completion_only_for_future_years():
    status = pd.Series(["ok", "future_year", "future_year", "no_number"])
    future = status == "future_year"
    year = pd.Series([2015.0, 2028.0, 2030.0, np.nan])
    result = make_years_to_completion(future, year, 2026)
    assert result.iloc[1] == 2.0
    assert result.iloc[2] == 4.0
    assert result.iloc[[0, 3]].isna().all()
