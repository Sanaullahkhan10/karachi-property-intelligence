"""Read-only audit: how did the friend change property_type, and why did he drop 26 rows?

Part A: rows where the friend changed property_type (other to flat, house or plot).
Part B: rows we kept but the friend removed.
Titles and links are used only to count keywords. They are never printed or saved.
"""

import os
import sys

import pandas as pd

RAW_FILE = "data/raw/karachi_2026_final.csv"
FRIEND_FILE = "data/raw/karachi_2026.csv"
STAGE1_FILE = "data/interim/karachi_2026_stage1.csv"
REPORT_FILE = ".notes/audit_2026_friend_changes_output.txt"

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def make_group(friend_type):
    """Name the group of an other row, based on what the friend did with it."""
    if friend_type == "other":
        return "stayed_other"
    return "to_" + str(friend_type)


# Load the stage 1 file and the raw file (only the columns we need)
stage1 = pd.read_csv(STAGE1_FILE)
raw = pd.read_csv(
    RAW_FILE, low_memory=False, encoding="utf-8-sig",
    usecols=["purpose", "latitude", "title", "url"],
)
raw["row_id"] = raw.index  # same rule as in cleaning.py

# Sanity check: does row_id point to the right raw row? Latitude must match.
check = stage1.merge(raw, on="row_id", how="left", suffixes=("", "_raw"))
no_raw_row = int(check["url"].isna().sum())
lat_new = pd.to_numeric(check["latitude"], errors="coerce")
lat_old = pd.to_numeric(check["latitude_raw"], errors="coerce")
same_lat = ((lat_new - lat_old).abs() < 0.000001) | (lat_new.isna() & lat_old.isna())
bad_lat = int((~same_lat).sum())
purpose_new = check["purpose"].astype(str).str.lower().str.strip()
purpose_old = check["purpose_raw"].astype(str).str.lower().str.strip()
bad_purpose = int((purpose_new != purpose_old).sum())
say("sanity check | stage 1 rows " + str(len(stage1)) + " | no raw row " + str(no_raw_row)
    + " | latitude differs " + str(bad_lat) + " | purpose text differs " + str(bad_purpose))
if no_raw_row > 0 or bad_lat > len(stage1) * 0.01:
    say("STOP: row_id does not match the raw file. Do not continue.")
    sys.exit(1)

# Load the friend file (only url and property_type are needed)
friend = pd.read_csv(FRIEND_FILE, low_memory=False, usecols=["url", "property_type"])
friend = friend.rename(columns={"property_type": "type_friend"})
friend = friend.dropna(subset=["url"]).drop_duplicates(subset="url")

# Join: stage 1 + raw title and url + friend type. The _merge column tells if the friend kept the row.
data = stage1.merge(raw[["row_id", "title", "url"]], on="row_id", how="left")
data = data.merge(friend, on="url", how="left", indicator=True)
say("rows after joining: " + str(len(data)) + " (stage 1 has " + str(len(stage1)) + ")")

# Make sure number columns are numbers
for col in ["bedrooms", "bathrooms", "area_sq_yd", "price_per_sq_yd", "price_pkr"]:
    data[col] = pd.to_numeric(data[col], errors="coerce")

# ---------- PART A ----------
in_friend = data[data["_merge"] == "both"]
changed = in_friend[in_friend["property_type"] != in_friend["type_friend"]]
say("")
say("=== PART A: rows where the friend changed property_type: " + str(len(changed)) + " ===")
say("friend type missing: " + str(int(in_friend["type_friend"].isna().sum())))
say(pd.crosstab(changed["property_type"], changed["type_friend"]).to_string())

others = in_friend[in_friend["property_type"] == "other"].copy()
others["group"] = others["type_friend"].apply(make_group)
group_names = sorted(others["group"].unique())

say("")
say("--- profile of each group of other rows ---")
for group in group_names:
    rows = others[others["group"] == group]
    sale_share = round((rows["purpose"] == "sale").mean() * 100, 1)
    floor_known = round(rows["floor_raw"].notna().mean() * 100, 1)
    built_known = round(rows["built_year_raw"].notna().mean() * 100, 1)
    parking_known = round(rows["parking_spaces"].notna().mean() * 100, 1)
    furnished = round(pd.to_numeric(rows["furnished_tag"], errors="coerce").mean() * 100, 1)
    say(
        group + " | rows " + str(len(rows))
        + " | sale % " + str(sale_share)
        + " | floor known % " + str(floor_known)
        + " | built year known % " + str(built_known)
        + " | parking known % " + str(parking_known)
        + " | furnished tag % " + str(furnished)
        + " | median bedrooms " + str(rows["bedrooms"].median())
        + " | median bathrooms " + str(rows["bathrooms"].median())
        + " | median area sq yd " + str(rows["area_sq_yd"].median())
    )

# Keyword check: share of rows (percent) whose title or link contains the word. Counts only.
others["title_low"] = others["title"].fillna("").str.lower()
others["url_low"] = others["url"].fillna("").str.lower()
words = ["house", "bungalow", "villa", "portion", "flat", "apartment", "penthouse",
         "plot", "land", "commercial", "shop", "office", "building"]
for source_name, text_col in [("title", "title_low"), ("link", "url_low")]:
    say("")
    say("--- keyword share (percent of rows) in the " + source_name + " ---")
    for word in words:
        line = word
        for group in group_names:
            rows = others[others["group"] == group]
            share = round(rows[text_col].str.contains(word, regex=False).mean() * 100, 1)
            line = line + " | " + group + " " + str(share)
        say(line)

# ---------- PART B ----------
not_in_friend = data[data["_merge"] == "left_only"]
say("")
say("=== PART B: rows we kept but the friend removed: " + str(len(not_in_friend)) + " ===")
say(pd.crosstab(not_in_friend["purpose"], not_in_friend["property_type"]).to_string())
say("latitude missing: " + str(int(not_in_friend["latitude"].isna().sum())))

say("")
say("--- flags: count in these rows | share in all rows (percent) ---")
for flag in ["dup_key_repeat", "dup_description_repeat", "area_under_30", "area_over_5000", "parking_over_10"]:
    say(flag + " | " + str(int(not_in_friend[flag].sum())) + " | " + str(round(data[flag].mean() * 100, 1)))

say("")
say("--- context: price per sq yd, 1st and 99th percentile of all rows ---")
for purpose in ["sale", "rent"]:
    part = data[data["purpose"] == purpose]["price_per_sq_yd"]
    say(purpose + " | p1 " + str(round(part.quantile(0.01), 0)) + " | p99 " + str(round(part.quantile(0.99), 0)))

say("")
say("--- the removed rows (numbers only, sorted by price per sq yd) ---")
table_columns = ["row_id", "purpose", "property_type", "price_pkr", "area_sq_yd", "price_per_sq_yd", "bedrooms"]
table = not_in_friend[table_columns].sort_values("price_per_sq_yd").head(40)
say(table.to_string(index=False))

# Save the report (utf-8)
os.makedirs(".notes", exist_ok=True)
say("")
say("saved: " + REPORT_FILE)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")
