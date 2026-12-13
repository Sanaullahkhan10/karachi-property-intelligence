"""Helpers that build the area profile table for the recommender.

One row per purpose, type group and area (the rows of the area price stats table).
The table holds aggregates only: no listing rows and no listing text.
"""
import pandas as pd

from feature_utils import distance_km
from format_utils import round_half_up

KEY_COLUMNS = ["purpose", "type_group", "area"]

PROFILE_COLUMNS = [
    "purpose",
    "type_group",
    "area",
    "area_root",
    "listings",
    "median_price_per_sq_yd",
    "p25_price_per_sq_yd",
    "p75_price_per_sq_yd",
    "median_price_pkr",
    "median_area_sq_yd",
    "dist_centre_km",
    "gross_yield_percent",
    "yield_sale_listings",
    "yield_rent_listings",
    "yield_quality",
    "growth_place",
    "growth_scope",
    "growth_ratio",
    "growth_ci_low",
    "growth_ci_high",
    "growth_confidence",
]

# Digits kept per column (rounded half up, the same rule as the rest of the project).
ROUND_DIGITS = {
    "dist_centre_km": 2,
    "gross_yield_percent": 2,
    "growth_ratio": 2,
    "growth_ci_low": 2,
    "growth_ci_high": 2,
}

# Same rule as notebook 04: a yield is solid with 20+ sale and 20+ rent listings.
YIELD_SOLID_MIN = 20
# The area price stats table keeps only groups with 30+ listings.
MIN_LISTINGS = 30
# Sanity limit only: no Karachi area pin should be this far from the model centre.
MAX_DIST_KM = 150


def round_value(value, digits):
    """Round one number half up. A missing value stays missing."""
    if pd.isna(value):
        return value
    return round_half_up(value, digits)


def yield_quality(sale_listings, rent_listings):
    """Return ok (20+ on both sides), noisy (fewer on one side) or None (no yield)."""
    if pd.isna(sale_listings) or pd.isna(rent_listings):
        return None
    if min(sale_listings, rent_listings) >= YIELD_SOLID_MIN:
        return "ok"
    return "noisy"


def build_area_profiles(price, yield_table, growth, pins, centre_lat, centre_lon):
    """Join price stats, yield, growth and centre distance (one row per price group)."""
    # 1. Area root name and pin position
    pin_part = pins[["area", "area_root", "centre_lat", "centre_lon"]]
    table = price.merge(pin_part, on="area", how="left", validate="many_to_one")
    table["dist_centre_km"] = distance_km(
        table["centre_lat"], table["centre_lon"], centre_lat, centre_lon
    )

    # 2. Yield by area and type group (it has no purpose, so sale and rent rows both get it)
    yield_part = yield_table[
        ["area", "type_group", "sale_listings", "rent_listings", "gross_yield_percent"]
    ].rename(
        columns={"sale_listings": "yield_sale_listings", "rent_listings": "yield_rent_listings"}
    )
    table = table.merge(yield_part, on=["area", "type_group"], how="left", validate="many_to_one")
    qualities = []
    for sale, rent in zip(table["yield_sale_listings"], table["yield_rent_listings"]):
        qualities.append(yield_quality(sale, rent))
    table["yield_quality"] = qualities
    table["yield_sale_listings"] = table["yield_sale_listings"].astype("Int64")
    table["yield_rent_listings"] = table["yield_rent_listings"].astype("Int64")

    # 3. Growth is measured per area root, so a sub-area gets the growth of its parent area
    keys = []
    for root in table["area_root"]:
        keys.append(None if pd.isna(root) else root.lower())
    table["growth_key"] = keys
    growth_part = growth[
        ["purpose", "type_group", "place_key", "ratio", "ci_low", "ci_high", "confidence"]
    ].rename(
        columns={
            "place_key": "growth_key",
            "ratio": "growth_ratio",
            "ci_low": "growth_ci_low",
            "ci_high": "growth_ci_high",
            "confidence": "growth_confidence",
        }
    )
    table = table.merge(
        growth_part, on=["purpose", "type_group", "growth_key"], how="left", validate="many_to_one"
    )
    places = []
    scopes = []
    for _, row in table.iterrows():
        if pd.isna(row["growth_ratio"]):
            places.append(None)
            scopes.append(None)
        elif row["area"].lower() == row["growth_key"]:
            places.append(row["area_root"])
            scopes.append("area")
        else:
            places.append(row["area_root"])
            scopes.append("parent area")
    table["growth_place"] = places
    table["growth_scope"] = scopes

    # 4. Round half up, keep the final columns and sort
    for name, digits in ROUND_DIGITS.items():
        table[name] = [round_value(value, digits) for value in table[name]]
    table = table[PROFILE_COLUMNS].sort_values(KEY_COLUMNS).reset_index(drop=True)
    return table


def profile_problems(table):
    """Return a list of problems found in the profile table (empty list = all good)."""
    problems = []
    if list(table.columns) != PROFILE_COLUMNS:
        return ["columns differ from PROFILE_COLUMNS"]
    if table.duplicated(KEY_COLUMNS).any():
        problems.append("duplicate rows for the same purpose, type group and area")
    if not table["purpose"].isin(["sale", "rent"]).all():
        problems.append("purpose is not sale or rent")
    if (table["listings"] < MIN_LISTINGS).any():
        problems.append("a group has fewer than " + str(MIN_LISTINGS) + " listings")

    distance = table["dist_centre_km"]
    if ((distance < 0) | (distance > MAX_DIST_KM)).any():
        problems.append("dist_centre_km is outside 0 to " + str(MAX_DIST_KM))

    has_yield = table["gross_yield_percent"].notna()
    if (table.loc[has_yield, "gross_yield_percent"] <= 0).any():
        problems.append("gross_yield_percent is zero or negative")
    if table.loc[has_yield, "yield_quality"].isna().any():
        problems.append("a yield has no yield_quality")
    if table.loc[~has_yield, "yield_quality"].notna().any():
        problems.append("yield_quality is set without a yield")

    has_growth = table["growth_ratio"].notna()
    if (table.loc[has_growth, "growth_ratio"] <= 0).any():
        problems.append("growth_ratio is zero or negative")
    if (table.loc[has_growth, "growth_ci_low"] > table.loc[has_growth, "growth_ci_high"]).any():
        problems.append("growth_ci_low is above growth_ci_high")
    if not table.loc[has_growth, "growth_scope"].isin(["area", "parent area"]).all():
        problems.append("growth_scope is not area or parent area")
    if not table.loc[has_growth, "growth_confidence"].isin(["high", "medium", "low"]).all():
        problems.append("growth_confidence is not high, medium or low")

    # Plots have no growth and no yield by design
    plots = table[table["type_group"] == "plot"]
    if plots["growth_ratio"].notna().any() or plots["gross_yield_percent"].notna().any():
        problems.append("a plot row has growth or yield")
    return problems
