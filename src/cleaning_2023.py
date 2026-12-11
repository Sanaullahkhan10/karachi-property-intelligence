"""Stage 1 cleaning for the 2023 Karachi file (one of the three snapshots).

Writes one row per listing with flags. No row is deleted and no value is guessed.
Not saved: title, description, url and keywords (listing text). The title is read only
to build the repeat flag and to test for a rent word.
"""
import sys

import pandas as pd

from cleaning_2019_utils import TYPE_GROUP, count_status
from cleaning_2023_utils import (
    parse_area_sq_yd,
    parse_listing_age,
    parse_price_text,
    split_place,
    title_has_rent_word,
)

RAW_FILE = "data/raw/karachi_2023.csv"
REF_2026_FILE = "data/interim/karachi_2026_stage4.csv"
OUTPUT_FILE = "data/interim/karachi_2023_stage1.csv"
REPORT_FILE = ".notes/cleaning_2023_stage1_report.txt"

AREA_MIN_SQ_YD = 30    # same limits as the 2026 and 2018-19 area flags
AREA_MAX_SQ_YD = 5000
KEY_COLUMNS = ["title", "price", "area"]   # key of the repeat count in audit 3.1
PRIVATE_COLUMNS = {"title", "description", "url", "keywords"}

report_lines = []
check_results = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def check(name, passed):
    """Store the result of one self check."""
    check_results.append((name, bool(passed)))


# ---------- 1. Load ----------
try:
    raw = pd.read_csv(RAW_FILE, low_memory=False)
except UnicodeDecodeError:
    raw = pd.read_csv(RAW_FILE, low_memory=False, encoding="latin-1")
raw["row_id"] = raw.index  # raw row number, as in the other files

# ---------- 2. Build the clean table ----------
out = pd.DataFrame({"row_id": raw["row_id"]})
out["snapshot"] = "2023"
out["purpose"] = "sale"  # assumption: audit 3.1 found a rent word in only 5 titles
out["purpose_doubt"] = title_has_rent_word(raw["title"]).astype(int)
out["property_type"] = raw["type"]
out["type_group"] = raw["type"].map(TYPE_GROUP).fillna("unmapped")

# Place: complete location is the place source, location is the scrape target
place = split_place(raw["complete location"])
for column in ["place_leaf", "place_parent", "place_top", "place_depth"]:
    out[column] = place[column]
target = raw["location"].str.replace(", Karachi, Sindh", "", regex=False)
out["scrape_target"] = target.fillna("unknown")

# Bedrooms and bathrooms: 0 or above 10 becomes missing, the status keeps the reason
out["bedrooms_raw"] = raw["bedrooms"]
out["bedrooms_status"] = count_status(raw["bedrooms"])
out["bedrooms"] = raw["bedrooms"].where(out["bedrooms_status"] == "ok")
out["bathrooms_raw"] = raw["bathrooms"]
out["bathrooms_status"] = count_status(raw["bathrooms"])
out["bathrooms"] = raw["bathrooms"].where(out["bathrooms_status"] == "ok")

# Price and area (area text is always Sq. Yd. in this file)
prices, price_units = parse_price_text(raw["price"])
out["price_pkr"] = prices
out["price_unit"] = price_units
out["price_bad"] = prices.isna().astype(int)
sizes = parse_area_sq_yd(raw["area"])
out["area_sq_yd"] = sizes
out["area_sq_ft"] = sizes * 9
out["area_missing"] = sizes.isna().astype(int)
out["area_under_30"] = (sizes < AREA_MIN_SQ_YD).astype(int)
out["area_over_5000"] = (sizes > AREA_MAX_SQ_YD).astype(int)
out["price_per_sq_yd"] = prices / sizes

# Listing age (relative text, scrape date unknown, so no calendar date)
age_value, age_unit, age_days = parse_listing_age(raw["date added"])
out["listing_age_value"] = age_value
out["listing_age_unit"] = age_unit
out["listing_age_days"] = age_days

# Repeat flag (flag only, the title is not saved)
out["dup_key_repeat"] = raw.duplicated(subset=KEY_COLUMNS, keep="first").astype(int)

