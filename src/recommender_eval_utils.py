"""Helpers for the offline evaluation of the area recommender (step 6.5b).

The evaluation rebuilds the area price table from training listings only, turns held-out
listings into searches and checks where the recommender ranks the listing's own area.
"""

import numpy as np
import pandas as pd

KEY_COLUMNS = ["purpose", "type_group", "area"]
PRICE_COLUMNS = [
    "purpose",
    "type_group",
    "area",
    "listings",
    "median_price_per_sq_yd",
    "p25_price_per_sq_yd",
    "p75_price_per_sq_yd",
    "median_price_pkr",
    "median_area_sq_yd",
]
MIN_LISTINGS = 30
# Allowed gap per column when the rebuilt table is compared with the committed table
# (the committed table is rounded to 2, 0 and 1 decimals, so one unit of rounding is fine)
TOLERANCE = {
    "listings": 0.0,
    "median_price_per_sq_yd": 0.011,
    "p25_price_per_sq_yd": 0.011,
    "p75_price_per_sq_yd": 0.011,
    "median_price_pkr": 1.1,
    "median_area_sq_yd": 0.11,
}
HIT_LEVELS = [1, 3, 10]


def usable_listings(stage4):
    """Keep the rows that the SQL view v_price_listings keeps."""
    usable = stage4[(stage4["model_ready"] == 1) & (stage4["area_quality"] != "wide")]
    # A missing is_commercial counts as not commercial (same as the SQL view)
    commercial = usable["is_commercial"].eq(True)
    commercial_plot = (usable["type_group"] == "plot") & commercial
    return usable[~commercial_plot].reset_index(drop=True)


def price_stats(listings, min_listings=MIN_LISTINGS):
    """Area price table (same columns and rules as the SQL view v_area_price_stats)."""
    rows = []
    for (purpose, type_group, area), group in listings.groupby(KEY_COLUMNS):
        if len(group) < min_listings:
            continue
        per_sq_yd = group["price_per_sq_yd"]
        rows.append(
            {
                "purpose": purpose,
                "type_group": type_group,
                "area": area,
                "listings": len(group),
                "median_price_per_sq_yd": round(float(per_sq_yd.median()), 2),
                "p25_price_per_sq_yd": round(float(per_sq_yd.quantile(0.25)), 2),
                "p75_price_per_sq_yd": round(float(per_sq_yd.quantile(0.75)), 2),
                "median_price_pkr": round(float(group["price_pkr"].median()), 0),
                "median_area_sq_yd": round(float(group["area_sq_yd"].median()), 1),
            }
        )
    table = pd.DataFrame(rows, columns=PRICE_COLUMNS)
    return table.sort_values(KEY_COLUMNS).reset_index(drop=True)


def compare_price_stats(mine, saved):
    """List the differences between two price tables (an empty list means they agree)."""
    problems = []
    merged = mine.merge(
        saved, on=KEY_COLUMNS, how="outer", suffixes=("_mine", "_saved"), indicator=True
    )
    not_in_both = int((merged["_merge"] != "both").sum())
    if not_in_both:
        problems.append(str(not_in_both) + " groups are in only one of the two tables")
    both = merged[merged["_merge"] == "both"]
    if both.empty:
        problems.append("no group is in both tables")
        return problems
    for name, tolerance in TOLERANCE.items():
        mine_values = pd.to_numeric(both[name + "_mine"])
        saved_values = pd.to_numeric(both[name + "_saved"])
        gap = float((mine_values - saved_values).abs().max())
        if gap > tolerance + 1e-9:
            problems.append(name + ": largest gap " + str(round(gap, 4)))
    return problems


def split_train_test(listings, test_share=0.2, seed=42):
    """Random split of the rows into train and test (same seed gives the same split)."""
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(listings))
    test_count = round(len(listings) * test_share)
    is_test = np.zeros(len(listings), dtype=bool)
    is_test[order[:test_count]] = True
    train = listings[~is_test].reset_index(drop=True)
    test = listings[is_test].reset_index(drop=True)
    return train, test


def sort_areas(areas, values, high_first):
    """Order area names by a value; ties are broken by the area name."""

    def sort_key(name):
        value = values[name]
        return (-value if high_first else value, name)

    return sorted(areas, key=sort_key)


def rank_of(ordered_areas, true_area):
    """Position (1 is best) of the true area in an ordered list, 0 if it is not there."""
    for position, name in enumerate(ordered_areas, start=1):
        if name == true_area:
            return position
    return 0


def hit_flags(ranks, level):
    """1 where the true area is within the first `level` places, else 0."""
    ranks = np.asarray(ranks)
    return ((ranks > 0) & (ranks <= level)).astype(int)


def rank_metrics(ranks):
    """Hit rates (share of searches) and mean reciprocal rank. A rank of 0 counts as a miss."""
    ranks = np.asarray(ranks)
    found = ranks > 0
    result = {}
    for level in HIT_LEVELS:
        result["hit_at_" + str(level)] = float(hit_flags(ranks, level).mean())
    safe_ranks = np.where(found, ranks, 1)
    result["mrr"] = float(np.where(found, 1.0 / safe_ranks, 0.0).mean())
    return result


def random_metrics(candidate_counts, found_flags):
    """Expected metrics of a random order of the candidate areas.

    With n candidates and the true area among them, the chance of a hit within k places
    is min(k, n) / n and the expected reciprocal rank is (1 + 1/2 + ... + 1/n) / n.
    """
    totals = {"hit_at_1": 0.0, "hit_at_3": 0.0, "hit_at_10": 0.0, "mrr": 0.0}
    for count, found in zip(candidate_counts, found_flags):
        if not found:
            continue
        for level in HIT_LEVELS:
            totals["hit_at_" + str(level)] += min(level, count) / count
        totals["mrr"] += sum(1.0 / place for place in range(1, count + 1)) / count
    searches = len(candidate_counts)
    if searches == 0:
        return totals
    return {name: value / searches for name, value in totals.items()}


def bootstrap_gap(hits_a, hits_b, draws=2000, seed=42):
    """Mean gap (a minus b) per search and its 95 percent percentile bootstrap interval."""
    gaps = np.asarray(hits_a, dtype=float) - np.asarray(hits_b, dtype=float)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(gaps), size=(draws, len(gaps)))
    means = gaps[picks].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(gaps.mean()), float(low), float(high)


def verdict_from_interval(low, high):
    """Say better or worse only when the whole interval is on one side of zero."""
    if low > 0:
        return "better"
    if high < 0:
        return "worse"
    return "no clear gap"
