"""Helpers for the price estimator page: model input, price range and the reasons behind it.

Nothing here reads listing rows. The app page and the smoke test share these functions.
"""
import hashlib
import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from feature_utils import distance_km
from insights_utils import load_typical_error_percent
from interval_utils import group_keys
from model_utils import CATEGORY_COLUMNS, build_matrix
from shap_utils import merge_shap_columns

MODEL_DIR = Path(__file__).resolve().parents[1] / "models"
SQ_FT_PER_SQ_YD = 9
SIZE_RATIO_LIMIT = 3.0  # a size this many times above or below the typical size gets a note
MAX_PUSH_GAP = 0.001  # largest allowed gap between the SHAP sum and the forest output

# Median error on areas the model had not seen, listings with a price reference
# (DECISIONS RESULT after 5.9h). Step 7.9 reads these numbers from the reports instead.
TYPICAL_ERROR_PERCENT = load_typical_error_percent()

# Plain English names for the model features. Features with the same name are added together.
DRIVER_LABELS = {
    "log_area_sq_yd": "Size",
    "latitude": "Location",
    "longitude": "Location",
    "dist_centre_km": "Location",
    "type_group": "Property type",
    "bedrooms": "Bedrooms",
    "bathrooms": "Bathrooms",
    "floor_num": "Floor",
    "age_known": "Building age",
    "property_age": "Building age",
    "off_plan": "Still being built",
    "years_to_completion": "Still being built",
    "furnished_tag": "Furnished",
    "parking_mentioned": "Parking",
    "parking_clean": "Parking",
    "is_commercial": "Commercial use",
}


def read_json(name, model_dir=MODEL_DIR):
    """Read one JSON file from the models folder."""
    with (Path(model_dir) / name).open(encoding="utf-8") as handle:
        return json.load(handle)


