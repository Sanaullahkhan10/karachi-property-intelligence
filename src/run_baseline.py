# Run the baseline with the fixed cross validation folds and write a short report.
# Run it from the project folder: python src\run_baseline.py

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from baseline_utils import (
    fit_baseline,
    levels_for_family,
    make_area_key,
    predict_price_per_sq_yd,
)
from cv_utils import assign_folds, error_metrics
from format_utils import format_half_up, round_half_up

FEATURE_FILE = "data/interim/features_2026.csv"
FOLD_FILE = "data/interim/cv_folds.csv"
OOF_FILE = "data/interim/baseline_oof.csv"
METRICS_FILE = "reports/baseline_metrics.csv"
REPORT_FILE = ".notes/baseline_report.txt"
FAMILIES = ["sale_home", "rent_home", "sale_plot"]
SCHEMES = ["seen", "unseen"]
LEVEL_COUNT = 4


def check_format_helpers():
    # Stop early with a clear message if the display helpers are not what this script expects.
    try:
        rounded_ok = abs(round_half_up(0.125, 2) - 0.13) < 1e-9
        text_ok = format_half_up(2.5, 0) == "3"
        ok = rounded_ok and text_ok
    except (TypeError, ValueError):
        ok = False
    if not ok:
        print("format_utils does not match the expected helpers. Its functions are:")
        for line in Path("src/format_utils.py").read_text(encoding="utf-8").splitlines():
            if line.startswith("def "):
                print("  " + line)
        sys.exit(1)


def load_features():
    # Read the feature table and stop if it does not look as expected.
    frame = pd.read_csv(FEATURE_FILE)
    needed = [
        "row_id", "model_family", "area", "area_quality", "price_check", "price_pkr",
        "log_area_sq_yd", "type_group", "is_commercial",
    ]
    missing = [name for name in needed if name not in frame.columns]
    if missing:
        raise ValueError("columns missing in the feature table: " + str(missing))
    for name in ["row_id", "model_family", "area", "area_quality", "price_check", "price_pkr",
                 "log_area_sq_yd"]:
        if frame[name].isnull().any():
            raise ValueError("missing values in " + name)
    if frame["row_id"].duplicated().any():
        raise ValueError("row_id is not unique")
    if sorted(frame["model_family"].unique()) != sorted(FAMILIES):
        raise ValueError("unexpected model families")
    if (frame["price_pkr"] <= 0).any():
        raise ValueError("price must be positive")
    homes = frame[frame["model_family"] != "sale_plot"]
    if homes["type_group"].isnull().any():
        raise ValueError("home rows without a type group")

    frame["area_sq_yd"] = np.exp(frame["log_area_sq_yd"])
    frame["price_per_sq_yd"] = frame["price_pkr"] / frame["area_sq_yd"]
    frame["area_key"] = make_area_key(frame["area"], frame["area_quality"])

    if (frame["area_quality"] == "ok").mean() < 0.8:
        raise ValueError("area_quality has too few ok values, check its labels")
    plot_area = frame.loc[frame["model_family"] == "sale_plot", "area_sq_yd"].median()
    if not 100 < plot_area < 500:
        raise ValueError("log_area_sq_yd does not look like a natural log of sq yd")
    return frame


def run_scheme(frame, family, fold_numbers):
    # Out-of-fold predictions: each row is predicted by a baseline fitted on the other folds.
    part = frame[frame["model_family"] == family]
    levels = levels_for_family(family)
    predicted = pd.Series(np.nan, index=part.index)
    level_used = pd.Series(-1, index=part.index)
    folds = fold_numbers.loc[part.index]
    for fold_number in sorted(folds.unique()):
        test_rows = part[folds == fold_number]
        train_rows = part[folds != fold_number]
        tables = fit_baseline(train_rows, levels)
        per_sq_yd, used = predict_price_per_sq_yd(tables, levels, test_rows)
        predicted.loc[test_rows.index] = per_sq_yd * test_rows["area_sq_yd"].to_numpy()
        level_used.loc[test_rows.index] = used
    return predicted, level_used


