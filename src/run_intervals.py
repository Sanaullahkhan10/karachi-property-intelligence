"""Step 5.5b: prediction intervals for the random forest, grouped so coverage holds for every kind of row.

Step 5.5 showed that factors by segment are on target overall but too narrow for
not_checked rows and for cheap rents. Five groupings are compared:
  family          one set of factors for the whole family (reference only)
  segment         by segment (type group; plots also by commercial wording)
  segment_status  by segment for checked rows, one shared group for not_checked rows
  tercile_status  by predicted price level (low, mid, high) and status
  segment_status_tercile  the segment_status groups, each split by predicted price level
For every grouping, coverage is measured on each fold with factors built only from
the other folds. Per family, the grouping with the smallest worst coverage gap is
chosen (groups with 300+ rows; ties go to the simpler grouping).

Uses the out-of-fold random forest predictions on unseen areas (data/interim/model_oof.csv).
Outputs (aggregates only, no listing data):
  reports/interval_coverage.csv
  models/interval_config.json
Short summary on screen, full copy in .notes/check_intervals.txt.
"""

import json
import os

import numpy as np
import pandas as pd

from format_utils import format_half_up, round_columns, round_half_up
from interval_utils import (
    ALL_GROUPS,
    GROUPINGS,
    PICK_FROM,
    apply_factors,
    coverage_percent,
    cross_fold_factors,
    group_factors,
    group_keys,
    log_errors,
    median_width_percent,
    price_levels,
)
from report_utils import num

OOF_FILE = "data/interim/model_oof.csv"
FEATURE_FILE = "data/interim/features_2026.csv"
FOLD_FILE = "data/interim/cv_folds.csv"
COVERAGE_FILE = "reports/interval_coverage.csv"
CONFIG_FILE = "models/interval_config.json"
LOG_FILE = ".notes/check_intervals.txt"

FAMILIES = ["sale_home", "rent_home", "sale_plot"]
LEVELS = [0.8, 0.9]
MIN_GROUP_ROWS = 100  # a group needs this many calibration rows, else the factors of all rows are used
MIN_REPORT_ROWS = 30  # smaller groups are not reported
MIN_PICK_ROWS = 300  # only groups of this size count when the grouping is chosen (less noise)
TIE_POINTS = 0.5  # gaps closer than this are a tie: the simpler grouping wins
TOLERANCE = 3.0  # overall coverage within this many points of the level counts as on target

log = []
problems = []
records = []


def say(text=""):
    log.append(str(text))
    print(text)


def percent_level(level):
    # 0.9 * 100 is 90.00000000000001, so round it
    return round(level * 100)


def add_record(family, method, level, group_type, group, mask, values):
    # One row of the coverage table: coverage and median width of a group of rows
    actual, predicted, lower, upper = values
    count = int(mask.sum())
    if count < MIN_REPORT_ROWS:
        return
    records.append({
        "family": family,
        "method": method,
        "level_percent": percent_level(level),
        "group_type": group_type,
        "group": group,
        "rows": count,
        "coverage_percent": coverage_percent(actual[mask], lower[mask], upper[mask]),
        "median_width_percent": median_width_percent(predicted[mask], lower[mask], upper[mask]),
    })


def pick(table, family, method, level, group_type, group):
    # One row of the coverage table, or None when the group was too small
    found = table[
        (table["family"] == family)
        & (table["method"] == method)
        & (table["level_percent"] == level)
        & (table["group_type"] == group_type)
        & (table["group"] == group)
    ]
    if len(found) == 0:
        return None
    return found.iloc[0]


def worst_gap(table, family, method):
    # The group with the largest distance between coverage and level (groups with enough rows)
    found = table[
        (table["family"] == family) & (table["method"] == method) & (table["rows"] >= MIN_PICK_ROWS)
    ]
    if len(found) == 0:
        return None, float("nan")
    gaps = (found["coverage_percent"] - found["level_percent"]).abs()
    return found.loc[gaps.idxmax()], float(gaps.max())


# ---------- 1. Load and join ----------
oof = pd.read_csv(OOF_FILE)
forest = oof[(oof["model"] == "random_forest") & (oof["scheme"] == "unseen")]
forest = forest[["row_id", "model_family", "predicted_price_pkr"]]
columns = ["row_id", "model_family", "price_pkr", "price_check", "type_group", "is_commercial"]
features = pd.read_csv(FEATURE_FILE, usecols=columns)
folds = pd.read_csv(FOLD_FILE, usecols=["row_id", "model_family", "unseen_fold"])
data = forest.merge(features, on=["row_id", "model_family"], how="inner")
data = data.merge(folds, on=["row_id", "model_family"], how="inner")

