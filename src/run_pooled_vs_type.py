"""Step 5.9e: one pooled home model versus one model per property type.

The pooled model is the random forest saved by src/run_models.py. The per type models use the
same features (without type_group), the same forest settings and the same unseen area folds,
so both are scored on the same rows. Only aggregate numbers are written to reports/.
"""

import time
from pathlib import Path

import pandas as pd

import run_models
from format_utils import format_half_up, round_half_up
from pooled_utils import MIN_FOLD_WINS, MIN_GAIN_POINTS, fold_wins, median_ape, verdict

FAMILIES = ["sale_home", "rent_home"]
FOLD_COLUMN = "unseen_fold"
MODEL_NAME = "random_forest"
RESULT_FILE = "reports/pooled_vs_type.csv"
OOF_FILE = "data/interim/pertype_oof.csv"
REPORT_FILE = ".notes/pooled_vs_type_report.txt"
SMALL_TYPE_ROWS = 200
MAX_GAP = 0.011  # model_metrics.csv is rounded to 2 digits


def check_against_reports(part, family, pooled, subsets, reference):
    # The saved pooled predictions must give the number already in reports/model_metrics.csv.
    mask = subsets["checked"]
    mine = median_ape(part.loc[mask, "price_pkr"], pooled[mask])
    saved = reference[
        (reference["family"] == family)
        & (reference["scheme"] == "unseen")
        & (reference["model"] == MODEL_NAME)
        & (reference["subset"] == "checked")
    ]
    if len(saved) != 1:
        raise ValueError("expected one checked row in model_metrics.csv for " + family)
    gap = abs(mine - float(saved["median_ape_percent"].iloc[0]))
    if gap > MAX_GAP:
        raise ValueError("pooled predictions do not match model_metrics.csv for " + family)
    print("PASS | pooled forest matches model_metrics.csv for", family)


def predict_per_type(part, feature_names):
    # One forest per property type. Each type uses only its own rows and the same folds.
    names = [name for name in feature_names if name != "type_group"]
    by_row = {}
    for type_name in sorted(part["type_group"].unique()):
        type_part = part[part["type_group"] == type_name].reset_index(drop=True)
        if type_part[FOLD_COLUMN].nunique() < 2:
            raise ValueError("type " + str(type_name) + " has rows in fewer than 2 folds")
        if len(type_part) < SMALL_TYPE_ROWS:
            print("WARN | small type:", type_name, "has", len(type_part), "rows")
        matrix = run_models.build_matrix(type_part, names)
        predicted = run_models.predict_out_of_fold(type_part, matrix, FOLD_COLUMN, MODEL_NAME)
        for row_id, value in zip(type_part["row_id"], predicted):
            by_row[row_id] = value
    result = part["row_id"].map(by_row)
    if result.isnull().any():
        raise ValueError("some rows have no per type prediction")
    return result


def score_models(family, part, subsets, predictions):
    # Aggregate error numbers for every model and subset, plus a lookup for the summary.
    rows = []
    lookup = {}
    for model_name, predicted in predictions.items():
        for subset_name, mask in subsets.items():
            metrics = run_models.error_metrics(part.loc[mask, "price_pkr"], predicted[mask])
            if metrics is None:
                continue
            row = {"family": family, "model": model_name, "subset": subset_name}
            row.update(metrics)
            rows.append(row)
            lookup[(model_name, subset_name)] = metrics["median_ape_percent"]
    return rows, lookup


def summary_lines(family, part, subsets, predictions, lookup):
    # Short text: the decision rule on checked rows first, then every subset.
    checked = subsets["checked"]
    actual = part.loc[checked, "price_pkr"]
    per_type_wins, pooled_wins, total = fold_wins(
        actual,
        predictions["pooled_forest"][checked],
        predictions["per_type_forest"][checked],
        part.loc[checked, FOLD_COLUMN],
    )
    pooled_error = lookup[("pooled_forest", "checked")]
    type_error = lookup[("per_type_forest", "checked")]
    gain = pooled_error - type_error
    decision = verdict(pooled_error, type_error, per_type_wins, pooled_wins)
    lines = [
        "=== " + family + " (unseen areas, median APE in percent) ===",
        "checked rows: " + format_half_up(int(checked.sum()), 0, thousands=True)
        + " | pooled " + format_half_up(pooled_error, 2)
        + " | per type " + format_half_up(type_error, 2)
        + " | gain of per type " + format_half_up(gain, 2) + " points",
        "folds won: per type " + str(per_type_wins) + ", pooled " + str(pooled_wins)
        + " of " + str(total) + " | VERDICT: " + decision,
        "subset | rows | pooled | per type | gain of per type",
    ]
    for subset_name, mask in subsets.items():
        if ("pooled_forest", subset_name) not in lookup:
            continue
        pooled_value = lookup[("pooled_forest", subset_name)]
        type_value = lookup[("per_type_forest", subset_name)]
        lines.append(
            subset_name + " | " + format_half_up(int(mask.sum()), 0, thousands=True)
            + " | " + format_half_up(pooled_value, 2)
            + " | " + format_half_up(type_value, 2)
            + " | " + format_half_up(pooled_value - type_value, 2)
        )
    return lines


def main():
    run_models.check_sklearn_version()
    frame, config, _ = run_models.load_inputs()
    saved_oof = pd.read_csv(run_models.OOF_FILE)
    saved_oof = saved_oof[(saved_oof["scheme"] == "unseen") & (saved_oof["model"] == MODEL_NAME)]
    reference = pd.read_csv(run_models.METRICS_FILE)

    result_rows = []
    oof_parts = []
    report = [
        "Decision rule (set before the run): per type is adopted only if it gains at least "
        + str(MIN_GAIN_POINTS) + " points on checked rows and wins at least "
        + str(MIN_FOLD_WINS) + " folds. A gain below 0 for per type means pooled is better.",
        "",
    ]
    for family in FAMILIES:
        started = time.time()
        part = frame[frame["model_family"] == family].reset_index(drop=True)
        subsets = run_models.build_subsets(part, family)

        chosen = saved_oof[saved_oof["model_family"] == family]
        pooled = part["row_id"].map(chosen.set_index("row_id")["predicted_price_pkr"])
        if pooled.isnull().any():
            raise ValueError("pooled predictions are missing, run src/run_models.py again")
        check_against_reports(part, family, pooled, subsets, reference)

        per_type = predict_per_type(part, config["features"][family])
        predictions = {"pooled_forest": pooled, "per_type_forest": per_type}
        rows, lookup = score_models(family, part, subsets, predictions)
        result_rows.extend(rows)
        report.extend(summary_lines(family, part, subsets, predictions, lookup))
        report.append("")
        oof_parts.append(pd.DataFrame({
            "row_id": part["row_id"],
            "model_family": family,
            "model": "per_type_forest",
            "predicted_price_pkr": per_type,
        }))
        print(family, "done in", round(time.time() - started), "seconds")

    # Predictions stay in data/interim (git ignored). The reports file has aggregate numbers only.
    pd.concat(oof_parts).to_csv(OOF_FILE, index=False)
    rounded_rows = []
    for row in result_rows:
        rounded = dict(row)
        rounded["mae_pkr"] = round_half_up(row["mae_pkr"], 0)
        for name in ["mape_percent", "median_ape_percent", "within_20_percent"]:
            rounded[name] = round_half_up(row[name], 2)
        rounded_rows.append(rounded)
    pd.DataFrame(rounded_rows).to_csv(RESULT_FILE, index=False)

    Path(REPORT_FILE).write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()