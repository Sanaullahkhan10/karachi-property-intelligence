# Train a Ridge linear comparison model on the fixed cross-validation folds.
# Run it from the project folder: python src\run_linear_model.py

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from cv_utils import error_metrics
from format_utils import format_half_up, round_half_up
from model_utils import SEED, build_matrix
from run_baseline import build_subsets, pad

FEATURE_FILE = "data/interim/features_2026.csv"
CONFIG_FILE = "models/feature_config.json"
FOLD_FILE = "data/interim/cv_folds.csv"
MODEL_METRICS_FILE = "reports/model_metrics.csv"
LINEAR_METRICS_FILE = "reports/linear_metrics.csv"
REPORT_FILE = ".notes/linear_report.txt"
FAMILIES = ["sale_home", "rent_home", "sale_plot"]
SCHEMES = ["seen", "unseen"]
LOG_MIN = -20.0
LOG_MAX = 25.0


def make_linear_pipeline(alpha=10.0):
    # Impute missing numeric values with the training fold median, scale, then fit Ridge.
    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("ridge", Ridge(alpha=alpha, random_state=SEED)),
        ]
    )


def predict_linear_oof(part, matrix, fold_column, alpha=10.0):
    # Predict each row from a Ridge pipeline trained on the other folds only.
    predicted = pd.Series(np.nan, index=part.index)
    for fold_number in sorted(part[fold_column].unique()):
        test_mask = part[fold_column] == fold_number
        pipe = make_linear_pipeline(alpha=alpha)
        pipe.fit(matrix[~test_mask], part.loc[~test_mask, "log_price"])
        log_pred = np.clip(pipe.predict(matrix[test_mask]), LOG_MIN, LOG_MAX)
        predicted.loc[test_mask] = np.exp(log_pred)
    if predicted.isnull().any():
        raise ValueError("some rows have no prediction")
    return predicted


def summarize_family(part, predicted, family, scheme):
    # Compute error metrics on every standard subset using the same rules as model_metrics.csv.
    rows = []
    for subset_name, subset_mask in build_subsets(part, family).items():
        metrics = error_metrics(part.loc[subset_mask, "price_pkr"], predicted.loc[subset_mask])
        rows.append(
            {
                "family": family,
                "scheme": scheme,
                "model": "ridge",
                "subset": subset_name,
                "rows": int(subset_mask.sum()),
                "mae_pkr": round_half_up(metrics["mae_pkr"], 0),
                "mape_percent": round_half_up(metrics["mape_percent"], 2),
                "median_ape_percent": round_half_up(metrics["median_ape_percent"], 2),
                "within_20_percent": round_half_up(metrics["within_20_percent"], 2),
            }
        )
    return rows


def build_report_lines(linear_df):
    # Format a short comparison against baseline and random_forest on unseen checked rows.
    lines = ["LINEAR COMPARISON MODEL (Ridge, alpha=10.0)", ""]
    ref = pd.read_csv(MODEL_METRICS_FILE) if Path(MODEL_METRICS_FILE).exists() else pd.DataFrame()
    lines.append(
        pad("family", 12) + pad("scheme", 8) + pad("ridge_med_ape", 15) + pad("ridge_w20", 12) + "rf_med_ape"
    )
    for family in FAMILIES:
        for scheme in SCHEMES:
            sub = linear_df[
                (linear_df["family"] == family)
                & (linear_df["scheme"] == scheme)
                & (linear_df["subset"] == "checked")
            ]
            if sub.empty:
                continue
            row = sub.iloc[0]
            rf_val = "-"
            if not ref.empty:
                rf_sub = ref[
                    (ref["family"] == family)
                    & (ref["scheme"] == scheme)
                    & (ref["model"] == "random_forest")
                    & (ref["subset"] == "checked")
                ]
                if not rf_sub.empty:
                    rf_val = format_half_up(rf_sub.iloc[0]["median_ape_percent"], 2) + "%"
            lines.append(
                pad(family, 12)
                + pad(scheme, 8)
                + pad(format_half_up(row["median_ape_percent"], 2) + "%", 15)
                + pad(format_half_up(row["within_20_percent"], 2) + "%", 12)
                + rf_val
            )
    return lines


def main():
    frame = pd.read_csv(FEATURE_FILE)
    config = json.loads(Path(CONFIG_FILE).read_text(encoding="utf-8"))
    folds = pd.read_csv(FOLD_FILE)
    frame = frame.merge(folds[["row_id", "seen_fold", "unseen_fold"]], on="row_id", how="left")

    all_rows = []
    for family in FAMILIES:
        part = frame[frame["model_family"] == family].copy()
        matrix = build_matrix(part, config["features"][family])
        for scheme in SCHEMES:
            fold_col = scheme + "_fold"
            predicted = predict_linear_oof(part, matrix, fold_col)
            all_rows.extend(summarize_family(part, predicted, family, scheme))

    out = pd.DataFrame(all_rows)
    Path(LINEAR_METRICS_FILE).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(LINEAR_METRICS_FILE, index=False)

    lines = build_report_lines(out)
    Path(REPORT_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
