"""Nested tuning of the boosting model on the fixed folds (step 5.4b).

For every family (sale_home, rent_home, sale_plot), scheme (seen, unseen) and outer fold:
choose the boosting settings with inner folds that only see the outer training rows, refit
with the chosen settings and predict the outer test rows once. The outer folds are the same
as for the baseline and the untuned models, so the numbers can be compared directly.
The result of every family and scheme is saved, so an interrupted run continues where it stopped.

Outputs:
  data/interim/tuned_oof.csv   out-of-fold predictions of the tuned model (git-ignored)
  reports/tuned_metrics.csv    metrics of both untuned models and the tuned model, one way
  .notes/tuning_report.txt     the text report that is also printed at the end
  .notes/tuning_choices.csv    the setting chosen in every outer fold
Run it from the project folder: python src/run_tuning.py
"""

import hashlib
import inspect
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from format_utils import format_half_up
from model_utils import build_matrix, make_models
from tune_utils import (
    DEFAULT_PARAMS,
    INNER_SPLITS,
    MAX_ITER,
    N_CANDIDATES,
    SUBSETS,
    describe_settings,
    error_summary,
    make_candidates,
    subset_mask,
    tune_and_predict,
)

FEATURE_FILE = "data/interim/features_2026.csv"
CONFIG_FILE = "models/feature_config.json"
FOLD_FILE = "data/interim/cv_folds.csv"
STAGE4_FILE = "data/interim/karachi_2026_stage4.csv"
OOF_FILE = "data/interim/model_oof.csv"
OLD_METRICS_FILE = "reports/model_metrics.csv"
TUNED_OOF_FILE = "data/interim/tuned_oof.csv"
PARTS_FOLDER = "data/interim/tuning_parts"
METRICS_FILE = "reports/tuned_metrics.csv"
REPORT_FILE = ".notes/tuning_report.txt"
CHOICES_FILE = ".notes/tuning_choices.csv"

FAMILIES = ["sale_home", "rent_home", "sale_plot"]
SCHEMES = ["seen", "unseen"]
OUTER_FOLDS = 5
BASE_MODEL = "hist_gradient_boosting"
UNTUNED_MODELS = ["hist_gradient_boosting", "random_forest"]
TUNED_MODEL = "hist_gradient_boosting_tuned"
MODEL_ORDER = [*UNTUNED_MODELS, TUNED_MODEL]
BANNED_FEATURES = ["price_pkr", "log_price", "price_check", "price_ratio", "ref_median",
                   "price_per_sq_yd"]
BIG_GAP = 1.0        # points of median APE: more than this means our metric code differs
DEFAULT_TOLERANCE = 1e-6   # relative gap allowed between tuned and untuned predictions

progress = {"done": 0, "total": 0, "fresh": 0, "seconds": 0.0}


def show(text=""):
    """Print a line (progress)."""
    print(text, flush=True)


def stop(text):
    """Print the reason and end the script with an error."""
    print("STOP: " + text, flush=True)
    sys.exit(1)


def check_format_rule():
    """Stop early when format_half_up does not work as expected here."""
    checks = [((2.25, 1), "2.3"), ((16.5, 0), "17")]
    for arguments, expected in checks:
        try:
            text = format_half_up(*arguments)
        except (TypeError, ValueError) as error:
            text = "error: " + str(error)
        if text != expected:
            print("signature: " + str(inspect.signature(format_half_up)))
            stop("format_half_up" + str(arguments) + " gave " + repr(text) + ", expected " + repr(expected))


def num(value, digits=1):
    """Round half up for display (the rule of src/format_utils.py)."""
    if pd.isna(value):
        return "n/a"
    return format_half_up(value, digits)


def check_defaults():
    """The default setting in tune_utils must be the setting of the untuned boosting model."""
    params = make_models()[BASE_MODEL].get_params()
    for name, value in DEFAULT_PARAMS.items():
        if params[name] != value:
            stop("default " + name + " is " + str(value) + " here but " + str(params[name])
                 + " in model_utils.py")
    if params["max_iter"] != MAX_ITER or params["early_stopping"] is not False:
        stop("max_iter or early_stopping differs from the untuned model")