# ---------- 3. Short report ----------
ref = pd.read_csv(REF_2026_FILE, usecols=["area_leaf"])
names_2026 = set(ref["area_leaf"].dropna().str.lower().str.strip())
leaf_found = out["place_leaf"].dropna().str.lower().str.strip().isin(names_2026)

say("2023 KARACHI STAGE 1 REPORT")
say(f"rows {len(out)} | sale assumed for all | purpose_doubt (rent word in title) "
    f"{int(out['purpose_doubt'].sum())}")
say(f"type_group: {out['type_group'].value_counts().to_dict()}")
say("scrape target and top place (rows):")
say(out.groupby(["scrape_target", "place_top"]).size().sort_values(ascending=False)
    .head(10).to_string())
say(f"place_leaf found in the 2026 area_leaf names: {leaf_found.mean():.1%} of rows with a place")
say("")
say("flags (rows)")
for column in ["price_bad", "area_missing", "area_under_30", "area_over_5000",
               "purpose_doubt", "dup_key_repeat"]:
    say(f"  {column}: {int(out[column].sum())}")
for column in ["bedrooms_status", "bathrooms_status"]:
    say(f"  {column}: {out[column].value_counts().to_dict()}")
say("")
say("listing age by unit (rows, min, max of the number)")
say(out.groupby("listing_age_unit")["listing_age_value"].agg(["size", "min", "max"]).to_string())
say("")
say("median area (sq yd) and price per sq yd by scrape target and type group")
table = out.groupby(["scrape_target", "type_group"]).agg(
    rows=("row_id", "size"),
    area_p50=("area_sq_yd", "median"),
    price_per_sq_yd_p50=("price_per_sq_yd", "median"),
).round(0)
say(table.to_string())

# ---------- 4. Self checks (numbers come from the audits 3.1 and 3.3) ----------
lakh_numbers = out.loc[price_units == "lakh", "price_pkr"] / 100_000
unit_counts = age_unit.value_counts().to_dict()
check("rows 8414 and row_id unique", len(out) == 8414 and out["row_id"].is_unique)
check("price read in 8413 rows: crore 7079, lakh 1334",
      prices.notna().sum() == 8413 and (price_units == "crore").sum() == 7079
      and (price_units == "lakh").sum() == 1334)
check("lakh prices are between 25 and 100 lakh", lakh_numbers.between(25, 100).all())
check("area read in 7322 rows and every given area text was read",
      sizes.notna().sum() == 7322 and raw["area"].notna().sum() == 7322)
check("listing age read in 8047 rows: hour 1008, day 2315, week 3718, month 1005, year 1",
      unit_counts == {"hour": 1008, "day": 2315, "week": 3718, "month": 1005, "year": 1})
check("bedrooms 0 in 984 rows and above 10 in 2; bathrooms 0 in 1058 and above 10 in 0",
      (raw["bedrooms"] == 0).sum() == 984 and (raw["bedrooms"] > 10).sum() == 2
      and (raw["bathrooms"] == 0).sum() == 1058 and (raw["bathrooms"] > 10).sum() == 0)
check("134 distinct complete locations and 1 row without a place",
      raw["complete location"].nunique() == 134 and out["place_leaf"].isna().sum() == 1)
check("type groups: flat 3768, house 4587, portion 6, unmapped 53",
      out["type_group"].value_counts().to_dict()
      == {"flat": 3768, "house": 4587, "portion": 6, "unmapped": 53})
check("repeat flag within 20 of the 573 rows of audit 3.1",
      abs(int(out["dup_key_repeat"].sum()) - 573) <= 20)
check("no private column is saved", PRIVATE_COLUMNS.isdisjoint(out.columns))

say("")
say("SELF CHECKS")
for check_name, check_passed in check_results:
    say(f"  {'PASS' if check_passed else 'FAIL'} | {check_name}")
all_passed = all(passed for _name, passed in check_results)

# ---------- 5. Save ----------
if all_passed:
    out.to_csv(OUTPUT_FILE, index=False)
    say(f"saved: {OUTPUT_FILE}")
else:
    say("a self check failed: the stage 1 file was NOT saved")
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines))
say(f"saved: {REPORT_FILE}")
sys.exit(0 if all_passed else 1)
