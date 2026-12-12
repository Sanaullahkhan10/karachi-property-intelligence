import numpy as np
import pandas as pd
import pytest

from model_utils import build_matrix, make_models


def make_frame():
    # Made-up rows with a number, a missing value, a true/false column and a category.
    return pd.DataFrame({
        "log_area_sq_yd": [4.0, 4.5, 5.0, 5.5],
        "bedrooms": [2.0, np.nan, 3.0, 4.0],
        "off_plan": [True, False, False, True],
        "type_group": ["flat", "house", "flat", "portion"],
    })


def test_true_false_columns_become_numbers():
    matrix = build_matrix(make_frame(), ["log_area_sq_yd", "off_plan"])
    assert matrix["off_plan"].tolist() == [1.0, 0.0, 0.0, 1.0]


def test_missing_values_stay_missing():
    matrix = build_matrix(make_frame(), ["bedrooms"])
    assert int(matrix["bedrooms"].isnull().sum()) == 1


def test_category_column_becomes_one_column_per_value():
    matrix = build_matrix(make_frame(), ["type_group"])
    expected = ["type_group_flat", "type_group_house", "type_group_portion"]
    assert sorted(matrix.columns) == expected
    assert matrix.loc[0, "type_group_flat"] == 1.0


def test_text_features_are_rejected():
    frame = make_frame()
    frame["note"] = ["a", "b", "c", "d"]
    with pytest.raises(ValueError):
        build_matrix(frame, ["note"])


def test_models_accept_missing_values_and_repeat_exactly():
    generator = np.random.default_rng(1)
    x = pd.DataFrame({"a": generator.normal(size=60), "b": generator.normal(size=60)})
    x.loc[::7, "b"] = np.nan
    y = 2 * x["a"] + generator.normal(scale=0.1, size=60)
    for name in make_models():
        first = make_models()[name].fit(x, y).predict(x)
        second = make_models()[name].fit(x, y).predict(x)
        assert np.isfinite(first).all()
        assert np.allclose(first, second)