if not (len(forest) == len(features) == len(data)):
    problems.append("row counts differ: forest " + num(len(forest)) + ", features " + num(len(features))
                    + ", joined " + num(len(data)))
for name in ["predicted_price_pkr", "price_pkr", "unseen_fold"]:
    if int(data[name].isna().sum()) > 0:
        problems.append("missing values in " + name)
if int((data["predicted_price_pkr"] <= 0).sum()) > 0:
    problems.append("predicted price is not positive")
other_status = set(data["price_check"].unique()) - {"ok", "not_checked"}
if other_status:
    problems.append("unexpected price_check values: " + ", ".join(sorted(other_status)))

# Segment = type group; plots are also split by commercial wording (as in the baseline)
plot_segment = "plot_c" + data["is_commercial"].astype(int).astype(str)
data["segment"] = data["type_group"].where(data["type_group"] != "plot", plot_segment)
# Status is known before a price is seen: checked rows have a price reference for their area and type
data["status"] = np.where(data["price_check"] == "ok", "checked", "not_checked")

# ---------- 2. Coverage for every family, grouping and level ----------
arrays = {}
for family in FAMILIES:
    part = data[data["model_family"] == family].reset_index(drop=True)
    actual = part["price_pkr"].to_numpy(dtype=float)
    predicted = part["predicted_price_pkr"].to_numpy(dtype=float)
    errors = log_errors(actual, predicted)
    fold_ids = part["unseen_fold"].to_numpy()
    segments = part["segment"].to_numpy(dtype=object)
    statuses = part["status"].to_numpy(dtype=object)
    # Price level cut points come from the predictions only (no actual price is used)
    cutoffs = np.quantile(predicted, [1 / 3, 2 / 3])
    levels = price_levels(predicted, cutoffs)
    arrays[family] = (errors, segments, statuses, levels, cutoffs)
    subsets = {
        "all": np.ones(len(part), dtype=bool),
        "checked": statuses == "checked",
        "not_checked": statuses == "not_checked",
    }

    for level in LEVELS:
        for grouping in GROUPINGS:
            keys = group_keys(grouping, segments, statuses, levels)
            low, high = cross_fold_factors(errors, keys, fold_ids, level, MIN_GROUP_ROWS)
            lower, upper = apply_factors(predicted, low, high)
            if not (np.isfinite(lower).all() and np.isfinite(upper).all() and (lower < upper).all()):
                problems.append(family + " " + grouping + ": interval bounds are not finite or not ordered")
            values = (actual, predicted, lower, upper)
            for name, mask in subsets.items():
                add_record(family, grouping, level, "subset", name, mask, values)
            for name in np.unique(segments):
                add_record(family, grouping, level, "segment", str(name), segments == name, values)
            for name in ["low", "mid", "high"]:
                add_record(family, grouping, level, "price_tercile", name, levels == name, values)

table = pd.DataFrame(records)

# ---------- 3. Choose a grouping per family and build the final factors ----------
chosen_by_family = {}
config_families = {}
for family in FAMILIES:
    gaps = {method: worst_gap(table, family, method)[1] for method in PICK_FROM}
    if not all(np.isfinite(list(gaps.values()))):
        problems.append(family + ": no group with enough rows to choose a grouping")
        continue
    best = min(gaps.values())
    chosen = next(method for method in PICK_FROM if gaps[method] <= best + TIE_POINTS)
    chosen_by_family[family] = chosen

    errors, segments, statuses, levels, cutoffs = arrays[family]
    keys = group_keys(chosen, segments, statuses, levels)
    family_factors = {}
    for level in LEVELS:
        for name, (low_value, high_value, count) in group_factors(errors, keys, level, MIN_GROUP_ROWS).items():
            family_factors.setdefault(name, {})[str(percent_level(level))] = {
                "low_factor": float(round_half_up(np.exp(low_value), 4)),
                "high_factor": float(round_half_up(np.exp(high_value), 4)),
                "rows": count,
            }
    config_families[family] = {
        "grouping": chosen,
        "price_cutoffs_pkr": [float(round_half_up(x, 0)) for x in cutoffs],
        "factors": family_factors,
    }

