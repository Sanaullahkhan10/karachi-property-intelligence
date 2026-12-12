# Check how far the model numbers can be trusted: error by property type and the effect of
# repeated listings. Run it from the project folder: python src\audit_model_checks.py

from pathlib import Path

import pandas as pd

from format_utils import format_half_up

METRICS_FILE = "reports/model_metrics.csv"
OOF_FILE = "data/interim/model_oof.csv"
FEATURE_FILE = "data/interim/features_2026.csv"
STAGE4_FILE = "data/interim/karachi_2026_stage4.csv"
REPORT_FILE = ".notes/model_checks.txt"
MODELS = ["baseline", "hist_gradient_boosting", "random_forest"]
FAMILIES = ["sale_home", "rent_home", "sale_plot"]
SCHEMES = ["seen", "unseen"]


def show(value):
    # One decimal, or a dash when there is no number.
    if pd.isnull(value):
        return "-"
    return format_half_up(value, 1)


def error_by_type(lines):
    # Median APE by property type, from the saved metrics (all rows of that type).
    metrics = pd.read_csv(METRICS_FILE)
    typed = metrics[metrics["subset"].str.startswith("type_")]
    lines.append("PART A: median APE percent by property type (all rows of the type)")
    lines.append("family     scheme  type      rows   base   hgb    forest")
    for scheme in SCHEMES:
        for family in ["sale_home", "rent_home"]:
            part = typed[(typed["family"] == family) & (typed["scheme"] == scheme)]
            for subset in sorted(part["subset"].unique()):
                one_type = part[part["subset"] == subset]
                text = family.ljust(11) + scheme.ljust(8)
                text = text + subset.replace("type_", "").ljust(10)
                base_rows = one_type[one_type["model"] == "baseline"]["rows"]
                text = text + str(int(base_rows.iloc[0])).ljust(7)
                for model in MODELS:
                    value = one_type[one_type["model"] == model]["median_ape_percent"]
                    text = text + show(value.iloc[0]).ljust(7)
                lines.append(text)


def find_duplicate_flags():
    # Columns of the stage 4 file with dup in the name that only hold 0 and 1.
    header = pd.read_csv(STAGE4_FILE, nrows=0).columns
    names = [name for name in header if "dup" in name.lower()]
    if len(names) == 0:
        return {}, names
    stage4 = pd.read_csv(STAGE4_FILE, usecols=["row_id"] + names)
    usable = {}
    for name in names:
        values = set(stage4[name].dropna().unique().tolist())
        if values.issubset({0, 1}):
            usable[name] = stage4[["row_id", name]]
    return usable, names


def duplicate_effect(lines):
    # Compare the error of flagged rows (1) and other rows (0) on checked rows.
    flags, names = find_duplicate_flags()
    lines.append("")
    lines.append("PART B: median APE percent, rows that repeat an earlier key (1) vs others (0)")
    if len(flags) == 0:
        lines.append("No usable 0/1 duplicate column. Columns with dup in the name: " + str(names))
        return
    flag_name = next(iter(flags.keys()))
    lines.append("flag column: " + flag_name + " (all candidates: " + str(names) + ")")

    oof = pd.read_csv(OOF_FILE)
    features = pd.read_csv(FEATURE_FILE, usecols=["row_id", "price_pkr", "price_check"])
    merged = oof.merge(features, on="row_id").merge(flags[flag_name], on="row_id", how="left")
    lines.append("rows without a flag after the join: " + str(int(merged[flag_name].isnull().sum())))
    merged = merged[merged["price_check"] == "ok"].copy()
    gap = (merged["predicted_price_pkr"] - merged["price_pkr"]).abs()
    merged["ape"] = gap / merged["price_pkr"] * 100

    lines.append("family     scheme  model                   rows0  rows1  medAPE0  medAPE1")
    for family in FAMILIES:
        for scheme in SCHEMES:
            for model in ["hist_gradient_boosting", "random_forest"]:
                part = merged[(merged["model_family"] == family) & (merged["scheme"] == scheme)
                              & (merged["model"] == model)]
                zero = part[part[flag_name] == 0]["ape"]
                one = part[part[flag_name] == 1]["ape"]
                text = family.ljust(11) + scheme.ljust(8) + model.ljust(24)
                text = text + str(len(zero)).ljust(7) + str(len(one)).ljust(7)
                text = text + show(zero.median()).ljust(9) + show(one.median())
                lines.append(text)
    lines.append("If flagged rows (1) have a clearly lower error under seen but not under unseen,")
    lines.append("repeated listings make the seen scores too good.")


def main():
    lines = []
    error_by_type(lines)
    duplicate_effect(lines)
    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
