"""Step 3.10: final growth table by place for the report and the app.

Input: data/interim/growth_places_v2.csv (step 3.9: ratio of the median price per
sq yd, 2026 vs 2018-19, with a 95 percent bootstrap interval, one row per
purpose, type and place). Output: one aggregated table with a confidence label.
It holds place names and numbers only: no listing text, links or contacts.
"""

import sys

import pandas as pd

from growth_utils import HIGH_ROWS, HIGH_WIDTH, LOW_WIDTH, confidence_label

FILE_INPUT = "data/interim/growth_places_v2.csv"
FILE_OUTPUT = "data/processed/growth_by_place.csv"
REPORT_FILE = ".notes/build_growth_table_output.txt"

MIN_ROWS = 30             # clean rows per place in each snapshot (as in 3.8)
EXTREMES_SHOWN = 4        # highest and lowest places shown per purpose
LOW_SHOWN = 10
ROUNDING = 1e-3           # the input table is saved with 4 decimals
LABELS = ["high", "medium", "low"]
OUTPUT_COLUMNS = ["purpose", "type_group", "place_key", "rows_2018_19", "rows_2026",
                  "ratio", "ci_low", "ci_high", "interval_width", "typical_ratio",
                  "vs_typical", "confidence"]
SHOW_COLUMNS = ["type_group", "place_key", "rows_2018_19", "rows_2026", "ratio",
                "ci_low", "ci_high", "confidence"]

all_lines = []
check_results = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    all_lines.append(str(text))


def note(text=""):
    """Keep a line for the report file only."""
    all_lines.append(str(text))


def check(name, passed):
    """Record one self check."""
    check_results.append(bool(passed))
    say(f"  {'PASS' if passed else 'FAIL'} | {name}")


# ---------- 1. Build the table from the step 3.9 file ----------
v2 = pd.read_csv(FILE_INPUT)
table = pd.DataFrame({
    "purpose": v2["purpose"],
    "type_group": v2["type_group"],
    "place_key": v2["place_key"],
    "rows_2018_19": v2["n19"],
    "rows_2026": v2["n26"],
    "ratio": v2["ratio"],
    "ci_low": v2["ci_low"],
    "ci_high": v2["ci_high"],
    "interval_width": v2["rel_width"],
    "typical_ratio": v2["headline"],
    "vs_typical": v2["vs_headline"].map({"above": "above", "below": "below",
                                         "overlaps": "similar"}),
})

# Confidence label of every place (plain loop, same rule as the tests)
labels = []
for _, row in table.iterrows():
    labels.append(confidence_label(row["interval_width"], row["rows_2018_19"],
                                   row["rows_2026"]))
table["confidence"] = labels
table = table.sort_values(["purpose", "type_group", "ratio"],
                          ascending=[True, True, False]).reset_index(drop=True)

# ---------- 2. Report ----------
say(f"GROWTH TABLE | places {len(table)} | high if width <= {HIGH_WIDTH:.0%} and "
    f"{HIGH_ROWS}+ rows in both snapshots, low if width > {LOW_WIDTH:.0%}")
say("A. places by purpose and confidence")
counts = pd.crosstab(table["purpose"], table["confidence"]).reindex(columns=LABELS, fill_value=0)
say(counts.to_string())
say()
say("B. typical ratio (median of the place ratios) and where the places stand against it")
position = table.groupby(["purpose", "vs_typical"]).size().unstack(fill_value=0)
position.insert(0, "typical_ratio", table.groupby("purpose")["typical_ratio"].first())
say(position.to_string())
say()
say(f"C. {EXTREMES_SHOWN} highest, then {EXTREMES_SHOWN} lowest ratio per purpose "
    "(low confidence places left out)")
trusted = table[table["confidence"] != "low"]
for purpose_name in sorted(trusted["purpose"].unique()):
    part = trusted[trusted["purpose"] == purpose_name].sort_values("ratio", ascending=False)
    say(f"  {purpose_name}")
    shown = pd.concat([part.head(EXTREMES_SHOWN), part.tail(EXTREMES_SHOWN)])
    say(shown[SHOW_COLUMNS].round(2).to_string(index=False))
say()
low_places = table[table["confidence"] == "low"]
say(f"D. low confidence places: {len(low_places)} (first {LOW_SHOWN})")
say(low_places[["purpose"] + SHOW_COLUMNS].head(LOW_SHOWN).round(2).to_string(index=False))
note()
note("ALL PLACES")
note(table.round(3).to_string(index=False))

# ---------- 3. Self checks ----------
say()
say("E. self checks")
check("one row per purpose, type and place, same count as step 3.9",
      len(table) == len(v2) and not table.duplicated(["purpose", "type_group", "place_key"]).any())
check("ratio inside its interval",
      ((table["ci_low"] - ROUNDING <= table["ratio"])
       & (table["ratio"] <= table["ci_high"] + ROUNDING)).all())
check(f"every place has {MIN_ROWS}+ rows in both snapshots",
      ((table["rows_2018_19"] >= MIN_ROWS) & (table["rows_2026"] >= MIN_ROWS)).all())

# Recompute the labels with plain conditions, not with the helper
smallest = table[["rows_2018_19", "rows_2026"]].min(axis=1)
expected = pd.Series("medium", index=table.index)
expected.loc[table["interval_width"] > LOW_WIDTH] = "low"
expected.loc[(table["interval_width"] <= HIGH_WIDTH) & (smallest >= HIGH_ROWS)] = "high"
check("labels follow the rule and none is missing", (table["confidence"] == expected).all())

above_ok = (table["vs_typical"] != "above") | (table["ci_low"] > table["typical_ratio"] - ROUNDING)
below_ok = (table["vs_typical"] != "below") | (table["ci_high"] < table["typical_ratio"] + ROUNDING)
similar_ok = ((table["vs_typical"] != "similar")
              | ((table["ci_low"] <= table["typical_ratio"] + ROUNDING)
                 & (table["typical_ratio"] <= table["ci_high"] + ROUNDING)))
check("vs_typical agrees with the interval", (above_ok & below_ok & similar_ok).all())

medians = table.groupby("purpose")["ratio"].median()
typical = table.groupby("purpose")["typical_ratio"].first()
check("typical ratio equals the median of the place ratios",
      ((medians - typical).abs() < ROUNDING).all())
check("table has only the expected columns (place names and numbers)",
      list(table.columns) == OUTPUT_COLUMNS)
say(f"SELF CHECKS: {sum(check_results)} of {len(check_results)} passed")

with open(REPORT_FILE, "w", encoding="utf-8") as report:
    report.write("\n".join(all_lines) + "\n")
say(f"saved: {REPORT_FILE}")
if all(check_results):
    table[OUTPUT_COLUMNS].to_csv(FILE_OUTPUT, index=False)
    say(f"saved: {FILE_OUTPUT}")
else:
    sys.exit(1)
