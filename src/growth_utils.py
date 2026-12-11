"""Small helpers for growth ratios and bootstrap intervals."""

import numpy as np


def bootstrap_median_ratios(top_values, bottom_values, repeats, rng):
    """Bootstrap draws of median(top) / median(bottom).

    Each group is resampled with replacement on its own, because the two
    snapshots are independent samples.
    """
    top_values = np.asarray(top_values, dtype=float)
    bottom_values = np.asarray(bottom_values, dtype=float)
    top_picks = rng.integers(0, len(top_values), size=(repeats, len(top_values)))
    bottom_picks = rng.integers(0, len(bottom_values), size=(repeats, len(bottom_values)))
    top_medians = np.median(top_values[top_picks], axis=1)
    bottom_medians = np.median(bottom_values[bottom_picks], axis=1)
    return top_medians / bottom_medians


def percentile_interval(draws, level=0.95):
    """Percentile interval of bootstrap draws (95 percent by default)."""
    tail = (1 - level) / 2 * 100
    low, high = np.percentile(draws, [tail, 100 - tail])
    return float(low), float(high)