def load_inputs():
    """Read the feature table, the feature lists and the fixed folds, with basic checks."""
    frame = pd.read_csv(FEATURE_FILE)
    config = json.loads(Path(CONFIG_FILE).read_text(encoding="utf-8"))
    folds = pd.read_csv(FOLD_FILE)
    stage4 = pd.read_csv(STAGE4_FILE, usecols=["row_id", "dup_key_repeat"])
    if frame["row_id"].duplicated().any():
        stop("row_id is not unique in the feature table")
    if set(folds["row_id"]) != set(frame["row_id"]):
        stop("cv_folds.csv does not match the feature table")
    rows_before = len(frame)
    frame = frame.merge(folds[["row_id", "seen_fold", "unseen_fold"]], on="row_id", how="left")
    frame = frame.merge(stage4, on="row_id", how="left")
    if len(frame) != rows_before:
        stop("a merge changed the number of rows")
    if frame[["seen_fold", "unseen_fold", "dup_key_repeat"]].isnull().any().any():
        stop("some rows have no fold or no repeat flag")
    gap = (frame["log_price"] - np.log(frame["price_pkr"])).abs()
    if (gap > 1e-6).any():
        stop("log_price does not match price_pkr")
    absent_families = [name for name in FAMILIES if name not in set(frame["model_family"])]
    if len(absent_families) > 0:
        stop("families not in the feature table: " + str(absent_families))

    feature_lists = config["features"]
    if not isinstance(feature_lists, dict):
        stop("features in the config is not a dict")
    features = {}
    for family in FAMILIES:
        names = feature_lists.get(family)
        if not isinstance(names, list) or len(names) == 0:
            stop("no feature list for " + family + ", keys found: " + ", ".join(feature_lists))
        banned = [name for name in names if name in BANNED_FEATURES]
        absent = [name for name in names if name not in frame.columns]
        if len(banned) > 0 or len(absent) > 0:
            stop(family + ": banned features " + str(banned) + ", missing columns " + str(absent))
        features[family] = names
    return frame, features


def load_untuned(frame):
    """Out-of-fold predictions of the two untuned models, checked against the feature table."""
    oof = pd.read_csv(OOF_FILE)
    oof = oof[oof["model"].isin(UNTUNED_MODELS)].reset_index(drop=True)
    for family in FAMILIES:
        wanted = set(frame.loc[frame["model_family"] == family, "row_id"])
        for scheme in SCHEMES:
            for model in UNTUNED_MODELS:
                part = oof[
                    (oof["model_family"] == family)
                    & (oof["scheme"] == scheme)
                    & (oof["model"] == model)
                ]
                if len(part) != len(wanted) or set(part["row_id"]) != wanted:
                    stop("model_oof.csv rows differ from the family rows: "
                         + family + " " + scheme + " " + model)
    return oof


def with_prices(predictions, frame):
    """Add the real price, the price check and the repeat flag to the predictions."""
    columns = ["row_id", "price_pkr", "price_check", "dup_key_repeat"]
    data = predictions.merge(frame[columns], on="row_id", how="left")
    if data["price_pkr"].isnull().any():
        stop("some predictions have no row in the feature table")
    return data


def compute_metrics(data, models):
    """One row per family, scheme, model and subset (all numbers computed in the same way)."""
    rows = []
    for family in FAMILIES:
        for scheme in SCHEMES:
            for model in models:
                part = data[
                    (data["model_family"] == family)
                    & (data["scheme"] == scheme)
                    & (data["model"] == model)
                ]
                for subset in SUBSETS:
                    use = part[subset_mask(part, subset)]
                    row = {"family": family, "scheme": scheme, "model": model, "subset": subset}
                    row.update(error_summary(use["price_pkr"], use["predicted_price_pkr"]))
                    rows.append(row)
    return pd.DataFrame(rows)


