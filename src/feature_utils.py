"""Feature helpers for the KHI Atlas price models.

Pure functions: they read no files and print nothing, so they are easy to test.
Only features that do not use the price are built here. A feature that uses the
price (for example the median price of an area) must be built inside the cross
validation folds in phase 5, otherwise the model sees part of the answer.
"""

import numpy as np

EARTH_RADIUS_KM = 6371.0
MAX_PARKING = 10  # more parking spaces than this is treated as unknown

# Names that carry price information. They are never allowed as features.
FORBIDDEN_FEATURES = [
    "price_pkr",
    "log_price",
    "price_per_sq_yd",
    "price_ratio",
    "price_check",
    "price_check_reason",
    "price_ref_level",
    "ref_median",
]

# Columns kept for splitting, grouping and reporting. They are never features.
ID_COLUMNS = [
    "row_id",
    "model_family",
    "purpose",
    "area",
    "area_quality",
    "price_check",
    "price_pkr",
    "log_price",
]

# Feature lists (allow list). Missing values stay missing in the table.
HOME_FEATURES = [
    "log_area_sq_yd",
    "latitude",
    "longitude",
    "dist_centre_km",
    "type_group",
    "bedrooms",
    "bathrooms",
    "floor_num",
    "age_known",
    "property_age",
    "off_plan",
    "years_to_completion",
    "furnished_tag",
    "parking_mentioned",
    "parking_clean",
    "commercial_title",
]
PLOT_FEATURES = [
    "log_area_sq_yd",
    "latitude",
    "longitude",
    "dist_centre_km",
    "is_commercial",
]
# Rent homes have only 9 future built years (suspicious rows), so they do not use years_to_completion
RENT_HOME_FEATURES = [name for name in HOME_FEATURES if name != "years_to_completion"]
FEATURES_BY_FAMILY = {
    "sale_home": HOME_FEATURES,
    "rent_home": RENT_HOME_FEATURES,
    "sale_plot": PLOT_FEATURES,
}


def model_family(purpose, type_group):
    """Model family name, like sale_home or sale_plot (plots have their own model)."""
    if type_group == "plot":
        return purpose + "_plot"
    return purpose + "_home"


def distance_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km (haversine). Works on numbers or columns."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2
    a = a + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


def find_centre(frame):
    """Centre of the listings: median latitude and longitude (data driven, no hand-set point)."""
    coords = frame[["latitude", "longitude"]].dropna()
    return float(coords["latitude"].median()), float(coords["longitude"].median())


def clean_parking(series):
    """Parking spaces above MAX_PARKING become missing (typing errors or shared lots)."""
    return series.where(series <= MAX_PARKING)


def place_has_commercial(frame):
    """1 if the place text (area, society or block) contains the word commercial, else 0."""
    parts = []
    for name in ["area_leaf", "society_raw", "phase_block_raw"]:
        parts.append(frame[name].astype(str).fillna(""))
    text = parts[0] + " " + parts[1] + " " + parts[2]
    return text.str.lower().str.contains("commercial").astype(int)


def all_feature_names():
    """Every feature name used by any family, each once, in order."""
    names = []
    for features in FEATURES_BY_FAMILY.values():
        for name in features:
            if name not in names:
                names.append(name)
    return names


def check_no_leakage(features_by_family):
    """Return the feature names that carry price information (empty list when safe)."""
    bad = []
    for features in features_by_family.values():
        for name in features:
            if (name in FORBIDDEN_FEATURES or name.startswith("price")) and name not in bad:
                bad.append(name)
    return bad


def build_feature_table(frame, centre_lat, centre_lon):
    """Feature table for model_ready rows of the families that have a model.

    Rows of families without a model (rent plot) are dropped.
    """
    table = frame[frame["model_ready"] == 1].copy()
    table["model_family"] = [
        model_family(purpose, group)
        for purpose, group in zip(table["purpose"], table["type_group"], strict=True)
    ]
    table = table[table["model_family"].isin(list(FEATURES_BY_FAMILY))].copy()

    # Target in log scale (price in PKR)
    table["log_price"] = np.log(table["price_pkr"])

    # Size and location features
    table["log_area_sq_yd"] = np.log(table["area_sq_yd"])
    table["dist_centre_km"] = distance_km(table["latitude"], table["longitude"], centre_lat, centre_lon)

    # Age, parking and commercial wording features
    table["off_plan"] = table["years_to_completion"].notna().astype(int)
    table["parking_clean"] = clean_parking(table["parking_spaces"])
    # Commercial wording that does not come from the place name (the area already covers that)
    from_title = (table["is_commercial"] == 1) & (place_has_commercial(table) == 0)
    table["commercial_title"] = from_title.astype(int)

    columns = list(ID_COLUMNS)
    for name in all_feature_names():
        if name not in columns:
            columns.append(name)
    return table[columns].reset_index(drop=True)
