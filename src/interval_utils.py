"""Prediction interval helpers (step 5.5).

Pure functions: they read no files and print nothing, so they are easy to test.

Idea: the model error on unseen areas is measured out of fold as a log error
(log actual minus log predicted). Quantiles of these errors give an interval
around a prediction: prediction * exp(low) to prediction * exp(high).
To measure coverage honestly, the factors for a row are taken only from the
errors of the OTHER folds, so the test areas are never part of the calibration.
"""

import numpy as np

ALL_GROUPS = "_all"  # key for the factors of all rows together
GROUPINGS = ["family", "segment", "segment_status", "tercile_status", "segment_status_tercile"]
PICK_FROM = ["segment", "segment_status", "tercile_status", "segment_status_tercile"]  # simplest first; family is a reference only


def log_errors(actual, predicted):
    """Log error = log(actual) - log(predicted). A positive value means the price was underestimated."""
    return np.log(np.asarray(actual, dtype=float)) - np.log(np.asarray(predicted, dtype=float))


def error_quantiles(errors, level):
    """Low and high quantile of the errors for a central interval (level 0.8 = 80 percent inside)."""
    tail = (1 - level) / 2
    low, high = np.quantile(np.asarray(errors, dtype=float), [tail, 1 - tail])
    return float(low), float(high)


def group_factors(errors, groups, level, min_rows=100):
    """Low and high log factors and the row count for every group with at least min_rows rows.

    The key ALL_GROUPS holds the factors of all rows. It is used for groups that are too small.
    """
    errors = np.asarray(errors, dtype=float)
    groups = np.asarray(groups, dtype=object)
    low, high = error_quantiles(errors, level)
    result = {ALL_GROUPS: (low, high, len(errors))}
    for name in np.unique(groups):
        rows = groups == name
        count = int(rows.sum())
        if count >= min_rows:
            low, high = error_quantiles(errors[rows], level)
            result[str(name)] = (low, high, count)
    return result


def cross_fold_factors(errors, groups, folds, level, min_rows=100):
    """Low and high log factor for every row, built only from the errors of the other folds.

    A row uses the factors of its own group. A group with fewer than min_rows rows
    in the other folds uses the factors of all rows in the other folds.
    """
    errors = np.asarray(errors, dtype=float)
    groups = np.asarray(groups, dtype=object)
    folds = np.asarray(folds)
    low = np.full(len(errors), np.nan)
    high = np.full(len(errors), np.nan)
    for fold in np.unique(folds):
        test = folds == fold
        train = ~test
        factors = group_factors(errors[train], groups[train], level, min_rows)
        for name in np.unique(groups[test]):
            rows = test & (groups == name)
            low_value, high_value, _ = factors.get(str(name), factors[ALL_GROUPS])
            low[rows] = low_value
            high[rows] = high_value
    return low, high


def apply_factors(predicted, low, high):
    """Interval bounds in PKR: prediction times exp(low) and prediction times exp(high)."""
    predicted = np.asarray(predicted, dtype=float)
    return predicted * np.exp(low), predicted * np.exp(high)


def coverage_percent(actual, lower, upper):
    """Percent of actual values inside the interval (bounds included). NaN for no rows."""
    actual = np.asarray(actual, dtype=float)
    if actual.size == 0:
        return float("nan")
    inside = (actual >= lower) & (actual <= upper)
    return 100 * float(inside.mean())


def median_width_percent(predicted, lower, upper):
    """Median interval width as a percent of the prediction. NaN for no rows."""
    predicted = np.asarray(predicted, dtype=float)
    if predicted.size == 0:
        return float("nan")
    return 100 * float(np.median((upper - lower) / predicted))


def price_levels(predicted, cutoffs):
    """Price level of each prediction (low, mid or high) from two cut points in PKR."""
    predicted = np.asarray(predicted, dtype=float)
    levels = np.where(predicted <= cutoffs[0], "low", np.where(predicted <= cutoffs[1], "mid", "high"))
    return levels.astype(object)


def group_keys(grouping, segments, statuses, levels):
    """Group key of every row for one grouping. The app uses the same rule to pick the factors.

    family          one group for all rows
    segment         the segment (type group; plots also by commercial wording)
    segment_status  the segment for checked rows, one shared group for not_checked rows
    tercile_status  price level plus status, like low_checked
    segment_status_tercile  the segment_status key plus the price level, like flat_low or not_checked_mid
    """
    segments = np.asarray(segments, dtype=object)
    statuses = np.asarray(statuses, dtype=object)
    levels = np.asarray(levels, dtype=object)
    if grouping == "family":
        return np.full(len(segments), "all", dtype=object)
    if grouping == "segment":
        return segments
    if grouping == "segment_status":
        return np.where(statuses == "checked", segments, "not_checked").astype(object)
    if grouping == "tercile_status":
        keys = [level + "_" + status for level, status in zip(levels, statuses, strict=True)]
        return np.array(keys, dtype=object)
    if grouping == "segment_status_tercile":
        base = np.where(statuses == "checked", segments, "not_checked")
        keys = [str(name) + "_" + level for name, level in zip(base, levels, strict=True)]
        return np.array(keys, dtype=object)
    raise ValueError("unknown grouping: " + str(grouping))
