"""Print similar areas for the most listed area of two groups, to check the result by eye.

Reads only data/processed/area_profiles_2026.csv (aggregates, no listing rows).
The chosen area is the one with the most listings in its group, so no name is guessed.
Nothing is saved.
"""
import pandas as pd

from similar_areas import find_similar_areas

PROFILE_FILE = "data/processed/area_profiles_2026.csv"
SHOW_TOP = 5
SCENARIOS = [("sale", "flat"), ("rent", "house")]

profiles = pd.read_csv(PROFILE_FILE)

for purpose, type_group in SCENARIOS:
    group = profiles[(profiles["purpose"] == purpose) & (profiles["type_group"] == type_group)]
    target = group.sort_values(["listings", "area"], ascending=[False, True]).iloc[0]
    print(
        "==",
        purpose,
        type_group,
        "| chosen:",
        target["area"],
        "| price per sq yd",
        target["median_price_per_sq_yd"],
        "| size",
        target["median_area_sq_yd"],
        "| km",
        target["dist_centre_km"],
    )
    result = find_similar_areas(profiles, purpose, type_group, target["area"], top_n=SHOW_TOP)
    print(result.to_string(index=False))
