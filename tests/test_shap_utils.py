"""Tests for the SHAP helpers (made-up numbers only)."""

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor

from shap_utils import (
    additivity_gaps,
    explain_rows,
    feature_name_of,
    importance_table,
    merge_shap_columns,
    pick_row_order,
    split_half_agreement,
)


def test_pick_row_order_is_complete_and_fixed():
    order = pick_row_order(10, 42)
    assert sorted(order) == list(range(10))
    assert list(pick_row_order(10, 42)) == list(order)
    assert list(pick_row_order(10, 43)) != list(order)


def test_feature_name_of_merges_only_category_columns():
    assert feature_name_of("type_group_flat", ["type_group"]) == "type_group"
    assert feature_name_of("log_area_sq_yd", ["type_group"]) == "log_area_sq_yd"
    assert feature_name_of("type_group", ["type_group"]) == "type_group"


def test_merge_shap_columns_adds_dummies_row_by_row():
    values = np.array([[1.0, 2.0, 3.0, 4.0], [0.5, -1.0, 0.25, 0.0]])
    columns = ["a", "type_group_x", "type_group_y", "b"]
    merged = merge_shap_columns(values, columns, ["type_group"])
    assert list(merged.columns) == ["a", "type_group", "b"]
    assert list(merged["type_group"]) == [5.0, -0.75]
    assert list(merged["a"]) == [1.0, 0.5]
    assert values[0, 1] == 2.0  # the input is not changed


def test_importance_table_values_and_order():
    merged = pd.DataFrame({"small": [0.1, -0.1], "big": [0.5, -0.5]})
    table = importance_table(merged, "demo")
    assert list(table["feature"]) == ["big", "small"]
    assert list(table["rank"]) == [1, 2]
    assert table["mean_abs_shap"].iloc[0] == pytest.approx(0.5)
    assert table["share_percent"].iloc[0] == pytest.approx(500 / 6)
    assert table["share_percent"].sum() == pytest.approx(100)
    assert table["typical_effect_percent"].iloc[0] == pytest.approx((np.exp(0.5) - 1) * 100)
    assert set(table["family"]) == {"demo"}
    assert set(table["rows_explained"]) == {2}


def test_importance_table_with_no_effect_has_no_missing_values():
    merged = pd.DataFrame({"a": [0.0, 0.0], "b": [0.0, 0.0]})
    table = importance_table(merged, "demo")
    assert list(table["share_percent"]) == [0.0, 0.0]
    assert not table.isnull().any().any()


def test_additivity_gaps():
    values = np.array([[1.0, 2.0], [0.0, 0.0]])
    gaps = additivity_gaps(values, 0.5, np.array([3.5, 1.0]))
    assert list(gaps) == pytest.approx([0.0, 0.5])


def test_split_half_agreement():
    same_a = pd.DataFrame({"a": [3.0, -3.0], "b": [2.0, -2.0], "c": [1.0, -1.0]})
    same_b = pd.DataFrame({"a": [3.0, 3.0], "b": [2.0, 2.0], "c": [1.0, 1.0]})
    reversed_b = pd.DataFrame({"a": [1.0, 1.0], "b": [2.0, 2.0], "c": [3.0, 3.0]})
    assert split_half_agreement(same_a, same_b) == pytest.approx(1.0)
    assert split_half_agreement(same_a, reversed_b) == pytest.approx(-1.0)


def test_explain_rows_adds_up_with_missing_values():
    # A small forest trained on made-up data where two features have missing values
    rng = np.random.default_rng(0)
    data = pd.DataFrame({
        "x1": rng.normal(size=300),
        "x2": rng.normal(size=300),
        "x3": rng.normal(size=300),
    })
    target = 2 * data["x1"] + data["x2"] + rng.normal(scale=0.1, size=300)
    data.loc[rng.random(300) < 0.3, "x2"] = np.nan
    data.loc[rng.random(300) < 0.1, "x3"] = np.nan
    model = RandomForestRegressor(n_estimators=20, min_samples_leaf=3, random_state=42)
    model.fit(data, target)

    rows = data.iloc[:25]
    assert rows.isna().any(axis=1).any()  # the test must include rows with missing values
    values, expected = explain_rows(model, rows)
    assert values.shape == rows.shape
    gaps = additivity_gaps(values, expected, model.predict(rows))
    assert gaps.max() < 1e-3
