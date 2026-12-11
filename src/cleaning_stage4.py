"""Stage 4 cleaning for the 2026 Karachi file.

Reads data/interim/karachi_2026_stage3.csv and adds:
  price_check          ok, price_low, price_high, area_unit_suspect or not_checked
  price_check_reason   why a row was checked or not checked
  price_ref_level      area, area_root or none (which group gave the reference price)
  price_ratio          price per sq yd divided by the reference median
  is_commercial        1 if the title or place name says commercial (not near commercial)
  area_ratio           area divided by the typical area for the same bedrooms
  model_ready          1 if the row may be used for model training and price statistics
  age_known            1 if the built year is a valid past year
  years_to_completion  years until a future built year (off plan or under construction)

The rules are evidence based flags, not proof. No row is deleted and no value is changed.
No listing text is read or saved.
"""
import sys

import numpy as np
import pandas as pd

# ---------- Settings (all rules live here) ----------
INPUT_FILE = "data/interim/karachi_2026_stage3.csv"
OUTPUT_FILE = "data/interim/karachi_2026_stage4.csv"
REPORT_FILE = ".notes/cleaning_stage4_report.txt"
RAW_FILE = "data/raw/karachi_2026_final.csv"   # only the title column is read, never saved
# A phrase like "near commercial" or "non commercial" does not make a plot commercial
NOT_COMMERCIAL_PATTERN = r"\b(?:(?:near|nearby|facing|behind|back of|opposite|close to|next to|adjacent to)\s+(?:\w+\s+){0,2}|non[\s-]*|not\s+)commercial"

MIN_REF_ROWS = 20          # a reference group needs at least this many usable rows
LOW_LIMIT = 0.33           # non plot: price ratio below this is price_low
HIGH_LIMIT = 3.0           # non plot: price ratio above this is price_high
PLOT_LOW_LIMIT = 0.2       # plots have heavier tails, so wider limits
PLOT_HIGH_LIMIT = 5.0
AREA_RATIO_SUSPECT = 4.0   # area at least 4 times the typical area for the same bedrooms
REFERENCE_YEAR = 2026      # scrape year, used for property age and years to completion

report_lines = []
check_results = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def check(name, passed):
    """Store the result of one self check."""
    check_results.append((name, bool(passed)))


def percent(part, whole):
    """Percentage rounded to 1 decimal, safe when whole is 0."""
    if whole == 0:
        return 0.0
    return round(100 * part / whole, 1)


# ---------- 1. Load ----------
rows = pd.read_csv(INPUT_FILE, low_memory=False)
rows_in = len(rows)
say("STAGE 4 CLEANING REPORT")
say(f"input rows: {rows_in}")

# ---------- 2. Which rows can be judged at all ----------
# Rows with an area flag (under 30 or over 5000 sq yd) are never judged.
area_flag = (rows["area_under_30"] == 1) | (rows["area_over_5000"] == 1)
price_ok = (rows["price_pkr"] > 0) & (rows["price_per_sq_yd"] > 0)
usable = price_ok & ~area_flag
# Wide areas (very spread out) have no fair median, so they are not judged either.
is_wide = rows["area_quality"] == "wide"
eligible = usable & ~is_wide
is_plot = rows["type_group"] == "plot"

# ---------- 2b. Commercial wording ----------
# A commercial plot is priced differently from a residential plot in the same area,
# so plots are compared only with plots of the same kind.
# The raw title is read here only to find the word commercial. It is never saved.
raw_titles = pd.read_csv(RAW_FILE, usecols=["title"])["title"].fillna("").str.lower()
check("every row_id exists in the raw file", rows["row_id"].isin(raw_titles.index).all())
title_text = rows["row_id"].map(raw_titles).fillna("")
place_text = rows["area_leaf"].fillna("").astype(str).str.lower()
# Remove phrases like "near commercial" first, then look for the word that is left.
title_clean = title_text.str.replace(NOT_COMMERCIAL_PATTERN, " ", regex=True)
place_clean = place_text.str.replace(NOT_COMMERCIAL_PATTERN, " ", regex=True)
rows["is_commercial"] = (
    title_clean.str.contains("commercial") | place_clean.str.contains("commercial")
).astype(int)
# Only plots use it for the reference group (other types always get 0 here).
rows["ref_split"] = np.where(is_plot, rows["is_commercial"], 0)

