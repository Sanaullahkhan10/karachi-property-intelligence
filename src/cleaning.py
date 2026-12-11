"""Stage 1 cleaning of the 2026 Karachi file.

Input : data/raw/karachi_2026_final.csv  (raw scrape, 21 columns, never committed)
Output: data/interim/karachi_2026_stage1.csv  (no title, url or description)

Every derived column is rebuilt here from the raw text, using rules found in the audits
(src/audit_2026*.py). The friend's cleaned file is read only to double-check our rules.

Rows are removed only when they are broken or exact repeats. Everything else gets a flag.
"""
import os

import pandas as pd

from parsing_utils import (
    parse_area,
    parse_furnished_tag,
    parse_parking_spaces,
    parse_price,
    split_location,
)

RAW_PATH = "data/raw/karachi_2026_final.csv"
FRIEND_PATH = "data/raw/karachi_2026.csv"
OUT_PATH = "data/interim/karachi_2026_stage1.csv"
pd.set_option("display.width", 200)

# Free text and links must never reach the cleaned file
FORBIDDEN_COLUMNS = ["title", "url", "description"]

df = pd.read_csv(RAW_PATH, low_memory=False, encoding="utf-8-sig")
rows_in = len(df)
# Keep the raw row number so every row can be traced back to the raw file
df["row_id"] = df.index
removed = {}  # reason -> number of rows removed

print("=== STAGE 1 CLEANING REPORT ===")
print("rows in (raw file):", rows_in)
print("\nstatus values:")
print(df["status"].value_counts(dropna=False).to_string())

# 1. Remove listings whose page was not found (no coordinates, no description)
mask = df["status"] != "ok"
removed["status is not ok"] = int(mask.sum())
df = df[~mask].copy()

# 2. Price: rebuild price_pkr from price_text (number x unit word)
df["price_unit"], df["price_pkr"] = parse_price(df["price_text"])
print("\nprice units by purpose:")
print(pd.crosstab(df["price_unit"].fillna("missing"), df["purpose"]).to_string())
mask = df["price_pkr"].isna()
removed["price cannot be read"] = int(mask.sum())
df = df[~mask].copy()

# 3. Area: rebuild area_sq_yd from area_text. Marla and Kanal are NOT converted (never guessed)
area_unit, area_sq_yd = parse_area(df["area_text"])
print("\narea units:")
print(area_unit.fillna("missing").value_counts().to_string())
df["area_sq_yd"] = area_sq_yd
mask = df["area_sq_yd"].isna() | (df["area_sq_yd"] <= 0)
removed["area unit is not sq yd or sq ft, or no number"] = int(mask.sum())
df = df[~mask].copy()
df["area_sq_ft"] = df["area_sq_yd"] * 9
df["price_per_sq_yd"] = df["price_pkr"] / df["area_sq_yd"]

# 4. A sale price written in thousands is not a real sale price
mask = (df["purpose"] == "sale") & (df["price_unit"] == "thousand")
removed["sale price written in thousands"] = int(mask.sum())
df = df[~mask].copy()

# 5. Location is "first part, last part". If the last part is only the city,
#    the first part is the society. Otherwise the last part is the society and the first part the phase or block.
df["society_raw"], df["phase_block_raw"] = split_location(df["location"])

# 6. Duplicates: flags first, then remove only the strong ones (same key AND same description)
key_columns = ["purpose", "property_type", "society_raw", "phase_block_raw", "price_pkr", "area_sq_yd", "bedrooms"]
df["dup_key_repeat"] = df.duplicated(subset=key_columns, keep="first").astype(int)
df["dup_description_repeat"] = df.duplicated(subset=["description"], keep="first").astype(int)
mask = df.duplicated(subset=key_columns + ["description"], keep="first")
removed["strong duplicate (same key and description)"] = int(mask.sum())
df = df[~mask].copy()

# 7. Furnished: only the exact tag counts (link-style text is not used)
df["furnished_tag"] = parse_furnished_tag(df["furnished"], df["amenities"])

# 8. Parking: unknown stays missing (NaN), it is not turned into 0
df["parking_spaces"] = parse_parking_spaces(df["parking"])
df["parking_mentioned"] = df["parking"].notna().astype(int)

# 9. Flags (nothing is removed for these)
df["parking_over_10"] = (df["parking_spaces"] > 10).astype(int)
df["area_under_30"] = (df["area_sq_yd"] < 30).astype(int)
df["area_over_5000"] = (df["area_sq_yd"] > 5000).astype(int)

print("\nrows removed, by reason:")
for reason, removed_count in removed.items():
    print("  ", removed_count, "|", reason)
print("rows kept:", len(df))

