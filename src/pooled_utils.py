"""Helpers to compare one pooled home model with one model per property type."""

import numpy as np
import pandas as pd

# A per type model is adopted only if it clears both bars. They were set before the first run.
MIN_GAIN_POINTS = 0.5
MIN_FOLD_WINS = 4


def median_ape(actual, predicted):
    """Median absolute percentage error, in percent."""
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return float(np.median(np.abs(predicted - actual) / actual) * 100)


def fold_wins(actual, pooled, per_type, folds):
    """Count the folds won by each model (lower median APE wins, a tie counts for nobody).

    Returns (per_type_wins, pooled_wins, number_of_folds).
    """
    frame = pd.DataFrame({
        "actual": np.asarray(actual, dtype=float),
        "pooled": np.asarray(pooled, dtype=float),
        "per_type": np.asarray(per_type, dtype=float),
        "fold": np.asarray(folds),
    })
    per_type_wins = 0
    pooled_wins = 0
    total = 0
    for _, group in frame.groupby("fold"):
        total += 1
        pooled_error = median_ape(group["actual"], group["pooled"])
        per_type_error = median_ape(group["actual"], group["per_type"])
        if per_type_error < pooled_error:
            per_type_wins += 1
        elif pooled_error < per_type_error:
            pooled_wins += 1
    return per_type_wins, pooled_wins, total


def verdict(pooled_error, per_type_error, per_type_wins, pooled_wins):
    """Name the winner, or say there is no clear difference.

    A model must be better by MIN_GAIN_POINTS or more and win at least MIN_FOLD_WINS folds.
    """
    gain = pooled_error - per_type_error
    if gain >= MIN_GAIN_POINTS and per_type_wins >= MIN_FOLD_WINS:
        return "per_type_better"
    if -gain >= MIN_GAIN_POINTS and pooled_wins >= MIN_FOLD_WINS:
        return "pooled_better"
    return "no_clear_difference"