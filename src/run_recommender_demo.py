"""Print the top areas for three example users, to check the recommender by eye.

Reads only data/processed/area_profiles_2026.csv (aggregates, no listing rows).
Each budget is 1.2 times the median of the area median prices in its group, so no
number is guessed. Nothing is saved.
"""
import pandas as pd

from recommender import recommend_areas

PROFILE_FILE = "data/processed/area_profiles_2026.csv"
SHOW_TOP = 5
BUDGET_FACTOR = 1.2
SCENARIOS = [("sale", "flat"), ("rent", "house"), ("sale", "plot")]
SHOW_COLUMNS = [
    "rank",
    "area",
    "score",
    "near_budget_estimate",
    "budget_fit",
    "price_mid_pkr",
    "dist_centre_km",
    "gross_yield_percent",
    "growth_ratio",
    "growth_scope",
    "missing_signals",
]

profiles = pd.read_csv(PROFILE_FILE)

for purpose, type_group in SCENARIOS:
    group = profiles[(profiles["purpose"] == purpose) & (profiles["type_group"] == type_group)]
    budget = round(group["median_price_pkr"].median() * BUDGET_FACTOR)
    result = recommend_areas(profiles, purpose, type_group, budget, top_n=1000)
    print("==", purpose, type_group, "| budget PKR", budget)
    print("areas in group:", len(group), "| areas inside the budget:", len(result))
    if result.empty:
        continue
    print(result[SHOW_COLUMNS].head(SHOW_TOP).to_string(index=False))
    print("rank 1:", result.iloc[0]["reason"])
