"""Pure helper functions for the place hierarchy (area) of the 2026 Karachi file.

They read no files and print nothing, so they are easy to test.
They are used by src/cleaning_stage3.py and tested in tests/test_area_utils.py.
"""

import numpy as np
import pandas as pd

MAX_DEPTH = 10  # safety limit when walking up the tree


def clean_name(value):
    """Return a stripped text, or None when the value is empty."""
    if pd.isna(value):
        return None
    text = str(value).strip()
    if text == "":
        return None
    return text


def km_between(lat1, lon1, lat2, lon2):
    """Distance in km between points (haversine formula)."""
    earth_radius = 6371.0
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = np.radians(lon2) - np.radians(lon1)
    a = np.sin(d_phi / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(d_lambda / 2) ** 2
    return 2 * earth_radius * np.arcsin(np.sqrt(a))


def chain_of(name, parent_of, max_depth=MAX_DEPTH):
    """List of names from the place itself up to its root (parent_of maps child to parent)."""
    chain = [name]
    while chain[-1] in parent_of and len(chain) < max_depth:
        next_name = parent_of[chain[-1]]
        if next_name in chain:  # loop guard (the audit found no loops)
            break
        chain.append(next_name)
    return chain


def final_area(name, moves_to, max_depth=MAX_DEPTH):
    """Follow the moves until we reach a place that keeps its own name."""
    steps = 0
    while name in moves_to and steps < max_depth:
        name = moves_to[name]
        steps += 1
    return name