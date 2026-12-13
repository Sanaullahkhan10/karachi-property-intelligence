"""Find areas that look like a chosen area (same purpose and same type group).

It works on the area profile table (aggregates only): no listing rows, no listing text.
Areas are compared on three numbers that every profile row has: price per sq yd (log),
typical size (log) and distance to the city centre. Each number is turned into a z score
over the whole group, so no single unit dominates, and all three count the same.
"""
import numpy as np
import pandas as pd

from format_utils import round_half_up

FEATURES = ["log_price_per_sq_yd", "log_size_sq_yd", "dist_centre_km"]
SOURCE_COLUMNS = ["median_price_per_sq_yd", "median_area_sq_yd", "dist_centre_km"]

RESULT_COLUMNS = [
    "rank",
    "area",
    "similarity",
    "median_price_per_sq_yd",
    "price_vs_target_pct",
    "median_area_sq_yd",
    "dist_centre_km",
    "listings",
]


def feature_table(group):
    """Return the three comparison numbers for each row of a group."""
    table = pd.DataFrame(index=group.index)
    table["log_price_per_sq_yd"] = np.log(group["median_price_per_sq_yd"])
    table["log_size_sq_yd"] = np.log(group["median_area_sq_yd"])
    table["dist_centre_km"] = group["dist_centre_km"]
    return table


def standardise(table):
    """Turn each column into z scores (mean 0, spread 1). A constant column becomes 0."""
    result = table.copy()
    for name in table.columns:
        spread = table[name].std(ddof=0)
        if pd.isna(spread) or spread == 0:
            result[name] = 0.0
        else:
            result[name] = (table[name] - table[name].mean()) / spread
    return result


def find_similar_areas(profiles, purpose, type_group, area, top_n=5, exclude_same_root=True):
    """Return the areas most like the chosen area, closest first.

    similarity is 100 / (1 + distance), where distance is the root mean square gap of the
    three z scores (100 means identical on all three). price_vs_target_pct says how much
    more (plus) or less (minus) per sq yd the area costs than the chosen one.
    By default areas with the same area_root are left out (a block of the same society).
    """
    if purpose not in ("sale", "rent"):
        raise ValueError("purpose must be sale or rent")
    if top_n < 1:
        raise ValueError("top_n must be at least 1")

    # 1. The group: same purpose and type group, with all three numbers present
    group = profiles[(profiles["purpose"] == purpose) & (profiles["type_group"] == type_group)]
    group = group.dropna(subset=SOURCE_COLUMNS).reset_index(drop=True)
    matches = group.index[group["area"].str.lower() == area.lower()]
    if len(matches) == 0:
        raise ValueError("area not found for this purpose and type group: " + area)
    target_position = matches[0]

    # 2. Distance of every area to the chosen area in z score space
    scores = standardise(feature_table(group))
    gaps = scores - scores.loc[target_position]
    distance = np.sqrt((gaps**2).mean(axis=1))
    group["distance"] = distance
    group["similarity"] = 100 / (1 + distance)

    # 3. Leave out the chosen area (and its own society blocks by default)
    target = group.loc[target_position]
    keep = group.index != target_position
    if exclude_same_root and not pd.isna(target["area_root"]):
        same_root = group["area_root"].str.lower() == str(target["area_root"]).lower()
        keep = keep & ~same_root
    others = group[keep]
    if others.empty:
        return pd.DataFrame(columns=RESULT_COLUMNS)

    # 4. Closest first (then more listings, then area name) and tidy the columns
    others = others.sort_values(
        ["distance", "listings", "area"], ascending=[True, False, True]
    ).head(top_n)
    others = others.reset_index(drop=True)
    others["rank"] = range(1, len(others) + 1)
    others["similarity"] = [round_half_up(value, 1) for value in others["similarity"]]
    ratios = others["median_price_per_sq_yd"] / target["median_price_per_sq_yd"]
    others["price_vs_target_pct"] = [round_half_up((value - 1) * 100, 1) for value in ratios]
    return others[RESULT_COLUMNS]