def build_subsets(part, family):
    # Groups of rows that are reported separately.
    subsets = {
        "all": pd.Series(True, index=part.index),
        "checked": part["price_check"] == "ok",
        "not_checked": part["price_check"] != "ok",
    }
    if family != "sale_plot":
        subsets["without_other"] = part["type_group"] != "other"
        for type_name in sorted(part["type_group"].unique()):
            subsets["type_" + str(type_name)] = part["type_group"] == type_name
    return subsets


def pad(value, width):
    # Left align a value in a fixed width column.
    return str(value).ljust(width)


def main():
    check_format_helpers()
    frame = load_features()

    seen_fold, unseen_fold = assign_folds(frame)
    fold_series = {
        "seen": pd.Series(seen_fold, index=frame.index),
        "unseen": pd.Series(unseen_fold, index=frame.index),
    }
    fold_table = pd.DataFrame({
        "row_id": frame["row_id"],
        "model_family": frame["model_family"],
        "seen_fold": seen_fold,
        "unseen_fold": unseen_fold,
    })
    fold_table.to_csv(FOLD_FILE, index=False)

    metric_rows = []
    oof_parts = []
    level_lines = []
    for family in FAMILIES:
        part = frame[frame["model_family"] == family]
        subsets = build_subsets(part, family)
        for scheme in SCHEMES:
            predicted, level_used = run_scheme(frame, family, fold_series[scheme])
            for subset_name, mask in subsets.items():
                metrics = error_metrics(part.loc[mask, "price_pkr"], predicted[mask])
                if metrics is None:
                    continue
                row = {"family": family, "scheme": scheme, "subset": subset_name}
                row.update(metrics)
                metric_rows.append(row)
            oof_parts.append(pd.DataFrame({
                "row_id": part["row_id"],
                "model_family": family,
                "scheme": scheme,
                "predicted_price_pkr": predicted,
                "level_used": level_used,
            }))
            shares = []
            for level_number in range(LEVEL_COUNT):
                share = float((level_used == level_number).mean() * 100)
                shares.append("L" + str(level_number) + " " + format_half_up(share, 0))
            level_lines.append(pad(family, 11) + pad(scheme, 8) + "   ".join(shares))

    # Save the files: folds and predictions stay in data/interim (git ignored).
    pd.concat(oof_parts).to_csv(OOF_FILE, index=False)
    rounded_rows = []
    for row in metric_rows:
        rounded = dict(row)
        rounded["mae_pkr"] = round_half_up(row["mae_pkr"], 0)
        for name in ["mape_percent", "median_ape_percent", "within_20_percent"]:
            rounded[name] = round_half_up(row[name], 2)
        rounded_rows.append(rounded)
    pd.DataFrame(rounded_rows).to_csv(METRICS_FILE, index=False)

    lines = ["BASELINE: median price per sq yd by area and type, out-of-fold predictions"]
    lines.append("rows: " + format(len(frame), ",") + " | price_check: "
                 + str(frame["price_check"].value_counts().to_dict()))
    lines.append("")
    lines.append(pad("family", 11) + pad("scheme", 8) + pad("subset", 14) + pad("rows", 7)
                 + pad("MAE kPKR", 10) + pad("MAPE%", 8) + pad("medAPE%", 9) + "within20%")
    for row in metric_rows:
        lines.append(
            pad(row["family"], 11) + pad(row["scheme"], 8) + pad(row["subset"], 14)
            + pad(row["rows"], 7) + pad(format_half_up(row["mae_pkr"] / 1000, 0), 10)
            + pad(format_half_up(row["mape_percent"], 1), 8)
            + pad(format_half_up(row["median_ape_percent"], 1), 9)
            + format_half_up(row["within_20_percent"], 1)
        )
    lines.append("")
    lines.append("Share of test rows by fallback level in percent (L0 area and type, L1 area,")
    lines.append("L2 type, L3 whole family):")
    lines.extend(level_lines)
    lines.append("")
    lines.append("seen = random 5-fold; unseen = whole areas held out (GroupKFold by area).")
    lines.append("Seen scores can look too good: repeated listings may sit in train and test.")
    lines.append("Saved: " + FOLD_FILE + ", " + OOF_FILE + ", " + METRICS_FILE)

    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
