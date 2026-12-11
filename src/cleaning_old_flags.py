"""Step 3.7: price-outlier flags for the 2018-19 and 2023 stage 1 files.

Uses the same tested functions as the 2026 stage 4 (flag_utils.py). The price per sq yd of a
row is divided by the median of its place, purpose and type group (at least 20 usable rows).
Rows far from that median are flagged and never deleted. The stage 1 files stay unchanged
and new stage 2 files are written. Old files have no area tree, so the place name is the
reference. The 2023 file has only 3 places, so its reference is wide and its flags are crude.
"""
import sys

import pandas as pd

from flag_utils import (
    is_price_flagged,
    make_area_ratio,
    make_model_ready,
    make_price_check,
    make_price_check_reason,
    make_price_ratio,
    reference_median,
)

# name, input file, output file, place column
SNAPSHOTS = [
    ("2018_19", "data/interim/zameen_2018_2019_karachi_stage1.csv",
     "data/interim/zameen_2018_2019_karachi_stage2.csv", "location_raw"),
    ("2023", "data/interim/karachi_2023_stage1.csv",
     "data/interim/karachi_2023_stage2.csv", "place_top"),
]
REPORT_FILE = ".notes/cleaning_old_flags_report.txt"

# Same limits as the 2026 stage 4 (non plot rows)
MIN_REF_ROWS = 20
LOW_LIMIT = 0.33
HIGH_LIMIT = 3.0
PLOT_LOW_LIMIT = 0.2      # needed by the function, old files have no plots
PLOT_HIGH_LIMIT = 5.0
AREA_RATIO_SUSPECT = 4.0
ALLOWED_LABELS = ["ok", "price_low", "price_high", "area_unit_suspect", "not_checked"]
SENSITIVITY_LIMITS = [(0.25, 4.0), (0.33, 3.0), (0.4, 2.5)]   # low and high limit pairs
MIN_PLACE_ROWS = 50       # places with fewer checked rows are not ranked
PLACES_SHOWN = 6

all_lines = []
check_results = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    all_lines.append(str(text))


def note(text=""):
    """Keep a line for the report file only."""
    all_lines.append(str(text))


def percent(part, whole):
    """Percent with one decimal, 0 if the whole is empty."""
    if whole == 0:
        return 0.0
    return round(100 * part / whole, 1)


def clean_key(texts):
    """Lower case and strip place names so that the same place gets the same key."""
    return texts.str.strip().str.lower()


def check(name, passed):
    """Remember the result of one self check."""
    check_results.append((name, bool(passed)))


def make_usable(data, snapshot_name):
    """True where price and area are valid (same rule as the audits 3.5 and 3.6)."""
    usable = ((data["price_bad"] == 0) & (data["area_under_30"] == 0)
              & (data["area_over_5000"] == 0) & (data["price_per_sq_yd"] > 0))
    if snapshot_name == "2018_19":
        usable = usable & (data["area_bad"] == 0)
    else:
        # 2023 has an area_missing flag, and rows with a doubtful purpose are left out
        usable = usable & (data["area_missing"] == 0) & (data["purpose_doubt"] == 0)
    return usable


def add_price_flags(data, place_column, usable):
    """Add the price check columns to one snapshot table and return it."""
    # The shared functions expect these column names, so build a small working table
    work = pd.DataFrame({
        "purpose": data["purpose"],
        "type_group": data["type_group"],
        "area": clean_key(data[place_column]),
        "area_quality": "ok",        # old files have no wide area test
        "ref_split": 0,              # no commercial split (old files have no plots)
        "price_per_sq_yd": data["price_per_sq_yd"],
        "area_sq_yd": data["area_sq_yd"],
        "bedrooms": data["bedrooms"],
    })
    work["area_root"] = work["area"]  # no area tree: the place is its own root
    # Only usable rows with a known place can be checked
    eligible = usable & work["area"].notna()
    is_plot = work["type_group"] == "plot"
    never_wide = pd.Series(False, index=data.index)

    # Reference median, price ratio and area ratio (same functions as stage 4)
    ref_level, ref_median = reference_median(work, eligible, MIN_REF_ROWS)
    has_ref = ref_level != "none"
    price_ratio = make_price_ratio(work["price_per_sq_yd"], ref_median, has_ref)
    area_ratio = make_area_ratio(work, eligible, is_plot, MIN_REF_ROWS)

    # Label every row, then build the growth_ready flag (usable and not flagged)
    price_check = make_price_check(
        has_ref, price_ratio, area_ratio, is_plot,
        low_limit=LOW_LIMIT, high_limit=HIGH_LIMIT,
        plot_low_limit=PLOT_LOW_LIMIT, plot_high_limit=PLOT_HIGH_LIMIT,
        area_ratio_suspect=AREA_RATIO_SUSPECT,
    )
    flagged = is_price_flagged(price_check)

    data["place_key"] = work["area"]
    data["price_ref_level"] = ref_level
    data["ref_median"] = ref_median
    data["price_ratio"] = price_ratio
    data["area_ratio"] = area_ratio
    data["price_check"] = price_check
    data["price_check_reason"] = make_price_check_reason(eligible, has_ref, usable, never_wide)
    data["growth_ready"] = make_model_ready(usable, flagged).astype(int)
    return data


