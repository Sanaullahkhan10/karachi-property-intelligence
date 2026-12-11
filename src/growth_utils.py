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


# Confidence label of a place ratio (step 3.10)
HIGH_WIDTH = 0.15   # interval width as a share of the ratio: at most this for high
LOW_WIDTH = 0.25    # wider than this is low
HIGH_ROWS = 50      # high also needs this many rows in both snapshots


def confidence_label(rel_width, rows_old, rows_new,
                     high_width=HIGH_WIDTH, low_width=LOW_WIDTH, high_rows=HIGH_ROWS):
    """Return high, medium or low for a place ratio.

    The width of the bootstrap interval is the main signal. Bootstrap intervals
    are optimistic with small samples, so high also needs enough rows.
    """
    if rel_width > low_width:
        return "low"
    if rel_width <= high_width and min(rows_old, rows_new) >= high_rows:
        return "high"
    return "medium"


# Place words shown in capitals on charts (display only, never used to group data)
ACRONYMS = {"dha"}


def display_place(text):
    """Readable place name for charts: DHA Defence, Gulistan-e-Jauhar, Federal B Area."""
    words = []
    for word in str(text).split():
        parts = word.split("-")
        shown = []
        for part in parts:
            if part.lower() in ACRONYMS:
                shown.append(part.upper())
            elif len(parts) > 1 and len(part) == 1:
                shown.append(part.lower())   # the e in Gulshan-e-Iqbal stays small
            else:
                shown.append(part.capitalize())
        words.append("-".join(shown))
    return " ".join(words)


def wide_place_keys(*name_lists):
    """Lower case names of wide areas, the keys used in the growth tables."""
    keys = set()
    for names in name_lists:
        for name in names:
            keys.add(str(name).strip().lower())
    return keys
