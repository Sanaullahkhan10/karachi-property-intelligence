"""Step 5.5: prediction intervals for the random forest, with measured coverage.

Uses the out-of-fold predictions of the random forest tested on unseen areas
(data/interim/model_oof.csv, scheme unseen). Log errors give interval factors.
Coverage is measured on every fold with factors built only from the other folds.
Two ways are compared: one set of factors per family, and one set per segment
(type group; plots also split by commercial wording).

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
    apply_factors,
    coverage_percent,
    cross_fold_factors,
    group_factors,
    log_errors,
    median_width_percent,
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
MIN_GROUP_ROWS = 100  # a segment needs this many calibration rows, else the factors of all rows are used
MIN_REPORT_ROWS = 30  # smaller groups are not reported
TOLERANCE = 3.0  # coverage within this many points of the level counts as on target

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

# Segment = type group; plots are also split by commercial wording (as in the baseline)
plot_segment = "plot_c" + data["is_commercial"].astype(int).astype(str)
data["segment"] = data["type_group"].where(data["type_group"] != "plot", plot_segment)

# ---------- 2. Coverage by family, method and level ----------
config_families = {}
for family in FAMILIES:
    part = data[data["model_family"] == family].reset_index(drop=True)
    actual = part["price_pkr"].to_numpy(dtype=float)
    predicted = part["predicted_price_pkr"].to_numpy(dtype=float)
    errors = log_errors(actual, predicted)
    fold_ids = part["unseen_fold"].to_numpy()
    segments = part["segment"].to_numpy(dtype=object)
    everyone = np.full(len(part), "all", dtype=object)
    check_values = part["price_check"].to_numpy()
    subsets = {
        "all": np.ones(len(part), dtype=bool),
        "checked": check_values == "ok",
        "not_checked": check_values == "not_checked",
    }
    # Predicted price level: three equal-size groups, to see whether wide errors sit at one level
    terciles = np.asarray(pd.qcut(predicted, 3, labels=["low", "mid", "high"]), dtype=object)

    for level in LEVELS:
        for method, groups in [("family", everyone), ("segment", segments)]:
            low, high = cross_fold_factors(errors, groups, fold_ids, level, MIN_GROUP_ROWS)
            lower, upper = apply_factors(predicted, low, high)
            if not (np.isfinite(lower).all() and np.isfinite(upper).all() and (lower < upper).all()):
                problems.append(family + " " + method + ": interval bounds are not finite or not ordered")
            values = (actual, predicted, lower, upper)
            for name, mask in subsets.items():
                add_record(family, method, level, "subset", name, mask, values)
            for name in np.unique(segments):
                add_record(family, method, level, "segment", str(name), segments == name, values)
            for name in ["low", "mid", "high"]:
                add_record(family, method, level, "price_tercile", name, terciles == name, values)

    # Final factors for the app: all out-of-fold errors, by segment
    family_config = {}
    for level in LEVELS:
        factors = group_factors(errors, segments, level, MIN_GROUP_ROWS)
        for name, (low_value, high_value, count) in factors.items():
            family_config.setdefault(name, {})[str(percent_level(level))] = {
                "low_factor": float(round_half_up(np.exp(low_value), 4)),
                "high_factor": float(round_half_up(np.exp(high_value), 4)),
                "rows": count,
            }
    config_families[family] = family_config

table = pd.DataFrame(records)

# ---------- 3. Short summary ----------
say("=== INTERVAL SUMMARY | random forest, unseen areas, factors from the other folds only ===")
say("rows joined " + num(len(data)) + " | families " + str(len(FAMILIES)) + " | levels " + str(LEVELS))
say("")
say("SECTION 1 | segment factors: share of actual prices inside the interval (target = level)")
off_target = 0
for family in FAMILIES:
    for level in [percent_level(x) for x in LEVELS]:
        cells = []
        for name in ["all", "checked", "not_checked"]:
            row = pick(table, family, "segment", level, "subset", name)
            if row is None:
                cells.append(name + " n/a")
            else:
                cells.append(name + " " + format_half_up(row["coverage_percent"], 1) + " (n " + num(row["rows"]) + ")")
        main = pick(table, family, "segment", level, "subset", "all")
        verdict = "on target"
        if main is None or abs(main["coverage_percent"] - level) > TOLERANCE:
            verdict = "OFF TARGET"
            off_target += 1
        factor = config_families[family][ALL_GROUPS][str(level)]
        say(family + " " + str(level) + " % | " + " | ".join(cells) + " | " + verdict)
        say("    factors of all rows: x" + format_half_up(factor["low_factor"], 2) + " to x"
            + format_half_up(factor["high_factor"], 2) + " of the prediction | median width "
            + format_half_up(main["median_width_percent"], 0) + " % of the prediction")

say("")
say("SECTION 2 | worst segment (80 % level, segments with 100+ rows): family factors vs segment factors")
for family in FAMILIES:
    parts = []
    for method in ["family", "segment"]:
        found = table[
            (table["family"] == family) & (table["method"] == method) & (table["level_percent"] == 80)
            & (table["group_type"] == "segment") & (table["rows"] >= MIN_GROUP_ROWS)
        ]
        if len(found) == 0:
            continue
        worst = found.loc[(found["coverage_percent"] - 80).abs().idxmax()]
        parts.append(method + ": " + worst["group"] + " " + format_half_up(worst["coverage_percent"], 1) + " %")
    say(family + " | " + " | ".join(parts))

say("")
say("SECTION 3 | segment factors, 80 % level: coverage by predicted price level")
for family in FAMILIES:
    parts = []
    for name in ["low", "mid", "high"]:
        row = pick(table, family, "segment", 80, "price_tercile", name)
        parts.append(name + " " + ("n/a" if row is None else format_half_up(row["coverage_percent"], 1)))
    say(family + " | " + " | ".join(parts))

say("")
say("SECTION 4 | segment factors, 80 % level: coverage by segment (rows)")
for family in FAMILIES:
    parts = []
    found = table[
        (table["family"] == family) & (table["method"] == "segment") & (table["level_percent"] == 80)
        & (table["group_type"] == "segment")
    ]
    for _, row in found.iterrows():
        parts.append(row["group"] + " " + format_half_up(row["coverage_percent"], 1) + " (" + num(row["rows"]) + ")")
    say(family + " | " + " | ".join(parts))

say("")
say("lines off target (more than " + format_half_up(TOLERANCE, 0) + " points from the level): " + str(off_target))
for item in problems:
    say("PROBLEM: " + item)

# ---------- 4. Save ----------
if not problems:
    os.makedirs("reports", exist_ok=True)
    os.makedirs("models", exist_ok=True)
    saved = round_columns(table, {"coverage_percent": 1, "median_width_percent": 1})
    saved.to_csv(COVERAGE_FILE, index=False)
    config = {
        "model": "random_forest",
        "scheme": "unseen (errors measured on areas the model did not see)",
        "usage": "interval = prediction * low_factor to prediction * high_factor; use the segment entry, or _all when the segment is missing",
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
