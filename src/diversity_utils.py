"""Measure how varied the area recommendations are.

Two numbers, both on aggregate area rows only:
- coverage: share of the areas of a group that appear in at least one top k list
- parent mix: share of different parent areas inside one top k list (100 means no two
  results are blocks of the same society)
"""
import pandas as pd

from recommender import recommend_areas
from recommender_eval_utils import sort_areas

# Budgets are taken from the typical area prices of a group, so no number is guessed
BUDGET_LEVELS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
# The same head room as the headline setting of the offline evaluation
BUDGET_FACTOR = 1.2
# List lengths that are measured
TOP_SIZES = [3, 10]


def budget_grid(group):
    """One budget per level of the typical price (median price per sq yd x typical size)."""
    typical = group["median_price_per_sq_yd"] * group["median_area_sq_yd"]
    return [float(typical.quantile(level)) * BUDGET_FACTOR for level in BUDGET_LEVELS]


def ranked_lists(profiles, purpose, type_group):
    """Full ordered area lists per budget, for the default order and for popularity."""
    group = profiles[(profiles["purpose"] == purpose) & (profiles["type_group"] == type_group)]
    listings = dict(zip(group["area"], group["listings"]))
    lists = {"default": [], "popularity": []}
    for budget in budget_grid(group):
        ranked = recommend_areas(group, purpose, type_group, budget, top_n=len(group))
        areas = list(ranked["area"])
        lists["default"].append(areas)
        # Same areas inside the budget, ordered by number of listings only
        lists["popularity"].append(sort_areas(areas, listings, True))
    return lists


def coverage_pct(lists, total_areas, k):
    """Share of all areas that appear in at least one top k list."""
    shown = set()
    for areas in lists:
        shown.update(areas[:k])
    return 100.0 * len(shown) / total_areas


def parent_mix_pct(lists, roots, k):
    """Average share of different parent areas per list. Lists with one area are skipped."""
    shares = []
    for areas in lists:
        top = areas[:k]
        if len(top) < 2:
            continue
        parents = {roots[area] for area in top}
        shares.append(100.0 * len(parents) / len(top))
    if not shares:
        return float("nan")
    return sum(shares) / len(shares)


def measure(profiles):
    """One row per group, order and list length.

    A group with no more areas than the list length is skipped: its list always shows
    every area, so both numbers would say nothing about the order.
    """
    rows = []
    for (purpose, type_group), group in profiles.groupby(["purpose", "type_group"]):
        sizes = [k for k in TOP_SIZES if len(group) > k]
        if not sizes:
            continue
        roots = dict(zip(group["area"], group["area_root"].fillna(group["area"])))
        lists = ranked_lists(profiles, purpose, type_group)
        for ranker, ordered in lists.items():
            for k in sizes:
                rows.append(
                    {
                        "purpose": purpose,
                        "type_group": type_group,
                        "ranker": ranker,
                        "k": k,
                        "areas": len(group),
                        "budgets": len(BUDGET_LEVELS),
                        "coverage_pct": coverage_pct(ordered, len(group), k),
                        "parent_mix_pct": parent_mix_pct(ordered, roots, k),
                    }
                )
    return pd.DataFrame(rows)
