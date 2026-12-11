"""Helpers for the 2018-19 Karachi file. Pure functions: no file access, easy to test."""
import numpy as np
import pandas as pd

# Step 3.1 data test: 25 sq yd per Marla and 500 per Kanal match the common 2026 sizes best.
# Support: 1 Kanal = 20 Marla and 500 = 20 x 25. This is evidence, not proof.
MARLA_SQ_YD = 25.0
KANAL_SQ_YD = 500.0

# Only types that clearly match a 2026 type group. Penthouse, Room and Farm House are not guessed.
TYPE_GROUP = {
    "Flat": "flat",
    "House": "house",
    "Lower Portion": "portion",
    "Upper Portion": "portion",
}


def area_to_sq_yd(sizes, units):
    """Convert Marla and Kanal sizes to sq yd. Zero, negative or other units give missing."""
    factors = units.map({"Marla": MARLA_SQ_YD, "Kanal": KANAL_SQ_YD})
    return (sizes * factors).where(sizes > 0)


def count_status(counts):
    """Label a bedroom or bathroom count: ok (1 to 10), zero_or_less or above_10."""
    labels = np.select([counts <= 0, counts > 10], ["zero_or_less", "above_10"], default="ok")
    return pd.Series(labels, index=counts.index)


def parse_date_column(texts, formats):
    """Return the dates of the first format that parses every row, and that format."""
    for date_format in formats:
        parsed = pd.to_datetime(texts, format=date_format, errors="coerce")
        if parsed.notna().all():
            return parsed, date_format
    return pd.Series(pd.NaT, index=texts.index, dtype="datetime64[ns]"), None


def outside_box(latitudes, longitudes, box):
    """True where a point is outside the box (lat min, lat max, lon min, lon max) or missing."""
    lat_min, lat_max, lon_min, lon_max = box
    inside = latitudes.between(lat_min, lat_max) & longitudes.between(lon_min, lon_max)
    return ~inside
