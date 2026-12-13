"""Step 6.7: how varied are the recommendations?

Compares the default order with the popularity order on the same budgets. It only
describes the results: no setting is chosen or tuned from these numbers.
Reads only data/processed/area_profiles_2026.csv (aggregates, no listing rows).
Run: python src/run_diversity_eval.py
"""
from pathlib import Path

import pandas as pd

from diversity_utils import BUDGET_LEVELS, measure
from format_utils import round_half_up

PROFILE_FILE = "data/processed/area_profiles_2026.csv"
OUTPUT_FILE = "reports/diversity_eval.csv"
REPORT_FILE = ".notes/step_6_7_report.txt"


def summary_lines(table):
    """Plain text: the average over groups, then coverage at 3 per group."""
    lines = [
        f"{len(BUDGET_LEVELS)} budgets per group, no size given.",
        "A group counts for a list length only if it has more areas than that.",
        "Average over groups (percent):",
        f"{'order':<12}{'k':>3}{'coverage':>10}{'parent mix':>12}",
    ]
    means = table.groupby(["ranker", "k"])[["coverage_pct", "parent_mix_pct"]].mean()
    for (ranker, k), row in means.iterrows():
        coverage = round_half_up(row["coverage_pct"], 1)
        mix = round_half_up(row["parent_mix_pct"], 1)
        lines.append(f"{ranker:<12}{k:>3}{coverage:>10.1f}{mix:>12.1f}")

    lines += ["", "Coverage in the top 3 per group (default / popularity):"]
    top3 = table[table["k"] == 3]
    for (purpose, type_group), part in top3.groupby(["purpose", "type_group"]):
        values = dict(zip(part["ranker"], part["coverage_pct"]))
        lines.append(
            f"  {purpose + ' ' + type_group:<14}"
            f"{round_half_up(values['default'], 1):>6.1f} /"
            f"{round_half_up(values['popularity'], 1):>6.1f}"
            f"  ({int(part['areas'].iloc[0])} areas)"
        )
    lines.append("Limit: budgets are made from area prices, not from real user searches.")
    return lines


def main():
    table = measure(pd.read_csv(PROFILE_FILE))
    lines = summary_lines(table)
    for name in ["coverage_pct", "parent_mix_pct"]:
        table[name] = [round_half_up(value, 1) for value in table[name]]
    table.to_csv(OUTPUT_FILE, index=False, lineterminator="\n")
    Path(".notes").mkdir(exist_ok=True)
    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("=== SUMMARY ===")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
