# Train the first real models on the same cross validation folds as the baseline.
# Run it from the project folder: python src\run_models.py

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from cv_utils import error_metrics
from format_utils import format_half_up, round_half_up
from model_utils import build_matrix, check_sklearn_version, make_models
from run_baseline import build_subsets, pad

FEATURE_FILE = "data/interim/features_2026.csv"
CONFIG_FILE = "models/feature_config.json"
FOLD_FILE = "data/interim/cv_folds.csv"
BASELINE_FILE = "data/interim/baseline_oof.csv"
OOF_FILE = "data/interim/model_oof.csv"
METRICS_FILE = "reports/model_metrics.csv"
REPORT_FILE = ".notes/model_report.txt"
FAMILIES = ["sale_home", "rent_home", "sale_plot"]
SCHEMES = ["seen", "unseen"]
MODEL_NAMES = ["baseline"] + list(make_models().keys())


def load_inputs():
    # Read the feature table, the feature lists, the fixed folds and the baseline predictions.
    frame = pd.read_csv(FEATURE_FILE)
    config = json.loads(Path(CONFIG_FILE).read_text(encoding="utf-8"))
    folds = pd.read_csv(FOLD_FILE)
    baseline = pd.read_csv(BASELINE_FILE)

    if frame["row_id"].duplicated().any():
        raise ValueError("row_id is not unique")
    if set(folds["row_id"]) != set(frame["row_id"]):
        raise ValueError("cv_folds.csv does not match the feature table, run src/run_baseline.py again")
    frame = frame.merge(folds[["row_id", "seen_fold", "unseen_fold"]], on="row_id", how="left")
    if frame[["seen_fold", "unseen_fold"]].isnull().any().any():
        raise ValueError("some rows have no fold")
    log_gap = (frame["log_price"] - np.log(frame["price_pkr"])).abs()
    if (log_gap > 1e-6).any():
        raise ValueError("log_price does not match price_pkr")
    return frame, config, baseline


def predict_out_of_fold(part, matrix, fold_column, model_name):
    # Each row is predicted by a model that was trained on the other folds only.
    predicted = pd.Series(np.nan, index=part.index)
    for fold_number in sorted(part[fold_column].unique()):
        test_mask = part[fold_column] == fold_number
        model = make_models()[model_name]
        model.fit(matrix[~test_mask], part.loc[~test_mask, "log_price"])
        predicted.loc[test_mask] = np.exp(model.predict(matrix[test_mask]))
    if predicted.isnull().any():
        raise ValueError("some rows have no prediction")
    return predicted


def build_report(metric_rows):
    # A short comparison table: checked rows are the main numbers.
    lookup = {}
    for row in metric_rows:
        lookup[(row["family"], row["scheme"], row["model"], row["subset"])] = row

    lines = ["MODELS vs BASELINE: out-of-fold results on the same folds, fixed settings (not tuned)"]
    lines.append("Main columns use rows with price_check ok (checked). not_checked rows are apart.")
    lines.append("")
    lines.append(
        pad("family", 11) + pad("scheme", 8) + pad("model", 24) + pad("rows", 7)
        + pad("medAPE%", 9) + pad("MAPE%", 8) + pad("within20%", 11) + pad("vs base", 9)
        + "not_checked medAPE%"
    )
    for family in FAMILIES:
        for scheme in SCHEMES:
            base = lookup[(family, scheme, "baseline", "checked")]
            for model_name in MODEL_NAMES:
                row = lookup[(family, scheme, model_name, "checked")]
                other = lookup[(family, scheme, model_name, "not_checked")]
                if model_name == "baseline":
                    change_text = "-"
                else:
                    change = (1 - row["median_ape_percent"] / base["median_ape_percent"]) * 100
                    change_text = format_half_up(change, 0) + "%"
                lines.append(
                    pad(family, 11) + pad(scheme, 8) + pad(model_name, 24) + pad(row["rows"], 7)
                    + pad(format_half_up(row["median_ape_percent"], 1), 9)
                    + pad(format_half_up(row["mape_percent"], 1), 8)
                    + pad(format_half_up(row["within_20_percent"], 1), 11)
                    + pad(change_text, 9)
                    + format_half_up(other["median_ape_percent"], 1)
                )
    lines.append("")
    lines.append("vs base = how much lower the median APE is than the baseline (higher is better).")
    lines.append("seen = random 5-fold; unseen = whole areas held out. Seen scores can be too good")
    lines.append("because repeated listings may sit in train and test. Unseen is the honest test.")
    lines.append("Full metrics by type: " + METRICS_FILE)
    return lines


def main():
    check_sklearn_version()
    frame, config, baseline = load_inputs()

    metric_rows = []
    oof_parts = []
    for family in FAMILIES:
        started = time.time()
        part = frame[frame["model_family"] == family].reset_index(drop=True)
        feature_names = config["features"][family]
        missing = [name for name in feature_names if name not in part.columns]
        if missing:
            raise ValueError("features missing in the table: " + str(missing))
        matrix = build_matrix(part, feature_names)
        subsets = build_subsets(part, family)

        for scheme in SCHEMES:
            fold_column = scheme + "_fold"
            chosen = baseline[(baseline["model_family"] == family) & (baseline["scheme"] == scheme)]
            baseline_by_row = chosen.set_index("row_id")["predicted_price_pkr"]
            predictions = {"baseline": part["row_id"].map(baseline_by_row)}
            if predictions["baseline"].isnull().any():
                raise ValueError("baseline predictions are missing, run src/run_baseline.py again")
            for model_name in make_models():
                predictions[model_name] = predict_out_of_fold(part, matrix, fold_column, model_name)

            for model_name, predicted in predictions.items():
                for subset_name, mask in subsets.items():
                    metrics = error_metrics(part.loc[mask, "price_pkr"], predicted[mask])
                    if metrics is None:
                        continue
                    row = {
                        "family": family, "scheme": scheme,
                        "model": model_name, "subset": subset_name,
                    }
                    row.update(metrics)
                    metric_rows.append(row)
                oof_parts.append(pd.DataFrame({
                    "row_id": part["row_id"],
                    "model_family": family,
                    "scheme": scheme,
                    "model": model_name,
                    "predicted_price_pkr": predicted,
                }))
        print(family, "done in", round(time.time() - started), "seconds")

    # Predictions stay in data/interim (git ignored). The metrics file has aggregate numbers only.
    pd.concat(oof_parts).to_csv(OOF_FILE, index=False)
    rounded_rows = []
    for row in metric_rows:
        rounded = dict(row)
        rounded["mae_pkr"] = round_half_up(row["mae_pkr"], 0)
        for name in ["mape_percent", "median_ape_percent", "within_20_percent"]:
            rounded[name] = round_half_up(row[name], 2)
        rounded_rows.append(rounded)
    pd.DataFrame(rounded_rows).to_csv(METRICS_FILE, index=False)

    lines = build_report(metric_rows)
    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