sale_plot_rows = is_plot & (rows["purpose"] == "sale")
near_only = title_text.str.contains("commercial") & (rows["is_commercial"] == 0)
say("")
say(f"is_commercial = 1: {int(rows['is_commercial'].sum())} rows "
    f"({int(rows.loc[sale_plot_rows, 'is_commercial'].sum())} are sale plots)")
say(f"rows with the word commercial only in a near or non phrase: {int(near_only.sum())}")
# Sanity check of the row_id to title mapping: plot rows should say plot far more often.
say(f"title mapping check: word plot in {percent(int(title_text[is_plot].str.contains('plot').sum()), int(is_plot.sum()))} percent "
    f"of plot rows, {percent(int(title_text[~is_plot].str.contains('plot').sum()), int((~is_plot).sum()))} percent of other rows")

# ---------- 3. Reference median price per sq yd ----------
# Try the area first, then the area root. Plots only use their own area.
rows["price_ref_level"] = "none"
rows["ref_median"] = np.nan
eligible_rows = rows[eligible]
levels = [
    ("area", ["purpose", "type_group", "area", "ref_split"]),
    ("area_root", ["purpose", "type_group", "area_root", "ref_split"]),
]
for level_name, key_columns in levels:
    group_sizes = eligible_rows.groupby(key_columns)["price_per_sq_yd"].transform("size")
    group_medians = eligible_rows.groupby(key_columns)["price_per_sq_yd"].transform("median")
    plot_here = eligible_rows["type_group"] == "plot"
    if level_name == "area":
        # plots need an area with good quality
        level_allowed = ~plot_here | (eligible_rows["area_quality"] == "ok")
    else:
        # plots never fall back to the area root
        level_allowed = ~plot_here
    no_reference_yet = rows.loc[eligible_rows.index, "price_ref_level"] == "none"
    take = no_reference_yet & level_allowed & (group_sizes >= MIN_REF_ROWS)
    take_index = take[take].index
    rows.loc[take_index, "price_ref_level"] = level_name
    rows.loc[take_index, "ref_median"] = group_medians.loc[take_index]

has_ref = rows["price_ref_level"] != "none"

# ---------- 4. Price ratio ----------
rows["price_ratio"] = np.nan
rows.loc[has_ref, "price_ratio"] = (
    rows.loc[has_ref, "price_per_sq_yd"] / rows.loc[has_ref, "ref_median"]
)

# ---------- 5. Area ratio (non plots with 1 to 10 bedrooms) ----------
# Compares the area with the typical area of the same purpose, type group and bedrooms.
rows["area_ratio"] = np.nan
bedrooms_ok = rows["bedrooms"].between(1, 10)
area_part = rows[eligible & ~is_plot & bedrooms_ok]
bed_keys = ["purpose", "type_group", "bedrooms"]
bed_sizes = area_part.groupby(bed_keys)["area_sq_yd"].transform("size")
bed_medians = area_part.groupby(bed_keys)["area_sq_yd"].transform("median")
area_ratio = (area_part["area_sq_yd"] / bed_medians).where(bed_sizes >= MIN_REF_ROWS)
rows.loc[area_part.index, "area_ratio"] = area_ratio

# ---------- 6. price_check and the reason ----------
rows["price_check_reason"] = "checked"
rows.loc[eligible & ~has_ref, "price_check_reason"] = "no_reference"
rows.loc[usable & is_wide, "price_check_reason"] = "wide_area"
rows.loc[~usable, "price_check_reason"] = "bad_area_or_price"

low_limit = np.where(is_plot, PLOT_LOW_LIMIT, LOW_LIMIT)
high_limit = np.where(is_plot, PLOT_HIGH_LIMIT, HIGH_LIMIT)
too_low = has_ref & (rows["price_ratio"] < low_limit)
too_high = has_ref & (rows["price_ratio"] > high_limit)
# a very cheap row with a very big area for its bedrooms looks like sq ft typed as sq yd
unit_suspect = too_low & ~is_plot & (rows["area_ratio"] >= AREA_RATIO_SUSPECT)

