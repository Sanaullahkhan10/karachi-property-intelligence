"""Helpers to explain the random forests with SHAP (step 5.6c).

SHAP splits one prediction into a push from each feature. The pushes plus a base value add up
to the prediction. All numbers are in log price units, the same units the model is trained in.
These helpers work on arrays and tables only. They never touch listing text.
"""

import numpy as np
import pandas as pd


def pick_row_order(row_count, seed):
    """Return all row positions in a fixed random order (the same seed gives the same order)."""
    rng = np.random.default_rng(seed)
    return rng.permutation(row_count)


def feature_name_of(column, category_columns):
    """Return the feature a matrix column belongs to (type_group_flat belongs to type_group)."""
    for name in category_columns:
        if column.startswith(name + "_"):
            return name
    return column


def merge_shap_columns(values, columns, category_columns):
    """Return a table with one column per feature.

    The 0/1 columns of one category feature are added row by row. This is allowed because SHAP
    pushes are additive: the push of the feature is the sum of the pushes of its columns.
    """
    frame = pd.DataFrame(values, columns=list(columns))
    merged = {}
    for column in frame.columns:
        name = feature_name_of(column, category_columns)
        if name in merged:
            merged[name] = merged[name] + frame[column]
        else:
            merged[name] = frame[column]
    return pd.DataFrame(merged)


def importance_table(merged, family):
    """Return one row per feature: mean absolute push, share of the total and typical effect.

    typical_effect_percent turns the mean absolute push (log units) into a percent change of the
    price: exp(push) - 1. It is a size of effect, not a direction.
    """
    mean_abs = merged.abs().mean()
    total = mean_abs.sum()
    share = mean_abs.values / total * 100 if total > 0 else np.zeros(len(mean_abs))
    table = pd.DataFrame({
        "family": family,
        "feature": list(mean_abs.index),
        "mean_abs_shap": mean_abs.values,
        "share_percent": share,
        "typical_effect_percent": (np.exp(mean_abs.values) - 1) * 100,
        "rows_explained": len(merged),
    })
    table = table.sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
    table.insert(2, "rank", table.index + 1)
    return table


def additivity_gaps(values, expected_value, predictions):
    """Return, for each row, the gap between (sum of pushes + base value) and the prediction."""
    return np.abs(values.sum(axis=1) + expected_value - predictions)


def split_half_agreement(merged_a, merged_b):
    """Spearman rank correlation of the mean absolute push per feature between two row groups."""
    first = merged_a.abs().mean()
    second = merged_b.abs().mean()[first.index]
    return float(first.corr(second, method="spearman"))


def explain_rows(model, rows):
    """Return (SHAP values as an array, base value) for a fitted tree model and a table of rows.

    The shap import sits here so the other helpers work without shap installed.
    """
    import shap

    explainer = shap.TreeExplainer(model)
    values = np.asarray(explainer.shap_values(rows, check_additivity=False))
    expected = float(np.ravel(explainer.expected_value)[0])
    if values.shape != rows.shape:
        raise ValueError(
            "unexpected shap shape " + str(values.shape) + " for rows " + str(rows.shape)
        )
    return values, expected
