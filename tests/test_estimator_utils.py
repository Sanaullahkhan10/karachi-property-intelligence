"""Tests for the price estimator helpers. All data is made up."""
import math

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor

import estimator_utils as eu
from export_area_pins import build_pins
from model_utils import build_matrix

CENTRE = (24.9, 67.0)
PIN = (24.95, 67.05)
TYPES = ["flat", "house", "other", "portion"]
FEATURES = ["log_area_sq_yd", "latitude", "longitude", "dist_centre_km", "type_group", "bedrooms"]
COLUMNS = [
    "log_area_sq_yd", "latitude", "longitude", "dist_centre_km", "bedrooms",
    "type_group_flat", "type_group_house", "type_group_other", "type_group_portion",
]


def make_details(**changes):
    details = {"size_sq_yd": 100.0, "type_group": "house", "bedrooms": 4, "bathrooms": 3}
    details.update(changes)
    return details


def make_values(**changes):
    # The pin is a little away from the model centre, so the distance is above zero
    return eu.feature_values(make_details(**changes), PIN[0], PIN[1], *CENTRE)


def estimate(model, details, status="checked"):
    return eu.run_estimate(
        model, "sale_home", make_manifest(), make_config(), details, PIN[0], PIN[1], status, 80
    )


def small_forest(use_names=True):
    # Tiny forest on made-up rows: price grows with size and bedrooms
    rng = np.random.default_rng(42)
    rows = []
    for _ in range(60):
        size = float(rng.uniform(80, 400))
        bedrooms = int(rng.integers(1, 6))
        rows.append(make_values(size_sq_yd=size, bedrooms=bedrooms, type_group=TYPES[bedrooms % 4]))
    frame = pd.DataFrame(rows)
    frame["type_group"] = pd.Categorical(frame["type_group"], categories=TYPES)
    matrix = build_matrix(frame, FEATURES)[COLUMNS]
    target = np.log(1000 * np.exp(frame["log_area_sq_yd"]) * (1 + frame["bedrooms"]))
    model = RandomForestRegressor(n_estimators=10, random_state=42)
    model.fit(matrix if use_names else matrix.to_numpy(), target)
    return model


def make_manifest():
    return {
        "centre_latitude": CENTRE[0],
        "centre_longitude": CENTRE[1],
        "versions": {"scikit_learn": "0.0.0"},
        "families": {
            "sale_home": {
                "file": "sale_home_forest.joblib",
                "sha256": "wrong",
                "feature_names": FEATURES,
                "matrix_columns": COLUMNS,
                "category_values": {"type_group": TYPES},
            }
        },
    }


def make_config():
    pair = {
        "80": {"low_factor": 0.5, "high_factor": 2.0},
        "90": {"low_factor": 0.4, "high_factor": 2.5},
    }
    wide = {
        "80": {"low_factor": 0.25, "high_factor": 4.0},
        "90": {"low_factor": 0.2, "high_factor": 5.0},
    }
    return {
        "families": {
            "sale_home": {
                "grouping": "segment_status",
                "factors": {"_all": pair, "flat": pair, "not_checked": wide},
            }
        }
    }


def test_size_in_sq_yd():
    assert eu.size_in_sq_yd(900, "sq ft") == 100
    assert eu.size_in_sq_yd(120, "sq yd") == 120
    for bad_size in [0, -5, float("nan")]:
        with pytest.raises(ValueError):
            eu.size_in_sq_yd(bad_size, "sq yd")
    with pytest.raises(ValueError):
        eu.size_in_sq_yd(5, "marla")


def test_size_note():
    assert eu.size_note(100, 100) is None
    assert "larger" in eu.size_note(400, 100)
    assert "smaller" in eu.size_note(20, 100)
    assert eu.size_note(100, None) is None
    assert eu.size_note(100, float("nan")) is None


def test_segment_name():
    assert eu.segment_name("flat", False) == "flat"
    assert eu.segment_name("plot", False) == "plot_c0"
    assert eu.segment_name("plot", True) == "plot_c1"


def test_missing_answers_stay_missing():
    values = make_values(age_years=None, parking=None, bedrooms=None)
    assert values["age_known"] == 0
    assert math.isnan(values["property_age"])
    assert values["parking_mentioned"] == 0
    assert math.isnan(values["parking_clean"])
    assert math.isnan(values["bedrooms"])
    assert math.isnan(values["floor_num"])
    assert values["off_plan"] == 0
    assert math.isnan(values["years_to_completion"])


def test_given_answers_are_filled():
    values = make_values(
        age_years=0, parking=2, furnished=True, off_plan=True, years_to_completion=3
    )
    assert values["age_known"] == 1
    assert values["property_age"] == 0
    assert values["parking_mentioned"] == 1
    assert values["parking_clean"] == 2
    assert values["furnished_tag"] == 1
    assert values["off_plan"] == 1
    assert values["years_to_completion"] == 3
    assert make_values(parking=0)["parking_mentioned"] == 0
    assert make_values(parking=0)["parking_clean"] == 0


def test_log_size_and_distance():
    values = make_values(size_sq_yd=100.0)
    assert abs(values["log_area_sq_yd"] - math.log(100)) < 1e-12
    assert values["dist_centre_km"] > 0
    assert abs(values["dist_centre_km"] - make_values()["dist_centre_km"]) < 1e-12
    here = eu.feature_values(make_details(), CENTRE[0], CENTRE[1], *CENTRE)
    assert here["dist_centre_km"] < 1e-6