rows["price_check"] = "not_checked"
rows.loc[has_ref, "price_check"] = "ok"
rows.loc[too_low, "price_check"] = "price_low"
rows.loc[too_high, "price_check"] = "price_high"
rows.loc[unit_suspect, "price_check"] = "area_unit_suspect"

# ---------- 7. model_ready ----------
# 1 = usable for model training and price statistics.
# Not ready: area flags, bad price, or a price flag. not_checked rows stay in.
flagged_price = rows["price_check"].isin(["price_low", "price_high", "area_unit_suspect"])
rows["model_ready"] = (usable & ~flagged_price).astype(int)

# ---------- 8. Built year helpers ----------
rows["age_known"] = (rows["built_year_status"] == "ok").astype(int)
rows["years_to_completion"] = np.nan
future = rows["built_year_status"] == "future_year"
rows.loc[future, "years_to_completion"] = rows.loc[future, "built_year_num"] - REFERENCE_YEAR

# ---------- 9. Report ----------
say("")
say("SETTINGS")
say(f"  min reference rows {MIN_REF_ROWS} | non plot limits {LOW_LIMIT} and {HIGH_LIMIT} "
    f"| plot limits {PLOT_LOW_LIMIT} and {PLOT_HIGH_LIMIT} | area ratio suspect {AREA_RATIO_SUSPECT}")
say("")
say("A. price_check by purpose")
say(pd.crosstab(rows["purpose"], rows["price_check"], margins=True).to_string())
say("")
say("B. price_check_reason")
say(rows["price_check_reason"].value_counts().to_string())
say("")
say("C. reference level by type group")
say(pd.crosstab(rows["type_group"], rows["price_ref_level"], margins=True).to_string())

checked_rows = rows[rows["price_check_reason"] == "checked"]
say("")
say("D. checked rows: purpose | type group | checked | ok | price_low | price_high | "
    "area_unit_suspect | flagged percent")
for (purpose_name, type_name), part in checked_rows.groupby(["purpose", "type_group"]):
    counts = part["price_check"].value_counts()
    total = len(part)
    ok_rows = int(counts.get("ok", 0))
    say(f"  {purpose_name} | {type_name} | {total} | {ok_rows} | {int(counts.get('price_low', 0))} | "
        f"{int(counts.get('price_high', 0))} | {int(counts.get('area_unit_suspect', 0))} | "
        f"{percent(total - ok_rows, total)}")

say("")
say("E. sale plot limit calibration (ratio to the median of the same area)")
plot_sale = rows[is_plot & (rows["purpose"] == "sale") & has_ref]
say(f"  sale plot rows with a reference: {len(plot_sale)}")
for limit in [0.15, 0.2, 0.25, 0.33]:
    n = int((plot_sale["price_ratio"] < limit).sum())
    say(f"  ratio below {limit}: {n} ({percent(n, len(plot_sale))} percent)")
for limit in [3, 4, 5, 7, 10]:
    n = int((plot_sale["price_ratio"] > limit).sum())
    say(f"  ratio above {limit}: {n} ({percent(n, len(plot_sale))} percent)")

say("")
say("F. area_unit_suspect rows (no listing text), sorted by area ratio")
suspect = rows[rows["price_check"] == "area_unit_suspect"].sort_values("area_ratio", ascending=False)
say(f"  rows: {len(suspect)}")
show_columns = ["row_id", "purpose", "type_group", "area", "area_sq_yd", "bedrooms",
                "price_per_sq_yd", "price_ratio", "area_ratio"]
say(suspect[show_columns].head(40).round(2).to_string(index=False))

say("")
say("G. areas with at least 50 checked rows and the highest flagged share")
checked_rows = checked_rows.assign(flagged=(checked_rows["price_check"] != "ok").astype(int))
by_area = checked_rows.groupby("area")["flagged"].agg(["size", "sum"])
by_area.columns = ["checked_rows", "flagged_rows"]
by_area = by_area[by_area["checked_rows"] >= 50]
by_area["flagged_percent"] = (100 * by_area["flagged_rows"] / by_area["checked_rows"]).round(1)
say(by_area.sort_values("flagged_percent", ascending=False).head(10).to_string())

