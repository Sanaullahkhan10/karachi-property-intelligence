"""Direction tables for the final forests (step 5.6d).

Refits the final forest of each family the same way as src/run_shap.py, explains the same fixed
sample of rows and saves the average push on the price for each feature band.
Output: reports/shap_direction.csv (aggregates only) and .notes/shap_direction_report.txt
(git-ignored). Nothing is saved unless the SHAP importance shares match
reports/shap_importance.csv, so the direction tables rest on the reviewed importance run.
"""
import json
import sys
import time
from pathlib import Path

import pandas as pd

from direction_utils import SKIP_FEATURES, direction_problems, direction_table
from format_utils import format_half_up, round_columns
from model_utils import (
    CATEGORY_COLUMNS,
    SEED,
    build_matrix,
    check_sklearn_version,
    make_models,
)
from shap_utils import (
    additivity_gaps,
    explain_rows,
    importance_table,
    merge_shap_columns,
    pick_row_order,
)

ROOT = Path(__file__).resolve().parent.parent
FEATURE_FILE = ROOT / "data" / "interim" / "features_2026.csv"
CONFIG_FILE = ROOT / "models" / "feature_config.json"
IMPORTANCE_FILE = ROOT / "reports" / "shap_importance.csv"
OUTPUT_FILE = ROOT / "reports" / "shap_direction.csv"
REPORT_FILE = ROOT / ".notes" / "shap_direction_report.txt"

FAMILIES = ["sale_home", "rent_home", "sale_plot"]
SAMPLE_ROWS = 1500        # the same fixed sample as step 5.6c
GAP_LIMIT = 1e-3          # allowed additivity gap in log price units
SHARE_TOLERANCE = 0.05    # allowed gap in an importance share (percentage points)
SHOWN_FEATURES = 5        # features per family printed on the screen
HIDDEN_WARNING = 90       # warn when fewer percent of a feature's rows stay in the table
OUTPUT_DIGITS = {"mean_push_percent": 1, "feature_rows_shown_percent": 1}


def shown_name(name):
    """Return the feature name as it appears in the direction table."""
    if name.startswith("log_"):
        return name[len("log_"):]
    return name


def explain_sample(frame, config, family):
    """Fit the final forest of one family and explain the fixed sample of its rows."""
    started = time.time()
    part = frame[frame["model_family"] == family].reset_index(drop=True)
    names = config["features"][family]
    missing = [name for name in names if name not in part.columns]
    if missing:
        raise ValueError("features missing in the table: " + str(missing))
    matrix = build_matrix(part, names)

    # Final forest on all rows of the family (same settings as step 5.6c)
    model = make_models()["random_forest"]
    model.fit(matrix, part["log_price"])

    # The same fixed random sample of rows
    sample_size = min(SAMPLE_ROWS, len(part))
    order = pick_row_order(len(part), SEED)[:sample_size]
    rows = matrix.iloc[order]
    values, expected = explain_rows(model, rows)
    gaps = additivity_gaps(values, expected, model.predict(rows))
    merged = merge_shap_columns(values, matrix.columns, CATEGORY_COLUMNS)

    # Original feature values of the same rows (needed to build the bands)
    sample_features = part[names].iloc[order].reset_index(drop=True)
    area_in_matrix = rows["log_area_sq_yd"].to_numpy()
    area_in_features = sample_features["log_area_sq_yd"].to_numpy()
    return {
        "family": family,
        "names": names,
        "rows_in_family": len(part),
        "sample_size": sample_size,
        "merged": merged,
        "features": sample_features,
        "importance": importance_table(merged, family),
        "max_gap": float(gaps.max()),
        "rows_over_limit": int((gaps > GAP_LIMIT).sum()),
        "same_rows": bool((area_in_matrix == area_in_features).all()),
        "seconds": time.time() - started,
    }


def ranked_features(importance, direction):
    """Features of the direction table, most important first (by the SHAP rank)."""
    present = set(direction["feature"])
    ordered = importance.sort_values("rank")["feature"]
    return [shown_name(name) for name in ordered if shown_name(name) in present]


