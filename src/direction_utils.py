"""Direction tables for SHAP values: the average push of each feature band on the price.

The tables hold bands and averages only, never listing rows.
"""
import numpy as np
import pandas as pd
from pandas.api.types import is_numeric_dtype

from format_utils import format_half_up

MIN_BAND_ROWS = 30        # a band with fewer explained rows is not shown
BAND_COUNT = 5            # number of quantile bands for a feature with many values
EXACT_VALUE_LIMIT = 12    # a numeric feature with this many values or fewer gets one band per value
# One coordinate alone says little; dist_centre_km shows the location effect.
SKIP_FEATURES = ["latitude", "longitude"]
MISSING_LABEL = "missing"
TABLE_COLUMNS = [
    "family", "feature", "band", "band_order", "rows", "sample_rows",
    "mean_push_percent", "feature_rows_shown_percent",
]


def display_form(name, values):
    """Return the shown feature name and values (log features are shown in the original unit)."""
    if name.startswith("log_"):
        return name[len("log_"):], np.exp(values.astype(float))
    return name, values


def add_band(labels, order, mask, label):
    """Give the rows in mask the band text label and remember the band position."""
    if label in order:
        raise ValueError("two bands have the same text: " + label)
    labels[mask] = label
    order[label] = len(order)


def band_labels(values):
    """Return (labels, order) for one feature.

    labels: a numpy array with the band text of every row (rows without a value get "missing").
    order: a dict from the band text to its position (the missing band comes last).
    """
    labels = np.full(len(values), MISSING_LABEL, dtype=object)
    order = {}
    known_mask = values.notna().to_numpy()
    if known_mask.any():
        if not is_numeric_dtype(values):
            # Text feature: one band per value
            texts = values.astype(str).to_numpy()
            for value in sorted(set(texts[known_mask])):
                add_band(labels, order, known_mask & (texts == value), value)
        else:
            numbers = values.to_numpy(dtype=float)
            known = numbers[known_mask]
            whole = bool(np.allclose(known, np.round(known), atol=1e-6))
            if len(np.unique(known)) <= EXACT_VALUE_LIMIT:
                # Few values: one band per value
                digits = 0 if whole else 2
                for value in np.unique(known):
                    label = format_half_up(float(value), digits)
                    add_band(labels, order, known_mask & (numbers == value), label)
            else:
                # Many values: quantile bands, named by the lowest and highest value inside
                bands = pd.qcut(values, BAND_COUNT, duplicates="drop")
                codes = bands.cat.codes.to_numpy()
                digits = 0 if (whole or known.max() >= 100) else 1
                for code in sorted(set(codes[codes >= 0])):
                    mask = codes == code
                    low = format_half_up(float(numbers[mask].min()), digits)
                    high = format_half_up(float(numbers[mask].max()), digits)
                    add_band(labels, order, mask, low + " to " + high)
    if (~known_mask).any():
        add_band(labels, order, ~known_mask, MISSING_LABEL)
    return labels, order


def direction_table(shap_columns, feature_values, family, min_rows=MIN_BAND_ROWS):
    """Return the average push of every feature band on the price.

    shap_columns: one column per feature, SHAP values in log price units, one row per explained row.
    feature_values: the original values of the same rows (same row order), one column per feature.
    mean_push_percent = (exp(mean SHAP of the band) - 1) x 100, so +20 means 20 percent higher
    than the average prediction because of this band. Bands with fewer than min_rows rows are
    left out; feature_rows_shown_percent tells how many rows of the feature stay in the table.
    """
    if len(shap_columns) != len(feature_values):
        raise ValueError("the SHAP table and the feature table have different row counts")
    sample_rows = len(feature_values)
    output = []
    for name in feature_values.columns:
        if name in SKIP_FEATURES:
            continue
        if name not in shap_columns.columns:
            raise ValueError("no SHAP column for the feature " + name)
        shown_name, values = display_form(name, feature_values[name])
        labels, order = band_labels(values)
        pushes = shap_columns[name].to_numpy(dtype=float)
        feature_rows = []
        for label, position in order.items():
            mask = labels == label
            count = int(mask.sum())
            if count < min_rows:
                continue
            feature_rows.append({
                "family": family,
                "feature": shown_name,
                "band": label,
                "band_order": position,
                "rows": count,
                "sample_rows": sample_rows,
                "mean_push_percent": 100 * (float(np.exp(pushes[mask].mean())) - 1),
            })
        covered = sum(row["rows"] for row in feature_rows)
        for row in feature_rows:
            row["feature_rows_shown_percent"] = 100 * covered / sample_rows
        output += feature_rows
    return pd.DataFrame(output, columns=TABLE_COLUMNS)


def direction_problems(table, min_rows=MIN_BAND_ROWS):
    """Return a list of problems found in a direction table (empty list = ok)."""
    if list(table.columns) != TABLE_COLUMNS:
        return ["columns differ from the expected list"]
    problems = []
    if len(table) == 0:
        problems.append("table is empty")
    if table.isna().any().any():
        problems.append("table has missing values")
    if (table["rows"] < min_rows).any():
        problems.append("a band has fewer than " + str(min_rows) + " rows")
    if (table["rows"] > table["sample_rows"]).any():
        problems.append("a band has more rows than the sample")
    if table.duplicated(subset=["family", "feature", "band"]).any():
        problems.append("the same band appears twice for a feature")
    if table.duplicated(subset=["family", "feature", "band_order"]).any():
        problems.append("the same band position appears twice for a feature")
    if table["feature"].isin(SKIP_FEATURES).any():
        problems.append("latitude or longitude is in the table")
    if (table["mean_push_percent"] <= -100).any():
        problems.append("a mean push is -100 percent or lower")
    shown = table["feature_rows_shown_percent"]
    if ((shown <= 0) | (shown > 100 + 1e-9)).any():
        problems.append("rows shown percent is outside 0 to 100")
    return problems