def check_against_old_metrics(metrics):
    """Our metric code must reproduce the checked numbers of reports/model_metrics.csv."""
    old = pd.read_csv(OLD_METRICS_FILE)
    checked = metrics[metrics["subset"] == "checked"]
    matched = 0
    largest = 0.0
    for row in checked.itertuples():
        same = old[
            (old["family"] == row.family)
            & (old["scheme"] == row.scheme)
            & (old["model"] == row.model)
            & (old["rows"] == row.rows)
        ]
        if len(same) == 0:
            continue
        gap = abs(float(same.iloc[0]["median_ape_percent"]) - row.median_ape_percent)
        largest = max(largest, gap)
        matched += 1
    text = ("untuned numbers recomputed from model_oof.csv: matched " + str(matched) + " of "
            + str(len(checked)) + " rows of reports/model_metrics.csv, largest gap in median APE "
            + num(largest, 2) + " points")
    if matched == 0:
        text = text + " | WARNING: no old row has the same row count, subset names may differ"
    if largest > BIG_GAP:
        stop(text)
    return text


def prepare_family(frame, family, names):
    """Rows of one family, with the feature matrix and the arrays used for tuning."""
    part = frame[frame["model_family"] == family].reset_index(drop=True)
    matrix = build_matrix(part, names)
    arrays = {
        "features": matrix.to_numpy(dtype=float),
        "log_price": part["log_price"].to_numpy(dtype=float),
        "price": part["price_pkr"].to_numpy(dtype=float),
        "checked": (part["price_check"] == "ok").to_numpy(),
        "groups": part["area"].fillna("unknown").to_numpy(),
    }
    return part, arrays


def rare_columns(part, names, family, limit=50):
    """Model columns with very few values: they can be empty inside an inner split."""
    counts = build_matrix(part, names).notna().sum()
    return [family + " " + str(name) + " " + str(int(count))
            for name, count in counts.items() if count < limit]


def take(arrays, positions):
    """The same rows from every array of the training data."""
    return {name: values[positions] for name, values in arrays.items()}