say("")
say("H. model_ready by purpose and type group: rows | ready | percent ready")
for (purpose_name, type_name), part in rows.groupby(["purpose", "type_group"]):
    ready = int(part["model_ready"].sum())
    say(f"  {purpose_name} | {type_name} | {len(part)} | {ready} | {percent(ready, len(part))}")
say(f"  total model_ready: {int(rows['model_ready'].sum())} of {len(rows)}")
ready_rows = rows[rows["model_ready"] == 1]
say(f"  model_ready rows without latitude or longitude: {int(ready_rows['latitude'].isna().sum())}")

say("")
say("I. built year helpers")
say(f"  age_known = 1: {int(rows['age_known'].sum())} of {len(rows)}")
say("  years_to_completion by purpose (future_year rows):")
say(pd.crosstab(rows.loc[future, "purpose"], rows.loc[future, "years_to_completion"]).to_string())

# ---------- 10. Self checks ----------
non_plot_ref = has_ref & ~is_plot
plot_ref = has_ref & is_plot
check("row count unchanged and row_id unique", len(rows) == rows_in and rows["row_id"].is_unique)
check("price_check has only the 5 allowed values",
      set(rows["price_check"].unique()) <= {"ok", "price_low", "price_high", "area_unit_suspect", "not_checked"})
check("price_ratio is missing exactly when there is no reference",
      (rows["price_ratio"].isna() == (rows["price_ref_level"] == "none")).all())
check("non plot low flags equal rows below the low limit",
      rows.loc[non_plot_ref, "price_check"].isin(["price_low", "area_unit_suspect"]).sum()
      == (rows.loc[non_plot_ref, "price_ratio"] < LOW_LIMIT).sum())
check("non plot high flags equal rows above the high limit",
      (rows.loc[non_plot_ref, "price_check"] == "price_high").sum()
      == (rows.loc[non_plot_ref, "price_ratio"] > HIGH_LIMIT).sum())
check("plot flags equal rows outside the plot limits",
      rows.loc[plot_ref, "price_check"].isin(["price_low", "price_high"]).sum()
      == ((rows.loc[plot_ref, "price_ratio"] < PLOT_LOW_LIMIT)
          | (rows.loc[plot_ref, "price_ratio"] > PLOT_HIGH_LIMIT)).sum())
check("no plot uses the area root and no wide area row has a reference",
      not (is_plot & (rows["price_ref_level"] == "area_root")).any() and not (is_wide & has_ref).any())
check("area_unit_suspect rows are non plots with low price ratio and big area ratio",
      (suspect["type_group"] != "plot").all() and (suspect["price_ratio"] < LOW_LIMIT).all()
      and (suspect["area_ratio"] >= AREA_RATIO_SUSPECT).all())
check("area flag rows are not_checked and not model_ready",
      (rows.loc[area_flag, "price_check"] == "not_checked").all()
      and (rows.loc[area_flag, "model_ready"] == 0).all())
check("model_ready rows are ok or not_checked and flagged rows are not ready",
      rows.loc[rows["model_ready"] == 1, "price_check"].isin(["ok", "not_checked"]).all()
      and (rows.loc[flagged_price, "model_ready"] == 0).all())
check("years_to_completion only for future_year rows, from 1 to 6",
      rows.loc[~future, "years_to_completion"].isna().all()
      and rows.loc[future, "years_to_completion"].between(1, 6).all())

say("")
say("SELF CHECKS")
for check_name, check_passed in check_results:
    say(f"  {'PASS' if check_passed else 'FAIL'} | {check_name}")
all_passed = all(passed for name, passed in check_results)

# ---------- 11. Save ----------
if all_passed:
    rows.drop(columns=["ref_median", "ref_split"]).to_csv(OUTPUT_FILE, index=False)
    say(f"saved: {OUTPUT_FILE}")
else:
    say("a self check failed: the stage 4 file was NOT saved")
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines))
say(f"saved: {REPORT_FILE}")
sys.exit(0 if all_passed else 1)