def sha256_of(path):
    """SHA-256 of a file, read in blocks."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_forest(family, manifest, model_dir=MODEL_DIR):
    """Load a saved forest after checking that the file matches the manifest."""
    info = manifest["families"][family]
    path = Path(model_dir) / info["file"]
    if sha256_of(path) != info["sha256"]:
        raise ValueError("model file does not match the manifest: " + info["file"])
    return joblib.load(path)


def version_problems(manifest):
    """Messages about library versions that differ from the ones used to save the models."""
    saved = manifest["versions"]["scikit_learn"]
    if sklearn.__version__ != saved:
        return [
            "scikit-learn is " + sklearn.__version__ + " but the models were saved with " + saved
        ]
    return []


def segment_name(type_group, commercial):
    """Segment used by the range factors: the type group, plots by commercial wording."""
    if type_group == "plot":
        return "plot_c1" if commercial else "plot_c0"
    return type_group


def size_in_sq_yd(size, unit):
    """Convert a size to square yards (1 sq yd = 9 sq ft). Marla and Kanal are never converted."""
    if not size > 0:
        raise ValueError("size must be above zero")
    if unit == "sq ft":
        return size / SQ_FT_PER_SQ_YD
    if unit == "sq yd":
        return float(size)
    raise ValueError("unknown size unit: " + str(unit))


def size_note(size_sq_yd, typical_sq_yd):
    """A short warning when the size is far from the typical size of the area, else None."""
    if typical_sq_yd is None or not typical_sq_yd > 0:
        return None
    ratio = size_sq_yd / typical_sq_yd
    ending = " than most listings in this area, so the estimate is less reliable."
    if ratio > SIZE_RATIO_LIMIT:
        return "This size is much larger" + ending
    if ratio < 1 / SIZE_RATIO_LIMIT:
        return "This size is much smaller" + ending
    return None


def optional_number(value):
    """A float, or missing (NaN) when the person did not give the value."""
    return float("nan") if value is None else float(value)


def feature_values(details, latitude, longitude, centre_lat, centre_lon):
    """Every model feature the app can fill, in the units of the training table.

    Values the person did not give stay missing. The forest accepts missing values.
    """
    age = details.get("age_years")
    parking = details.get("parking")
    off_plan = bool(details.get("off_plan"))
    return {
        "log_area_sq_yd": math.log(details["size_sq_yd"]),
        "latitude": float(latitude),
        "longitude": float(longitude),
        "dist_centre_km": float(distance_km(latitude, longitude, centre_lat, centre_lon)),
        "type_group": details["type_group"],
        "bedrooms": optional_number(details.get("bedrooms")),
        "bathrooms": optional_number(details.get("bathrooms")),
        "floor_num": optional_number(details.get("floor")),
        "age_known": 0 if age is None else 1,
        "property_age": optional_number(age),
        "off_plan": 1 if off_plan else 0,
        "years_to_completion": (
            optional_number(details.get("years_to_completion")) if off_plan else float("nan")
        ),
        "furnished_tag": 1 if details.get("furnished") else 0,
        "parking_mentioned": 0 if parking in (None, 0) else 1,
        "parking_clean": optional_number(parking),
        "is_commercial": 1 if details.get("commercial") else 0,
    }


def model_input(feature_names, values, category_values, matrix_columns):
    """One row with the exact matrix columns of a saved forest."""
    missing = [name for name in feature_names if name not in values]
    if missing:
        raise KeyError("missing feature values: " + ", ".join(missing))
    frame = pd.DataFrame([{name: values[name] for name in feature_names}])
    for name, allowed in category_values.items():
        if name in frame.columns:
            if frame.loc[0, name] not in allowed:
                raise ValueError("unknown " + name + ": " + str(frame.loc[0, name]))
            # All categories are listed, so every 0/1 column exists even for one row
            frame[name] = pd.Categorical(frame[name], categories=allowed)
    matrix = build_matrix(frame, feature_names)
    return matrix[list(matrix_columns)]


def model_array(model, matrix):
    """Named columns if the forest was fitted with names, plain numbers if it was not."""
    return matrix if hasattr(model, "feature_names_in_") else matrix.to_numpy()


def price_range(config, family, segment, status, level, predicted):
    """Low and high end of the range, and the group key whose factors were used."""
    info = config["families"][family]
    if info["grouping"] != "segment_status":
        raise ValueError("unsupported range grouping: " + str(info["grouping"]))
    key = group_keys("segment_status", [segment], [status], ["mid"])[0]
    factors = info["factors"].get(key) or info["factors"]["_all"]
    pair = factors[str(level)]
    return predicted * pair["low_factor"], predicted * pair["high_factor"], key


def run_estimate(model, family, manifest, config, details, latitude, longitude, status, level):
    """Estimated price (PKR), its range and the model input row."""
    info = manifest["families"][family]
    values = feature_values(
        details, latitude, longitude, manifest["centre_latitude"], manifest["centre_longitude"]
    )
    matrix = model_input(
        info["feature_names"], values, info["category_values"], info["matrix_columns"]
    )
    log_price = float(model.predict(model_array(model, matrix))[0])
    price = math.exp(log_price)
    segment = segment_name(details["type_group"], details.get("commercial"))
    low, high, key = price_range(config, family, segment, status, level, price)
    return {
        "price": price,
        "low": low,
        "high": high,
        "group": key,
        "log_price": log_price,
        "matrix": matrix,
    }


def make_explainer(model):
    """SHAP explainer for a forest. The shap import sits here so other helpers work without it."""
    import shap

    return shap.TreeExplainer(model)


def explain_one(model, explainer, matrix):
    """SHAP values (one row) and the base value for one model input row."""
    rows = model_array(model, matrix)
    values = np.asarray(explainer.shap_values(rows, check_additivity=False))
    expected = float(np.ravel(explainer.expected_value)[0])
    if values.shape != rows.shape:
        raise ValueError(
            "unexpected shap shape " + str(values.shape) + " for rows " + str(rows.shape)
        )
    return values, expected


def driver_table(values, columns, expected, predicted_log):
    """Plain English drivers sorted by size, and the gap between the SHAP sum and the estimate.

    effect_percent = exp(push) - 1, the change of the price compared with an average listing.
    """
    merged = merge_shap_columns(values, columns, CATEGORY_COLUMNS)
    pushes = merged.iloc[0]
    gap = abs(expected + float(pushes.sum()) - predicted_log)
    totals = {}
    for feature, push in pushes.items():
        label = DRIVER_LABELS.get(feature, feature)
        totals[label] = totals.get(label, 0.0) + float(push)
    table = pd.DataFrame({"driver": list(totals), "push": list(totals.values())})
    table["effect_percent"] = (np.exp(table["push"]) - 1) * 100
    order = table["push"].abs().sort_values(ascending=False).index
    return table.loc[order].reset_index(drop=True), gap