def settings_tag(candidates):
    """Short tag of the tuning settings and helper code: saved parts are reused only if it matches."""
    text = json.dumps(
        {"candidates": candidates, "inner": INNER_SPLITS, "max_iter": MAX_ITER, "folds": OUTER_FOLDS},
        sort_keys=True,
    )
    text = text + Path("src/tune_utils.py").read_text(encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def run_scheme(part, arrays, family, scheme, candidates, parts_folder):
    """Tune and predict every outer fold of one family and scheme, or load the saved result."""
    label = family + " " + scheme
    prediction_file = parts_folder / (family + "_" + scheme + "_predictions.csv")
    choice_file = parts_folder / (family + "_" + scheme + "_choices.csv")
    if prediction_file.exists() and choice_file.exists():
        show(label + ": loaded from an earlier run")
        progress["done"] += OUTER_FOLDS
        return pd.read_csv(prediction_file), pd.read_csv(choice_file)

    fold_column = scheme + "_fold"
    fold_numbers = sorted(part[fold_column].unique())
    if len(fold_numbers) != OUTER_FOLDS:
        stop(label + ": expected " + str(OUTER_FOLDS) + " folds, found " + str(len(fold_numbers)))
    predicted = np.full(len(part), np.nan)
    choices = []
    for fold in fold_numbers:
        fold_started = time.time()
        in_test = (part[fold_column] == fold).to_numpy()
        test_positions = np.flatnonzero(in_test)
        train = take(arrays, np.flatnonzero(~in_test))
        fold_predicted, best, scores = tune_and_predict(
            train, arrays["features"][test_positions], scheme, candidates)
        predicted[test_positions] = fold_predicted
        seconds = time.time() - fold_started
        choices.append({
            "family": family,
            "scheme": scheme,
            "fold": int(fold),
            "best_index": best,
            "settings": json.dumps(candidates[best]),
            "inner_median_ape": scores[best],
            "default_inner_median_ape": scores[0],
            "seconds": round(seconds, 1),
        })
        progress["done"] += 1
        progress["fresh"] += 1
        progress["seconds"] += seconds
        minutes_left = progress["seconds"] / progress["fresh"] * (progress["total"] - progress["done"]) / 60
        show("[" + str(progress["done"]) + "/" + str(progress["total"]) + "] " + label
             + " fold " + str(fold) + " | setting #" + str(best)
             + " | inner medAPE " + num(scores[best]) + " (default " + num(scores[0]) + ")"
             + " | " + num(seconds, 0) + " s | about " + num(minutes_left, 0) + " min left")

    if np.isnan(predicted).any():
        stop(label + ": some rows have no prediction")
    predictions = pd.DataFrame({"row_id": part["row_id"], "predicted_price_pkr": predicted})
    choice_table = pd.DataFrame(choices)
    predictions.to_csv(prediction_file, index=False)
    choice_table.to_csv(choice_file, index=False)
    return predictions, choice_table


def check_default_folds(frame, tuned, untuned, choices):
    """Folds where the default setting won must reproduce the untuned predictions."""
    compared = 0
    worst = 0.0
    for family in FAMILIES:
        for scheme in SCHEMES:
            won = choices[
                (choices["family"] == family)
                & (choices["scheme"] == scheme)
                & (choices["best_index"] == 0)
            ]["fold"]
            if len(won) == 0:
                continue
            ids = frame.loc[
                (frame["model_family"] == family) & frame[scheme + "_fold"].isin(list(won)),
                "row_id",
            ]
            new = tuned[(tuned["model_family"] == family) & (tuned["scheme"] == scheme)]
            old = untuned[
                (untuned["model_family"] == family)
                & (untuned["scheme"] == scheme)
                & (untuned["model"] == BASE_MODEL)
            ]
            new = new.set_index("row_id")["predicted_price_pkr"].loc[ids]
            old = old.set_index("row_id")["predicted_price_pkr"].loc[ids]
            worst = max(worst, float(((new - old).abs() / old).max()))
            compared += len(ids)
    if compared == 0:
        return "default folds check: no fold chose the default setting, nothing to compare"
    text = ("default folds check: " + str(compared) + " rows in folds where the default won, "
            "largest relative gap to the untuned predictions " + format(worst, ".1e"))
    if worst > DEFAULT_TOLERANCE:
        stop(text + " (folds, features or settings differ from run_models.py)")
    return text


def table_line(cells, widths):
    """One report line with fixed column widths."""
    return "  ".join(str(cell).ljust(width) for cell, width in zip(cells, widths))


def metric_row(metrics, family, scheme, model, subset):
    """The one metrics row of a family, scheme, model and subset."""
    found = metrics[
        (metrics["family"] == family)
        & (metrics["scheme"] == scheme)
        & (metrics["model"] == model)
        & (metrics["subset"] == subset)
    ]
    return found.iloc[0]


def build_report(metrics, choices, notes):
    """The text report: checks, comparison table and the settings that were chosen."""
    header = ["family", "scheme", "model", "rows", "medAPE%", "MAPE%", "within20%", "vs hgb",
              "no repeats", "not_checked"]
    widths = [10, 7, 28, 6, 8, 7, 9, 7, 10, 11]
    lines = ["TUNED vs UNTUNED boosting: out-of-fold results on the same outer folds", ""]
    lines.extend(notes)
    lines.extend([
        "",
        "Columns medAPE%, MAPE% and within20% use rows with price_check ok (checked).",
        "no repeats = median APE on checked rows that do not repeat an earlier key.",
        "not_checked = median APE on the other rows. vs hgb = how much lower the median APE is",
        "than the untuned boosting model (higher is better).",
        "",
        table_line(header, widths),
    ])
    for family in FAMILIES:
        for scheme in SCHEMES:
            base = metric_row(metrics, family, scheme, BASE_MODEL, "checked")["median_ape_percent"]
            for model in MODEL_ORDER:
                checked = metric_row(metrics, family, scheme, model, "checked")
                clean = metric_row(metrics, family, scheme, model, "checked_no_repeats")
                other = metric_row(metrics, family, scheme, model, "not_checked")
                versus = "-"
                if model != BASE_MODEL:
                    versus = num((base - checked["median_ape_percent"]) / base * 100, 0) + "%"
                lines.append(table_line([
                    family, scheme, model, int(checked["rows"]),
                    num(checked["median_ape_percent"]), num(checked["mape_percent"]),
                    num(checked["within_20_percent"]), versus,
                    num(clean["median_ape_percent"]), num(other["median_ape_percent"]),
                ], widths))
    lines.extend(["", "Settings chosen by the inner folds (default = the untuned setting):"])
    for family in FAMILIES:
        for scheme in SCHEMES:
            part = choices[(choices["family"] == family) & (choices["scheme"] == scheme)]
            kept = int((part["best_index"] == 0).sum())
            gain = float((part["default_inner_median_ape"] - part["inner_median_ape"]).mean())
            common = json.loads(part["settings"].mode().iloc[0])
            lines.append(family + " " + scheme + ": default kept in " + str(kept) + " of "
                         + str(len(part)) + " folds | mean inner gain " + num(gain, 2)
                         + " points | most common: " + describe_settings(common))
    lines.extend([
        "",
        "Tuning: " + str(N_CANDIDATES) + " settings per outer training set (the default plus 9 from an",
        "81 point grid), " + str(INNER_SPLITS) + " inner folds, chosen by median APE on checked rows.",
        "The outer test fold is used once, after the choice. Read unseen first: seen scores are",
        "too good because repeated listings can sit in train and test.",
        "A small gain can be fold noise. No significance test was run.",
        "Full table: reports/tuned_metrics.csv",
    ])
    return lines


def main():
    started = time.time()
    check_format_rule()
    check_defaults()
    frame, features = load_inputs()
    untuned = load_untuned(frame)
    old_text = check_against_old_metrics(compute_metrics(with_prices(untuned, frame), UNTUNED_MODELS))

    candidates = make_candidates()
    tag = settings_tag(candidates)
    parts_folder = Path(PARTS_FOLDER) / tag
    parts_folder.mkdir(parents=True, exist_ok=True)
    show("settings tag " + tag + " | " + str(len(candidates)) + " settings | "
         + str(INNER_SPLITS) + " inner folds | " + str(MAX_ITER) + " trees")
    progress["total"] = len(FAMILIES) * len(SCHEMES) * OUTER_FOLDS

    tuned_parts = []
    choice_parts = []
    rare = []
    for family in FAMILIES:
        part, arrays = prepare_family(frame, family, features[family])
        rare.extend(rare_columns(part, features[family], family))
        for scheme in SCHEMES:
            predictions, choices = run_scheme(part, arrays, family, scheme, candidates, parts_folder)
            tuned_parts.append(predictions.assign(model_family=family, scheme=scheme, model=TUNED_MODEL))
            choice_parts.append(choices)
    columns = ["row_id", "model_family", "scheme", "model", "predicted_price_pkr"]
    tuned = pd.concat(tuned_parts, ignore_index=True)[columns]
    choices = pd.concat(choice_parts, ignore_index=True)

    default_text = check_default_folds(frame, tuned, untuned, choices)
    metrics = compute_metrics(with_prices(pd.concat([untuned, tuned], ignore_index=True), frame), MODEL_ORDER)
    expected_rows = len(FAMILIES) * len(SCHEMES) * len(MODEL_ORDER) * len(SUBSETS)
    if len(metrics) != expected_rows:
        stop("expected " + str(expected_rows) + " metric rows, got " + str(len(metrics)))
    if (metrics.groupby(["family", "scheme", "subset"])["rows"].nunique() != 1).any():
        stop("the models have different row counts in a subset")
    if metrics[metrics["subset"] == "checked"]["median_ape_percent"].isnull().any():
        stop("a checked subset has no rows")

    Path("reports").mkdir(exist_ok=True)
    tuned.to_csv(TUNED_OOF_FILE, index=False)
    choices.to_csv(CHOICES_FILE, index=False)
    metrics.round(4).to_csv(METRICS_FILE, index=False)

    minutes = num((time.time() - started) / 60, 1)
    rare_text = "columns with under 50 values (family, name, count): " + (", ".join(rare) or "none")
    notes = [old_text, default_text, rare_text, "elapsed: " + minutes + " minutes"]
    lines = build_report(metrics, choices, notes)
    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print()
    print("=== SUMMARY ===")
    for line in lines:
        print(line)
    print("saved: " + METRICS_FILE + ", " + REPORT_FILE + ", " + CHOICES_FILE + ", " + TUNED_OOF_FILE)
    print("PASS tuning run")


if __name__ == "__main__":
    main()