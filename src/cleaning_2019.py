"""Stage 1 cleaning for the 2018-19 Karachi file (one of the three snapshots).

Keeps Karachi rows and writes one row per listing with flags. No row is deleted and no
value is guessed. Not saved: page_url, agency, agent (links, contacts) and property_id.
"""
import sys

import pandas as pd

from cleaning_2019_utils import (
    KANAL_SQ_YD,
    MARLA_SQ_YD,
    TYPE_GROUP,
    area_to_sq_yd,
    count_status,
    outside_box,
    parse_date_column,
)

RAW_FILE = "data/raw/zameen_2018_2019.csv"
REF_2026_FILE = "data/interim/karachi_2026_stage4.csv"
OUTPUT_FILE = "data/interim/zameen_2018_2019_karachi_stage1.csv"
REPORT_FILE = ".notes/cleaning_2019_stage1_report.txt"

BOX_MARGIN = 0.1       # degrees added around the 2026 pin range
AREA_MIN_SQ_YD = 30    # same limits as the 2026 area flags
AREA_MAX_SQ_YD = 5000
DATE_FORMATS = ["%Y-%m-%d", "%m-%d-%Y", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"]
# A listing is a repeat if all of these fields match an earlier row (flag only).
KEY_COLUMNS = ["purpose", "property_type", "location", "price", "Area Size", "Area Type",
               "bedrooms", "baths", "latitude", "longitude"]
PRIVATE_COLUMNS = {"page_url", "agency", "agent", "property_id"}

report_lines = []
check_results = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def check(name, passed):
    """Store the result of one self check."""
    check_results.append((name, bool(passed)))


# ---------- 1. Load and keep Karachi ----------
try:
    raw = pd.read_csv(RAW_FILE, low_memory=False)
except UnicodeDecodeError:
    raw = pd.read_csv(RAW_FILE, low_memory=False, encoding="latin-1")
raw["row_id"] = raw.index  # raw row number, as in the 2026 files
rows = raw[raw["city"].str.strip() == "Karachi"].reset_index(drop=True)

# ---------- 2. Build the clean table ----------
out = pd.DataFrame({"row_id": rows["row_id"]})
out["snapshot"] = "2018_19"
out["purpose"] = rows["purpose"].map({"For Sale": "sale", "For Rent": "rent"})
out["property_type"] = rows["property_type"]
out["type_group"] = rows["property_type"].map(TYPE_GROUP).fillna("unmapped")
out["location_raw"] = rows["location"].str.strip()
out["latitude"] = rows["latitude"]
out["longitude"] = rows["longitude"]

# Bedrooms and bathrooms: a value outside 1 to 10 becomes missing, the status keeps the reason.
out["bedrooms_raw"] = rows["bedrooms"]
out["bedrooms_status"] = count_status(rows["bedrooms"])
out["bedrooms"] = rows["bedrooms"].where(out["bedrooms_status"] == "ok")
out["bathrooms_raw"] = rows["baths"]
out["bathrooms_status"] = count_status(rows["baths"])
out["bathrooms"] = rows["baths"].where(out["bathrooms_status"] == "ok")

# Price and area
out["price_pkr"] = rows["price"].where(rows["price"] > 0)
out["price_bad"] = (rows["price"] <= 0).astype(int)
out["area_unit"] = rows["Area Type"]
out["area_size_raw"] = rows["Area Size"]
out["area_sq_yd"] = area_to_sq_yd(rows["Area Size"], rows["Area Type"])
out["area_sq_ft"] = out["area_sq_yd"] * 9
out["area_bad"] = out["area_sq_yd"].isna().astype(int)
out["area_under_30"] = (out["area_sq_yd"] < AREA_MIN_SQ_YD).astype(int)
out["area_over_5000"] = (out["area_sq_yd"] > AREA_MAX_SQ_YD).astype(int)
out["price_per_sq_yd"] = out["price_pkr"] / out["area_sq_yd"]

# Date added
dates, date_format = parse_date_column(rows["date_added"].str.strip(), DATE_FORMATS)
out["date_added"] = dates

# Coordinates: box = 2026 pin range plus a margin
ref = pd.read_csv(REF_2026_FILE, usecols=["latitude", "longitude"])
box = (ref["latitude"].min() - BOX_MARGIN, ref["latitude"].max() + BOX_MARGIN,
       ref["longitude"].min() - BOX_MARGIN, ref["longitude"].max() + BOX_MARGIN)
out["coords_outside_box"] = outside_box(rows["latitude"], rows["longitude"], box).astype(int)

# Repeat flag (listing fields only, no agent)
out["dup_key_repeat"] = rows.duplicated(subset=KEY_COLUMNS, keep="first").astype(int)

# ---------- 3. Short report ----------
say("2018-19 KARACHI STAGE 1 REPORT")
say(f"raw rows {len(raw)} | Karachi rows {len(out)} | "
    f"sale {int((out['purpose'] == 'sale').sum())} | rent {int((out['purpose'] == 'rent').sum())}")
say(f"date format: {date_format} | earliest {dates.min()} | latest {dates.max()}")
if date_format is None:
    say("date samples: " + str(rows["date_added"].drop_duplicates().head(3).tolist()))
say("coordinate box (lat min, lat max, lon min, lon max): "
    + ", ".join(format(value, ".2f") for value in box))
say("")
say("type_group by purpose")
say(pd.crosstab(out["type_group"], out["purpose"], margins=True).to_string())
say("")
say("flags (rows)")
for column in ["price_bad", "area_bad", "area_under_30", "area_over_5000",
               "coords_outside_box", "dup_key_repeat"]:
    say(f"  {column}: {int(out[column].sum())}")
for column in ["bedrooms_status", "bathrooms_status"]:
    say(f"  {column}: {out[column].value_counts().to_dict()}")
say("")
say("median area (sq yd) and price per sq yd by purpose and type group")
table = out.groupby(["purpose", "type_group"]).agg(
    rows=("row_id", "size"),
    area_p50=("area_sq_yd", "median"),
    price_per_sq_yd_p50=("price_per_sq_yd", "median"),
).round(0)
say(table.to_string())

# ---------- 4. Self checks (numbers come from the step 3.1 audit) ----------
marla = rows["Area Type"] == "Marla"
marla_ratio = out.loc[marla, "area_sq_yd"] / rows.loc[marla, "Area Size"]
kanal = rows["Area Type"] == "Kanal"
kanal_ratio = out.loc[kanal, "area_sq_yd"] / rows.loc[kanal, "Area Size"]
check("Karachi rows 60484 (sale 46669, rent 13815)",
      len(out) == 60484 and (out["purpose"] == "sale").sum() == 46669
      and (out["purpose"] == "rent").sum() == 13815)
check("every purpose was mapped", out["purpose"].notna().all())
check("area unit is only Marla or Kanal", rows["Area Type"].isin(["Marla", "Kanal"]).all())
check("Marla rows are size x 25", (marla_ratio.dropna() - MARLA_SQ_YD).abs().lt(1e-9).all())
check("Kanal rows are size x 500", (kanal_ratio.dropna() - KANAL_SQ_YD).abs().lt(1e-9).all())
check("1 row with price 0 or below and 1 row with bad area",
      out["price_bad"].sum() == 1 and out["area_bad"].sum() == 1)
check("bedrooms 0 in 5633 rows, bedrooms above 10 in 192, baths above 10 in 7",
      (rows["bedrooms"] == 0).sum() == 5633 and (rows["bedrooms"] > 10).sum() == 192
      and (rows["baths"] > 10).sum() == 7)
check("dates parsed, range 2018-08-07 to 2019-07-18",
      dates.min() == pd.Timestamp("2018-08-07") and dates.max() == pd.Timestamp("2019-07-18"))
check("row_id is unique and inside the raw file",
      out["row_id"].is_unique and out["row_id"].between(0, len(raw) - 1).all())
check("coordinates outside the box are under 1 percent", out["coords_outside_box"].mean() < 0.01)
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
