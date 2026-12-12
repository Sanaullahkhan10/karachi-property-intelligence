"""Explain the final random forests with SHAP (step 5.6c).

Why: SHAP shows which features push the predicted price up or down. This script fits the final
forest of each family on all its rows (same features, same matrix and same fixed settings as the
model runs), explains a fixed random sample of rows and saves only feature level numbers.

Checks: for every explained row the pushes plus the base value must equal the model prediction.
If any row is off by more than GAP_LIMIT the script stops and writes no file.
What this shows: how the final model behaves. It does not measure accuracy; accuracy comes from the
cross validation on unseen areas (reports/model_metrics.csv and reports/tuned_metrics.csv).
Output: reports/shap_importance.csv (aggregates only) and .notes/shap_report.txt (git-ignored).
"""

import json
import sys
import time
from pathlib import Path

import pandas as pd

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
    split_half_agreement,
)

ROOT = Path(__file__).resolve().parent.parent
FEATURE_FILE = ROOT / "data" / "interim" / "features_2026.csv"
CONFIG_FILE = ROOT / "models" / "feature_config.json"
OUTPUT_FILE = ROOT / "reports" / "shap_importance.csv"
REPORT_FILE = ROOT / ".notes" / "shap_report.txt"

FAMILIES = ["sale_home", "rent_home", "sale_plot"]
SAMPLE_ROWS = 1500        # rows explained per family (a fixed random sample, seed 42)
GAP_LIMIT = 1e-3          # allowed additivity gap in log price units
MIN_HALF_AGREEMENT = 0.8  # warning level for the rank agreement of the two halves
SHOWN_FEATURES = 6        # features printed per family on the screen
ROUND_DIGITS = {"mean_abs_shap": 4, "share_percent": 2, "typical_effect_percent": 1}


def explain_family(frame, config, family):
    """Fit the final forest of one family and explain a fixed sample of its rows."""
    started = time.time()
    part = frame[frame["model_family"] == family].reset_index(drop=True)
    names = config["features"][family]
    missing = [name for name in names if name not in part.columns]
    if missing:
        raise ValueError("features missing in the table: " + str(missing))
    matrix = build_matrix(part, names)

    # Final forest on all rows of the family
    model = make_models()["random_forest"]
    model.fit(matrix, part["log_price"])

    # Fixed random sample of rows (the matrix is built before, so the columns stay the same)
    sample_size = min(SAMPLE_ROWS, len(part))
    rows = matrix.iloc[pick_row_order(len(part), SEED)[:sample_size]]
    values, expected = explain_rows(model, rows)
    gaps = additivity_gaps(values, expected, model.predict(rows))

    # One column per feature, importance table and the agreement of two halves of the sample
    merged = merge_shap_columns(values, matrix.columns, CATEGORY_COLUMNS)
    half = sample_size // 2
    agreement = split_half_agreement(merged.iloc[:half], merged.iloc[half:2 * half])
    return {
        "family": family,
        "names": names,
        "rows_in_family": len(part),
        "sample_size": sample_size,
        "table": importance_table(merged, family),
        "base_value": expected,
        "mean_log_price": float(part["log_price"].mean()),
        "max_gap": float(gaps.max()),
        "rows_over_limit": int((gaps > GAP_LIMIT).sum()),
        "agreement": agreement,
        "seconds": time.time() - started,
    }


def main():
    check_sklearn_version()
    frame = pd.read_csv(FEATURE_FILE)
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

    results = []
    for family in FAMILIES:
        print("explaining " + family + " ...", flush=True)
        results.append(explain_family(frame, config, family))
        print("  done in " + format_half_up(results[-1]["seconds"], 0) + " seconds", flush=True)

    # Checks: nothing is written when one of them fails
    checks = []
    warnings = []
    for result in results:
        family = result["family"]
        table = result["table"]
        gap_text = format_half_up(result["max_gap"], 6)
        checks.append((
            family + ": additivity gap at most " + str(GAP_LIMIT) + " on every row (max "
            + gap_text + ")",
            result["rows_over_limit"] == 0,
        ))
        checks.append((family + ": all features of the config are in the table",
                       set(table["feature"]) == set(result["names"])))
        checks.append((family + ": shares add up to 100",
                       abs(table["share_percent"].sum() - 100) < 1e-6))
        checks.append((family + ": rows explained equal the sample size",
                       set(table["rows_explained"]) == {result["sample_size"]}))
        if result["agreement"] < MIN_HALF_AGREEMENT:
            warnings.append(
                family + ": the two halves of the sample rank the features differently (agreement "
                + format_half_up(result["agreement"], 2) + ")"
            )

    # Report lines (full tables go to the report file, a short part goes to the screen)
    full = [
        "SHAP REPORT (step 5.6c)",
        "sample: up to " + str(SAMPLE_ROWS) + " rows per family, seed " + str(SEED),
        "numbers are in log price units; typical effect = exp(mean absolute push) - 1",
        "",
    ]
    screen = []
    for result in results:
        head = (
            result["family"] + ": " + str(result["sample_size"]) + " of "
            + str(result["rows_in_family"]) + " rows explained, max additivity gap "
            + format_half_up(result["max_gap"], 6) + ", half agreement "
            + format_half_up(result["agreement"], 2)
        )
        full.append(head)
        full.append(
            "  base value " + format_half_up(result["base_value"], 3) + " vs mean log price "
            + format_half_up(result["mean_log_price"], 3)
        )
        screen.append(head)
        shown = round_columns(result["table"], ROUND_DIGITS)
        for number, row in shown.iterrows():
            share_text = format_half_up(row["share_percent"], 1).rjust(5)
            effect_text = format_half_up(row["typical_effect_percent"], 1).rjust(5)
            line = (
                "  " + str(row["rank"]) + ". " + str(row["feature"]).ljust(24)
                + "share " + share_text + " %  typical effect " + effect_text + " %"
            )
            full.append(line)
            if number < SHOWN_FEATURES:
                screen.append(line)
        full.append("")

    failed = 0
    screen.append("")
    for name, ok in checks:
        screen.append(("PASS | " if ok else "FAIL | ") + name)
        if not ok:
            failed += 1
    for text in warnings:
        screen.append("WARN | " + text)
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text("\n".join(full + screen), encoding="utf-8")
    print("\n".join(screen))
    if failed:
        sys.exit("STOP: " + str(failed) + " check(s) failed, shap_importance.csv not written")

    # Save the feature level table (no listing rows)
    output = pd.concat([result["table"] for result in results], ignore_index=True)
    columns = ["family", "feature", "rank", "mean_abs_shap", "share_percent",
               "typical_effect_percent", "rows_explained"]
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    round_columns(output[columns], ROUND_DIGITS).to_csv(OUTPUT_FILE, index=False)
    print("saved: reports/shap_importance.csv (" + str(len(output)) + " rows)")
    print("saved: .notes/shap_report.txt")


if __name__ == "__main__":
    main()