tables = []
for snapshot_name, input_file, output_file, place_column in SNAPSHOTS:
    data = pd.read_csv(input_file, low_memory=False)
    original = data.copy()
    usable = make_usable(data, snapshot_name)
    data = add_price_flags(data, place_column, usable)
    has_ref = data["price_ref_level"] != "none"
    flagged = is_price_flagged(data["price_check"])

    # ---------- Summary of this snapshot ----------
    say(f"SNAPSHOT {snapshot_name} | rows {len(data)} | usable {int(usable.sum())}")
    label_counts = data["price_check"].value_counts()
    parts = []
    for label in ALLOWED_LABELS:
        parts.append(f"{label} {int(label_counts.get(label, 0))}")
    say("  price_check: " + " | ".join(parts))
    say(f"  growth_ready {int(data['growth_ready'].sum())} | "
        f"usable rows without reference {int((usable & ~has_ref).sum())}")

    # Flag share among the rows that were really checked (as in the 2026 report)
    checked = data[data["price_check_reason"] == "checked"].copy()
    checked["flagged"] = (checked["price_check"] != "ok").astype(int)
    say(f"  checked rows {len(checked)} | flagged {int(checked['flagged'].sum())} "
        f"({percent(int(checked['flagged'].sum()), len(checked))} percent)")

    by_type = checked.groupby(["purpose", "type_group"])["flagged"].agg(
        checked_rows="size", flagged_rows="sum")
    by_type["flagged_percent"] = 100 * by_type["flagged_rows"] / by_type["checked_rows"]
    say("  flag share by purpose and type group:")
    say(by_type.round(1).to_string())

    by_place = checked.groupby("place_key")["flagged"].agg(
        checked_rows="size", flagged_rows="sum")
    by_place["flagged_percent"] = 100 * by_place["flagged_rows"] / by_place["checked_rows"]
    note(f"FULL TABLE {snapshot_name}: flag share by place")
    note(by_place.sort_values("flagged_percent", ascending=False).round(1).to_string())
    ranked = by_place[by_place["checked_rows"] >= MIN_PLACE_ROWS]
    ranked = ranked.sort_values("flagged_percent", ascending=False).head(PLACES_SHOWN)
    say(f"  places with the highest flag share (at least {MIN_PLACE_ROWS} checked rows):")
    say(ranked.round(1).to_string())

    # Sensitivity: how many checked rows would be flagged with other limits
    say("  sensitivity (share of checked rows outside the limits, by price ratio only):")
    for low_limit, high_limit in SENSITIVITY_LIMITS:
        outside = (checked["price_ratio"] < low_limit) | (checked["price_ratio"] > high_limit)
        say(f"    low {low_limit} high {high_limit}: "
            f"{percent(int(outside.sum()), len(checked))} percent")
    say("")

    # ---------- Self checks ----------
    check(f"{snapshot_name}: row count unchanged", len(data) == len(original))
    check(f"{snapshot_name}: row_id unique", data["row_id"].is_unique)
    check(f"{snapshot_name}: only known price_check labels",
          data["price_check"].isin(ALLOWED_LABELS).all())
    check(f"{snapshot_name}: no reference means not_checked",
          (data.loc[~has_ref, "price_check"] == "not_checked").all())
    check(f"{snapshot_name}: no price ratio without reference",
          data.loc[~has_ref, "price_ratio"].isna().all())
    check(f"{snapshot_name}: flagged rows are usable and have a reference",
          (has_ref[flagged] & usable[flagged]).all())
    check(f"{snapshot_name}: growth_ready is usable and not flagged",
          ((data["growth_ready"] == 1) == (usable & ~flagged)).all())
    check(f"{snapshot_name}: stage 1 columns unchanged",
          data[original.columns].equals(original))
    if snapshot_name == "2023":
        check("2023: purpose_doubt rows are not growth_ready",
              (data.loc[data["purpose_doubt"] == 1, "growth_ready"] == 0).all())
    tables.append((output_file, data))

# ---------- Self check result ----------
failed_names = []
for check_name, passed in check_results:
    if not passed:
        failed_names.append(check_name)
say(f"SELF CHECKS: {len(check_results) - len(failed_names)} of {len(check_results)} passed")
for failed_name in failed_names:
    say("  FAILED: " + failed_name)

with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(all_lines))
say(f"saved: {REPORT_FILE}")

# Save the stage 2 files only if every check passed
if failed_names:
    sys.exit(1)
for output_file, data in tables:
    data.to_csv(output_file, index=False)
    say(f"saved: {output_file}")
