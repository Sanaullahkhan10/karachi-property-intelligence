"""Build the area profile table for the recommender: data/processed/area_profiles_2026.csv.

Inputs: the committed aggregate tables (price stats, yield, growth), the area pin table
in data/interim (one row per area) and the model centre in models/feature_config.json.
The output holds aggregates only: no listing rows and no listing text.
"""
import json
import sys

import pandas as pd

from area_profile_utils import KEY_COLUMNS, build_area_profiles, profile_problems

PRICE_FILE = "data/processed/area_price_stats_2026.csv"
YIELD_FILE = "data/processed/area_yield_2026.csv"
GROWTH_FILE = "data/processed/growth_by_place.csv"
PINS_FILE = "data/interim/area_centroids_2026.csv"
CONFIG_FILE = "models/feature_config.json"
OUTPUT_FILE = "data/processed/area_profiles_2026.csv"

# 1. Read the inputs and the model centre
price = pd.read_csv(PRICE_FILE)
yield_table = pd.read_csv(YIELD_FILE)
growth = pd.read_csv(GROWTH_FILE)
pins = pd.read_csv(PINS_FILE)
with open(CONFIG_FILE, encoding="utf-8") as handle:
    config = json.load(handle)
centre_lat = config["centre_latitude"]
centre_lon = config["centre_longitude"]

# 2. Build the table and check it before it is saved
table = build_area_profiles(price, yield_table, growth, pins, centre_lat, centre_lon)
problems = profile_problems(table)
if len(table) != len(price):
    problems.append("row count differs from the price stats table")
if problems:
    for problem in problems:
        print("FAIL " + problem)
    sys.exit(1)
print("PASS table checks")

# 3. Save it, read it back and compare
table.to_csv(OUTPUT_FILE, index=False)
saved = pd.read_csv(OUTPUT_FILE)
failed = []
if len(saved) != len(table) or not saved[KEY_COLUMNS].equals(table[KEY_COLUMNS]):
    failed.append("saved keys differ from the table")
for name in table.select_dtypes("number").columns:
    before = table[name].astype("float64")
    after = saved[name].astype("float64")
    if (before.isna() != after.isna()).any():
        failed.append("saved missing values differ in " + name)
    elif ((before - after).abs() >= 0.01).any():
        failed.append("saved numbers differ in " + name)
for problem in failed:
    print("FAIL " + problem)
if failed:
    sys.exit(1)
print("PASS read-back check")

# 4. Short summary
print("rows", len(table), "| areas", table["area"].nunique(), "| centre", centre_lat, centre_lon)
print("purpose type_group: rows, with yield, with growth")
for (purpose, type_group), part in table.groupby(["purpose", "type_group"]):
    print(
        " ",
        purpose,
        type_group + ":",
        len(part),
        int(part["gross_yield_percent"].notna().sum()),
        int(part["growth_ratio"].notna().sum()),
    )
print("yield_quality:", table["yield_quality"].value_counts().to_dict())
print("growth_scope:", table["growth_scope"].value_counts().to_dict())
print("growth_confidence:", table["growth_confidence"].value_counts().to_dict())
distance = table["dist_centre_km"]
print("dist_centre_km missing:", int(distance.isna().sum()))
print(
    "dist_centre_km min / median / max:",
    round(distance.min(), 1),
    round(distance.median(), 1),
    round(distance.max(), 1),
)
