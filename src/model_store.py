"""Helpers to save the final forests and to describe how to rebuild their input (step 5.10)."""

import hashlib

import numpy as np


def file_sha256(path):
    """SHA-256 of a file, read in blocks (the forest files are large)."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def category_values(frame, category_columns, feature_names):
    """Sorted values of each category feature that the family uses.

    The model input has one 0/1 column per value. The app needs this list to build the same
    columns, also for values that are absent in a single request.
    """
    result = {}
    for name in category_columns:
        if name in feature_names:
            result[name] = sorted(str(value) for value in frame[name].dropna().unique())
    return result


def max_gap(first, second):
    """Largest absolute difference between two prediction lists (infinity if the sizes differ)."""
    first = np.asarray(first, dtype=float)
    second = np.asarray(second, dtype=float)
    if first.shape != second.shape:
        return float("inf")
    if first.size == 0:
        return 0.0
    return float(np.max(np.abs(first - second)))