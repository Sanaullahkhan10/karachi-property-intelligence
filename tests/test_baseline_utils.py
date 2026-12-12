import pandas as pd

from baseline_utils import (
    fit_baseline,
    levels_for_family,
    make_area_key,
    predict_price_per_sq_yd,
)


def make_train():
    # Made-up training rows: flats in areas A and B, houses in area A, five rows each.
    rows = []
    for _ in range(5):
        rows.append({"area_key": "A", "type_group": "flat", "price_per_sq_yd": 100.0})
        rows.append({"area_key": "B", "type_group": "flat", "price_per_sq_yd": 300.0})
        rows.append({"area_key": "A", "type_group": "house", "price_per_sq_yd": 200.0})
    return pd.DataFrame(rows)


def predict_one(area_key, type_group, min_rows=5):
    levels = levels_for_family("sale_home")
    tables = fit_baseline(make_train(), levels, min_rows)
    row = pd.DataFrame([{"area_key": area_key, "type_group": type_group}])
    values, used = predict_price_per_sq_yd(tables, levels, row)
    return float(values[0]), int(used[0])


def test_known_area_and_type_uses_the_first_level():
    assert predict_one("A", "flat") == (100.0, 0)


def test_known_area_with_a_new_type_uses_the_area_level():
    assert predict_one("A", "portion") == (150.0, 1)


def test_new_area_with_a_known_type_uses_the_type_level():
    assert predict_one("C", "flat") == (200.0, 2)


def test_new_area_and_new_type_use_the_family_median():
    assert predict_one("C", "other") == (200.0, 3)


def test_groups_with_too_few_rows_are_skipped():
    assert predict_one("A", "flat", min_rows=6) == (150.0, 1)


def test_plots_use_the_commercial_flag_in_their_levels():
    assert levels_for_family("sale_plot")[0] == ["area_key", "is_commercial"]


def test_small_and_wide_areas_become_other():
    keys = make_area_key(["A", "B", "C"], ["ok", "small", "wide"])
    assert keys == ["A", "Other", "Other"]