def test_model_input_has_every_dummy_column():
    values = make_values(type_group="flat")
    matrix = eu.model_input(FEATURES, values, {"type_group": TYPES}, COLUMNS)
    assert list(matrix.columns) == COLUMNS
    assert matrix.shape == (1, len(COLUMNS))
    assert matrix["type_group_flat"].iloc[0] == 1
    dummies = [name for name in COLUMNS if name.startswith("type_group_")]
    assert matrix[dummies].sum(axis=1).iloc[0] == 1


def test_model_input_rejects_bad_values():
    values = make_values()
    with pytest.raises(ValueError):
        eu.model_input(FEATURES, make_values(type_group="villa"), {"type_group": TYPES}, COLUMNS)
    with pytest.raises(KeyError):
        eu.model_input([*FEATURES, "floor_num2"], values, {"type_group": TYPES}, COLUMNS)


def test_price_range_uses_checked_and_not_checked_factors():
    config = make_config()
    low, high, key = eu.price_range(config, "sale_home", "flat", "checked", 80, 1000.0)
    assert (low, high, key) == (500.0, 2000.0, "flat")
    low, high, key = eu.price_range(config, "sale_home", "flat", "not_checked", "90", 1000.0)
    assert (low, high, key) == (200.0, 5000.0, "not_checked")


def test_price_range_falls_back_to_all_groups():
    low, high, key = eu.price_range(make_config(), "sale_home", "house", "checked", 90, 1000.0)
    assert key == "house"
    assert (low, high) == (400.0, 2500.0)


def test_price_range_rejects_other_grouping():
    config = make_config()
    config["families"]["sale_home"]["grouping"] = "family"
    with pytest.raises(ValueError):
        eu.price_range(config, "sale_home", "flat", "checked", 80, 1000.0)


def test_run_estimate_with_and_without_column_names():
    details = make_details(type_group="flat", size_sq_yd=200.0, bedrooms=3)
    prices = []
    for use_names in [True, False]:
        model = small_forest(use_names)
        result = estimate(model, details)
        assert result["low"] < result["price"] < result["high"]
        assert abs(math.log(result["price"]) - result["log_price"]) < 1e-12
        assert result["group"] == "flat"
        assert list(result["matrix"].columns) == COLUMNS
        prices.append(result["price"])
    assert abs(prices[0] - prices[1]) < 1e-6


def test_bigger_home_costs_more_in_the_toy_model():
    model = small_forest()
    small = estimate(model, make_details(type_group="house", size_sq_yd=90.0))
    large = estimate(model, make_details(type_group="house", size_sq_yd=380.0))
    assert large["price"] > small["price"]


def test_driver_table_groups_names_and_checks_the_sum():
    columns = ["log_area_sq_yd", "latitude", "longitude", "dist_centre_km",
               "type_group_flat", "type_group_house", "bedrooms"]
    values = np.array([[0.30, 0.05, -0.02, 0.01, 0.10, -0.04, -0.20]])
    expected = 14.0
    predicted_log = expected + values.sum()
    table, gap = eu.driver_table(values, columns, expected, predicted_log)
    pushes = dict(zip(table["driver"], table["push"], strict=True))
    assert gap < 1e-12
    assert abs(pushes["Location"] - 0.04) < 1e-12
    assert abs(pushes["Property type"] - 0.06) < 1e-12
    assert list(table["driver"]) == ["Size", "Bedrooms", "Property type", "Location"]
    percent = dict(zip(table["driver"], table["effect_percent"], strict=True))
    assert abs(percent["Size"] - (math.exp(0.30) - 1) * 100) < 1e-9
    assert percent["Bedrooms"] < 0
    _, gap = eu.driver_table(values, columns, expected, predicted_log + 0.5)
    assert abs(gap - 0.5) < 1e-12


def test_version_problems():
    manifest = make_manifest()
    assert len(eu.version_problems(manifest)) == 1
    manifest["versions"]["scikit_learn"] = eu.sklearn.__version__
    assert eu.version_problems(manifest) == []


def test_load_forest_checks_the_hash(tmp_path):
    manifest = make_manifest()
    path = tmp_path / "sale_home_forest.joblib"
    joblib.dump(small_forest(), path)
    with pytest.raises(ValueError):
        eu.load_forest("sale_home", manifest, tmp_path)
    manifest["families"]["sale_home"]["sha256"] = eu.sha256_of(path)
    model = eu.load_forest("sale_home", manifest, tmp_path)
    assert hasattr(model, "predict")


def test_build_pins():
    prices = pd.DataFrame({"area": ["B area", "A area", "A area"]})
    centroids = pd.DataFrame({
        "area": ["A area", "B area", "C area"],
        "centre_lat": [24.8, 24.9, 25.0],
        "centre_lon": [67.0, 67.1, 67.2],
        "rows": [50, 60, 70],
    })
    pins = build_pins(centroids, prices)
    assert list(pins.columns) == ["area", "latitude", "longitude"]
    assert list(pins["area"]) == ["A area", "B area"]
    with pytest.raises(ValueError):
        build_pins(centroids.iloc[:1], prices)
    with pytest.raises(ValueError):
        build_pins(pd.concat([centroids, centroids.iloc[:1]]), prices)
    broken = centroids.copy()
    broken.loc[0, "centre_lat"] = float("nan")
    with pytest.raises(ValueError):
        build_pins(broken, prices)