# ---------- 4. Short summary ----------
say("=== INTERVAL SUMMARY 5.5b | random forest, unseen areas, factors from the other folds only ===")
say("rows joined " + num(len(data)) + " | groupings " + ", ".join(GROUPINGS))
say("")
say("SECTION 1 | worst coverage gap per grouping (groups with " + str(MIN_PICK_ROWS) + "+ rows, both levels)")
for family in FAMILIES:
    for method in GROUPINGS:
        row, gap = worst_gap(table, family, method)
        width = pick(table, family, method, 80, "subset", "all")
        if row is None or width is None:
            say(family + " | " + method + " | n/a")
            continue
        mark = "  <-- chosen" if chosen_by_family.get(family) == method else ""
        say(family + " | " + method + " | worst gap " + format_half_up(gap, 1) + " pts at " + row["group_type"]
            + " " + row["group"] + " " + str(row["level_percent"]) + " % | width " + format_half_up(width["median_width_percent"], 0)
            + " %" + mark)

say("")
say("SECTION 2 | chosen grouping: coverage by status")
off_target = 0
for family in FAMILIES:
    chosen = chosen_by_family.get(family)
    if chosen is None:
        continue
    for level in [percent_level(x) for x in LEVELS]:
        cells = []
        for name in ["all", "checked", "not_checked"]:
            row = pick(table, family, chosen, level, "subset", name)
            cells.append(name + " " + ("n/a" if row is None else format_half_up(row["coverage_percent"], 1)))
        main = pick(table, family, chosen, level, "subset", "all")
        verdict = "on target"
        if main is None or abs(main["coverage_percent"] - level) > TOLERANCE:
            verdict = "OFF TARGET"
            off_target += 1
        say(family + " " + chosen + " " + str(level) + " % | " + " | ".join(cells) + " | " + verdict)

say("")
say("SECTION 3 | chosen grouping, 80 % level: coverage by predicted price level, then by segment")
for family in FAMILIES:
    chosen = chosen_by_family.get(family)
    if chosen is None:
        continue
    parts = []
    for name in ["low", "mid", "high"]:
        row = pick(table, family, chosen, 80, "price_tercile", name)
        parts.append(name + " " + ("n/a" if row is None else format_half_up(row["coverage_percent"], 1)))
    found = table[
        (table["family"] == family) & (table["method"] == chosen) & (table["level_percent"] == 80)
        & (table["group_type"] == "segment")
    ]
    for _, row in found.iterrows():
        parts.append(row["group"] + " " + format_half_up(row["coverage_percent"], 1) + " (" + num(row["rows"]) + ")")
    say(family + " | " + " | ".join(parts))

say("")
say("SECTION 4 | chosen grouping: factors at the 80 % level (x of the prediction)")
for family in FAMILIES:
    if family not in config_families:
        continue
    parts = []
    for name, entry in config_families[family]["factors"].items():
        if "80" in entry:
            parts.append(name + " x" + format_half_up(entry["80"]["low_factor"], 2) + " to x"
                         + format_half_up(entry["80"]["high_factor"], 2))
    say(family + " | " + " | ".join(parts))

say("")
say("overall lines off target (more than " + format_half_up(TOLERANCE, 0) + " points from the level): " + str(off_target))
for item in problems:
    say("PROBLEM: " + item)

# ---------- 5. Save ----------
if not problems:
    os.makedirs("reports", exist_ok=True)
    os.makedirs("models", exist_ok=True)
    saved = round_columns(table, {"coverage_percent": 1, "median_width_percent": 1})
    saved.to_csv(COVERAGE_FILE, index=False)
    config = {
        "model": "random_forest",
        "scheme": "unseen (errors measured on areas the model did not see)",
        "usage": (
            "Find the family grouping, build the group key as src/interval_utils.group_keys does "
            "(status checked means the area and type have a price reference; level low, mid or high "
            "uses price_cutoffs_pkr on the prediction), take the factors of that key, or of "
            + ALL_GROUPS
            + " when the key is missing. Interval = prediction * low_factor to prediction * high_factor."
        ),
        "levels_percent": [percent_level(x) for x in LEVELS],
        "families": config_families,
    }
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
        f.write("\n")
    say("saved: " + COVERAGE_FILE + " (" + num(len(saved)) + " rows), " + CONFIG_FILE)

with open(LOG_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(log))
if problems:
    raise SystemExit(1)