# 10. Double-check our rules against the friend's cleaned file (read-only, nothing is copied from it)
print("\n=== CHECK AGAINST THE FRIEND'S CLEANED FILE ===")
if os.path.exists(FRIEND_PATH):
    friend = pd.read_csv(FRIEND_PATH, low_memory=False)
    check = df.merge(friend, on="url", how="inner", suffixes=("", "_friend"))
    print("rows in both:", len(check))
    print("rows we kept but the friend removed:", int((~df["url"].isin(friend["url"])).sum()))
    print("rows the friend kept but we removed:", int((~friend["url"].isin(df["url"])).sum()))
    print("price_pkr differs:", int(((check["price_pkr"] - check["price_pkr_friend"]).abs() > 1).sum()))
    print("area_sq_yd differs:", int(((check["area_sq_yd"] - check["area_sq_yd_friend"]).abs() > 0.5).sum()))
    print("society differs:", int((check["society_raw"] != check["society"]).sum()))
    same_block = (check["phase_block_raw"] == check["phase_block"]) | (check["phase_block_raw"].isna() & check["phase_block"].isna())
    print("phase_block differs:", int((~same_block).sum()))
    # The 156 property_type changes: what did the friend change, and is it title based?
    changed = check[check["property_type"] != check["property_type_friend"]]
    print("\nproperty_type changed by the friend:", len(changed))
    print(pd.crosstab(changed["property_type"], changed["property_type_friend"]).to_string())
    unchanged_other = check[(check["property_type"] == "other") & (check["property_type"] == check["property_type_friend"])]
    print("\ntitle keyword counts (counts only): changed rows | other rows that stayed other")
    changed_titles = changed["title"].str.lower()
    stayed_titles = unchanged_other["title"].str.lower()
    for word in ["house", "bungalow", "villa", "portion", "flat", "apartment", "plot", "land", "commercial", "shop", "office"]:
        print(word, "|", int(changed_titles.str.contains(word, regex=False, na=False).sum()), "|", int(stayed_titles.str.contains(word, regex=False, na=False).sum()))
else:
    print("friend's file not found, check skipped")

# 11. Rename the text columns that are still raw, then choose the final columns
df = df.rename(columns={"floor": "floor_raw", "built_year": "built_year_raw"})
keep_columns = [
    "row_id", "purpose", "property_type", "society_raw", "phase_block_raw",
    "latitude", "longitude", "bedrooms", "bathrooms",
    "price_pkr", "area_sq_yd", "area_sq_ft", "price_per_sq_yd",
    "floor_raw", "built_year_raw",
    "furnished_tag", "parking_mentioned", "parking_spaces", "parking_over_10",
    "dup_key_repeat", "dup_description_repeat", "area_under_30", "area_over_5000",
]
for name in FORBIDDEN_COLUMNS:
    assert name not in keep_columns
clean = df[keep_columns]

# 12. Summary of the cleaned data
print("\n=== SUMMARY OF CLEANED DATA ===")
print("rows out:", len(clean))
print(clean.groupby(["purpose", "property_type"]).size().to_string())
print("\nflag counts:")
for flag in ["dup_key_repeat", "dup_description_repeat", "area_under_30", "area_over_5000", "parking_over_10"]:
    print(flag, int(clean[flag].sum()))
print("\nfurnished_tag by purpose (count, share):")
print(clean.groupby("purpose")["furnished_tag"].agg(["sum", "mean"]).round(3).to_string())
number_known = int(clean["parking_spaces"].notna().sum())
mentioned_only = int(((clean["parking_mentioned"] == 1) & clean["parking_spaces"].isna()).sum())
no_information = int((clean["parking_mentioned"] == 0).sum())
print("\nparking: number known | mentioned without number | no information")
print(number_known, "|", mentioned_only, "|", no_information)
print("\nmissing share (%) of key columns:")
check_columns = ["latitude", "longitude", "bedrooms", "bathrooms", "floor_raw", "built_year_raw"]
print((clean[check_columns].isna().mean() * 100).round(1).to_string())
floor_values = clean["floor_raw"].dropna()
print("\nfloor_raw values that are not plain numbers (top 15):")
print(floor_values[~floor_values.str.fullmatch(r"\d+")].value_counts().head(15).to_string())
year_values = clean["built_year_raw"].dropna()
print("\nbuilt_year_raw values that are not 4-digit years (top 15):")
print(year_values[~year_values.str.fullmatch(r"\d{4}")].value_counts().head(15).to_string())

# 13. Save last, so the file only exists when everything above worked
clean.to_csv(OUT_PATH, index=False)
print("\nsaved:", OUT_PATH, "| shape:", clean.shape)
