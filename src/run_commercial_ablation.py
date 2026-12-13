"""Step 5.9f: ablation test for the commercial_title feature in the home models.

The same random forest and the same unseen area folds are run twice: once with every feature
and once without commercial_title. The decision rule was set before the run. Only aggregate
numbers are written to reports/; row level predictions stay in data/interim (git ignored).
"""

import time
from pathlib import Path

import pandas as pd

import run_models
from ablation_utils import FEATURE, MIN_FOLD_WINS, MIN_LOSS_POINTS, ablation_verdict
from format_utils import format_half_up, round_half_up
from pooled_utils import fold_wins, median_ape
from run_pooled_vs_type import FOLD_COLUMN, MAX_GAP, MODEL_NAME, score_models

FAMILIES = ["sale_home", "rent_home"]
RESULT_FILE = "reports/commercial_ablation.csv"
OOF_FILE = "data/interim/ablation_oof.csv"
REPORT_FILE = ".notes/commercial_ablation_report.txt"


def compare_with_saved(part, family, full, subsets, reference):
    # The refitted full model is the fair baseline (it uses the current feature list).
    # It should match the saved forest in reports/model_metrics.csv; a gap is only a note.
    mask = subsets["checked"]
    mine = median_ape(part.loc[mask, "price_pkr"], full[mask])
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
        return (
            "NOTE | " + family + ": refit differs from model_metrics.csv by "
            + format_half_up(gap, 2) + " points (saved forest may use an older feature list); "
            + "the refit is the baseline"
        )
    return "PASS | " + family + ": refit matches model_metrics.csv"


def summary_lines(family, part, subsets, predictions, lookup):
    # Short text: the decision rule on checked rows first, then every subset.
    checked = subsets["checked"]
    reduced_wins, full_wins, total = fold_wins(
        part.loc[checked, "price_pkr"],
        predictions["with_feature"][checked],
        predictions["without_feature"][checked],
        part.loc[checked, FOLD_COLUMN],
    )
    full_error = lookup[("with_feature", "checked")]
    reduced_error = lookup[("without_feature", "checked")]
    loss = reduced_error - full_error
    decision = ablation_verdict(full_error, reduced_error, full_wins)
    flagged = int((part[FEATURE] == 1).sum())
    lines = [
        "=== " + family + " (unseen areas, median APE in percent) ===",
        FEATURE + " = 1 on " + format_half_up(flagged, 0, thousands=True)
        + " of " + format_half_up(len(part), 0, thousands=True) + " rows",
        "checked rows: " + format_half_up(int(checked.sum()), 0, thousands=True)
        + " | with feature " + format_half_up(full_error, 2)
        + " | without " + format_half_up(reduced_error, 2)
        + " | loss when removed " + format_half_up(loss, 2) + " points",
        "folds won: with feature " + str(full_wins) + ", without " + str(reduced_wins)
        + " of " + str(total) + " | VERDICT: " + decision,
        "subset | rows | with feature | without | loss when removed",
    ]
    for subset_name, mask in subsets.items():
        if ("with_feature", subset_name) not in lookup:
            continue
        with_value = lookup[("with_feature", subset_name)]
        without_value = lookup[("without_feature", subset_name)]
        lines.append(
            subset_name + " | " + format_half_up(int(mask.sum()), 0, thousands=True)
            + " | " + format_half_up(with_value, 2)
            + " | " + format_half_up(without_value, 2)
            + " | " + format_half_up(without_value - with_value, 2)
        )
    return lines, decision


def main():
    run_models.check_sklearn_version()
    frame, config, _ = run_models.load_inputs()
    reference = pd.read_csv(run_models.METRICS_FILE)

    result_rows = []
    oof_parts = []
    report = [
        "Decision rule (set before the run): " + FEATURE + " stays only if removing it adds at "
        + "least " + str(MIN_LOSS_POINTS) + " points to the checked unseen median APE and the "
        + "model with the feature wins at least " + str(MIN_FOLD_WINS) + " folds. "
        + "Otherwise it is dropped. Same folds and forest settings for both runs.",
        "",
    ]
    notes = []
    decisions = {}
    for family in FAMILIES:
        started = time.time()
        part = frame[frame["model_family"] == family].reset_index(drop=True)
        subsets = run_models.build_subsets(part, family)
        names = config["features"][family]
        if FEATURE not in names:
            raise ValueError(FEATURE + " is not a feature of " + family)
        reduced_names = [name for name in names if name != FEATURE]

        # Both runs use the same rows, the same folds and the same forest settings.
        full = run_models.predict_out_of_fold(
            part, run_models.build_matrix(part, names), FOLD_COLUMN, MODEL_NAME
        )
        reduced = run_models.predict_out_of_fold(
            part, run_models.build_matrix(part, reduced_names), FOLD_COLUMN, MODEL_NAME
        )
        notes.append(compare_with_saved(part, family, full, subsets, reference))

        predictions = {"with_feature": full, "without_feature": reduced}
        rows, lookup = score_models(family, part, subsets, predictions)
        result_rows.extend(rows)
        lines, decisions[family] = summary_lines(family, part, subsets, predictions, lookup)
        report.extend(lines)
        report.append("")
        oof_parts.append(pd.DataFrame({
            "row_id": part["row_id"],
            "model_family": family,
            "with_feature": full,
            "without_feature": reduced,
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

    report.extend(notes)
    report.append("VERDICTS | " + " | ".join(f + ": " + d for f, d in decisions.items()))
    Path(REPORT_FILE).write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()