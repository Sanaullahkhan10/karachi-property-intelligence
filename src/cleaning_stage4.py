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

from flag_utils import (
    NOT_COMMERCIAL_PATTERN,
    find_commercial,
    is_price_flagged,
    make_area_ratio,
    make_model_ready,
    make_price_check,
    make_price_check_reason,
    make_price_ratio,
    make_years_to_completion,
    reference_median,
)
from report_utils import percent

# ---------- Settings (all rules live here) ----------
INPUT_FILE = "data/interim/karachi_2026_stage3.csv"
OUTPUT_FILE = "data/interim/karachi_2026_stage4.csv"
REPORT_FILE = ".notes/cleaning_stage4_report.txt"
RAW_FILE = "data/raw/karachi_2026_final.csv"   # only the title column is read, never saved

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
rows["is_commercial"] = find_commercial(title_text, place_text, NOT_COMMERCIAL_PATTERN)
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
rows["price_ref_level"], rows["ref_median"] = reference_median(rows, eligible, MIN_REF_ROWS)

has_ref = rows["price_ref_level"] != "none"

# ---------- 4. Price ratio ----------
rows["price_ratio"] = make_price_ratio(rows["price_per_sq_yd"], rows["ref_median"], has_ref)

# ---------- 5. Area ratio (non plots with 1 to 10 bedrooms) ----------
# Compares the area with the typical area of the same purpose, type group and bedrooms.
rows["area_ratio"] = make_area_ratio(rows, eligible, is_plot, MIN_REF_ROWS)

# ---------- 6. price_check and the reason ----------
rows["price_check_reason"] = make_price_check_reason(eligible, has_ref, usable, is_wide)
rows["price_check"] = make_price_check(
    has_ref,
    rows["price_ratio"],
    rows["area_ratio"],
    is_plot,
    low_limit=LOW_LIMIT,
    high_limit=HIGH_LIMIT,
    plot_low_limit=PLOT_LOW_LIMIT,
    plot_high_limit=PLOT_HIGH_LIMIT,
    area_ratio_suspect=AREA_RATIO_SUSPECT,
)

# ---------- 7. model_ready ----------
# 1 = usable for model training and price statistics.
# Not ready: area flags, bad price, or a price flag. not_checked rows stay in.
flagged_price = is_price_flagged(rows["price_check"])
rows["model_ready"] = make_model_ready(usable, flagged_price)

# ---------- 8. Built year helpers ----------
rows["age_known"] = (rows["built_year_status"] == "ok").astype(int)
future = rows["built_year_status"] == "future_year"
rows["years_to_completion"] = make_years_to_completion(
    future, rows["built_year_num"], REFERENCE_YEAR
)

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
