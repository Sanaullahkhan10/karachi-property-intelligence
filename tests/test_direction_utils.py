import math

import numpy as np
import pandas as pd
import pytest

import direction_utils


def test_text_feature_gets_one_band_per_value():
    values = pd.Series(["house", "flat", "house", "flat", "plot"])
    labels, order = direction_utils.band_labels(values)
    assert order == {"flat": 0, "house": 1, "plot": 2}
    assert list(labels) == ["house", "flat", "house", "flat", "plot"]


def test_few_values_get_exact_bands_and_missing_comes_last():
    values = pd.Series([2.0, 3.0, np.nan, 2.0, 5.0])
    labels, order = direction_utils.band_labels(values)
    assert order == {"2": 0, "3": 1, "5": 2, "missing": 3}
    assert list(labels) == ["2", "3", "missing", "2", "5"]


def test_many_values_get_quantile_bands():
    values = pd.Series(range(1, 101))
    labels, order = direction_utils.band_labels(values)
    assert list(order) == ["1 to 20", "21 to 40", "41 to 60", "61 to 80", "81 to 100"]
    assert list(labels).count("1 to 20") == 20


def test_same_band_text_twice_raises():
    labels = np.full(3, "missing", dtype=object)
    order = {}
    direction_utils.add_band(labels, order, np.array([True, False, False]), "x")
    with pytest.raises(ValueError):
        direction_utils.add_band(labels, order, np.array([False, True, False]), "x")


def make_inputs():
    """90 made-up rows: flag 0 pushes -0.2 (40 rows), flag 1 pushes +0.2 (40), flag 2 only 10."""
    flag = [0] * 40 + [1] * 40 + [2] * 10
    push = [-0.2] * 40 + [0.2] * 40 + [1.0] * 10
    features = pd.DataFrame({"flag": flag, "latitude": [25.0] * 90})
    shap_values = pd.DataFrame({"flag": push, "latitude": [0.5] * 90})
    return shap_values, features


def test_direction_table_averages_by_band_and_hides_small_bands():
    shap_values, features = make_inputs()
    table = direction_utils.direction_table(shap_values, features, "sale_home")
    # latitude is skipped and the band with 10 rows is hidden
    assert list(table["feature"]) == ["flag", "flag"]
    assert list(table["band"]) == ["0", "1"]
    assert list(table["rows"]) == [40, 40]
    expected = [100 * (math.exp(-0.2) - 1), 100 * (math.exp(0.2) - 1)]
    assert table["mean_push_percent"].tolist() == pytest.approx(expected)
    assert table["feature_rows_shown_percent"].iloc[0] == pytest.approx(100 * 80 / 90)
    assert direction_utils.direction_problems(table) == []


def test_log_feature_is_shown_in_the_original_unit():
    features = pd.DataFrame({"log_area_sq_yd": np.log([50.0] * 40 + [200.0] * 40)})
    shap_values = pd.DataFrame({"log_area_sq_yd": [-0.1] * 40 + [0.1] * 40})
    table = direction_utils.direction_table(shap_values, features, "sale_home")
    assert list(table["feature"]) == ["area_sq_yd", "area_sq_yd"]
    assert list(table["band"]) == ["50", "200"]


def test_missing_values_get_their_own_band():
    features = pd.DataFrame({"parking": [1.0] * 35 + [np.nan] * 35 + [0.0] * 35})
    shap_values = pd.DataFrame({"parking": [0.1] * 35 + [0.0] * 35 + [-0.1] * 35})
    table = direction_utils.direction_table(shap_values, features, "rent_home")
    assert list(table["band"]) == ["0", "1", "missing"]
    assert list(table["band_order"]) == [0, 1, 2]
    assert table["mean_push_percent"].iloc[2] == pytest.approx(0.0)


def test_row_count_mismatch_raises():
    shap_values, features = make_inputs()
    with pytest.raises(ValueError):
        direction_utils.direction_table(shap_values.iloc[:50], features, "sale_home")


def test_missing_shap_column_raises():
    shap_values, features = make_inputs()
    with pytest.raises(ValueError):
        direction_utils.direction_table(shap_values.drop(columns=["flag"]), features, "x")


def good_table():
    """A made-up direction table with two valid bands."""
    return pd.DataFrame({
        "family": ["sale_home", "sale_home"],
        "feature": ["flag", "flag"],
        "band": ["0", "1"],
        "band_order": [0, 1],
        "rows": [40, 45],
        "sample_rows": [100, 100],
        "mean_push_percent": [-18.1, 22.1],
        "feature_rows_shown_percent": [85.0, 85.0],
    })


def test_good_table_has_no_problems():
    assert direction_utils.direction_problems(good_table()) == []


def test_wrong_columns_are_reported():
    table = good_table().rename(columns={"band": "listing_title"})
    assert direction_utils.direction_problems(table) == ["columns differ from the expected list"]


def test_small_band_is_reported():
    table = good_table()
    table.loc[0, "rows"] = 29
    assert direction_utils.direction_problems(table) == ["a band has fewer than 30 rows"]


def test_duplicate_band_is_reported():
    table = good_table()
    table.loc[1, "band"] = "0"
    problems = direction_utils.direction_problems(table)
    assert "the same band appears twice for a feature" in problems


def test_coordinate_feature_is_reported():
    table = good_table()
    table["feature"] = "latitude"
    problems = direction_utils.direction_problems(table)
    assert "latitude or longitude is in the table" in problems


def test_missing_value_is_reported():
    table = good_table()
    table.loc[0, "mean_push_percent"] = None
    assert "table has missing values" in direction_utils.direction_problems(table)


def test_empty_table_is_reported():
    table = good_table().iloc[0:0]
    assert "table is empty" in direction_utils.direction_problems(table)


def test_non_whole_values_under_100_use_two_digits():
    values = pd.Series([i / 10 for i in range(1, 101)])
    labels, order = direction_utils.band_labels(values)
    assert list(order)[:2] == ["0.10 to 2.00", "2.10 to 4.00"]
    assert len(labels) == 100