def feature_line(direction, feature):
    """One line for a feature: its bands with the average push of each band."""
    part = direction[direction["feature"] == feature].sort_values("band_order")
    pieces = []
    for row in part.to_dict("records"):
        push = format_half_up(row["mean_push_percent"], 0)
        if not push.startswith("-"):
            push = "+" + push
        pieces.append(str(row["band"]) + " " + push + "%")
    return "  " + feature + ": " + " | ".join(pieces)


def main():
    check_sklearn_version()
    frame = pd.read_csv(FEATURE_FILE)
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    saved_importance = pd.read_csv(IMPORTANCE_FILE)

    tables = []
    checks = []
    warnings = []
    screen = ["average push of each band on the price, in percent (shares from step 5.6c)"]
    full = list(screen)
    for family in FAMILIES:
        print("explaining " + family + " ...", flush=True)
        result = explain_sample(frame, config, family)
        print("  done in " + format_half_up(result["seconds"], 0) + " seconds", flush=True)
        direction = direction_table(result["merged"], result["features"], family)
        tables.append(direction)

        # Checks: the sample, the SHAP additivity and the link to the reviewed importance run
        saved = saved_importance[saved_importance["family"] == family]
        saved = saved.set_index("feature")["share_percent"]
        fresh = result["importance"].set_index("feature")["share_percent"]
        gap = 99.0
        if set(saved.index) == set(fresh.index):
            gap = float((fresh.reindex(saved.index) - saved).abs().max())
        gap_text = format_half_up(result["max_gap"], 6)
        problems = direction_problems(direction)
        checks.append((family + ": explained rows are the rows used for the bands",
                       result["same_rows"]))
        checks.append((family + ": additivity gap at most " + str(GAP_LIMIT)
                       + " on every row (max " + gap_text + ")",
                       result["rows_over_limit"] == 0))
        checks.append((family + ": importance shares match shap_importance.csv (largest gap "
                       + format_half_up(gap, 3) + " points)", gap <= SHARE_TOLERANCE))
        checks.append((family + ": direction table has no problems"
                       + ("" if not problems else " (" + "; ".join(problems) + ")"),
                       len(problems) == 0))

        # Warnings: features without a shown band, features with many hidden rows
        present = set(direction["feature"])
        absent = [shown_name(name) for name in result["names"]
                  if name not in SKIP_FEATURES and shown_name(name) not in present]
        if absent:
            warnings.append(family + ": no band with enough rows for " + ", ".join(absent))
        shown_share = direction.groupby("feature")["feature_rows_shown_percent"].first()
        hidden = [name for name, value in shown_share.items() if value < HIDDEN_WARNING]
        if hidden:
            warnings.append(family + ": more than " + str(100 - HIDDEN_WARNING)
                            + " pct of rows hidden (bands under 30 rows) for " + ", ".join(hidden))

        # Report lines: all features in the full report, the top ones on the screen
        header = (family + ": " + str(result["sample_size"]) + " of "
                  + str(result["rows_in_family"]) + " rows explained")
        full.append(header)
        screen.append(header)
        for number, feature in enumerate(ranked_features(result["importance"], direction)):
            line = feature_line(direction, feature)
            full.append(line)
            if number < SHOWN_FEATURES:
                screen.append(line)
        full.append("")

    failed = 0
    check_lines = [""]
    for name, ok in checks:
        check_lines.append(("PASS | " if ok else "FAIL | ") + name)
        if not ok:
            failed += 1
    for text in warnings:
        check_lines.append("WARN | " + text)
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text("\n".join(full + check_lines), encoding="utf-8")
    print("\n".join(screen + check_lines))
    if failed:
        sys.exit("STOP: " + str(failed) + " check(s) failed, shap_direction.csv not written")

    # Save the band level table (no listing rows)
    output = pd.concat(tables, ignore_index=True)
    round_columns(output, OUTPUT_DIGITS).to_csv(OUTPUT_FILE, index=False)
    print("saved: reports/shap_direction.csv (" + str(len(output)) + " rows)")
    print("saved: .notes/shap_direction_report.txt")


if __name__ == "__main__":
    main()
