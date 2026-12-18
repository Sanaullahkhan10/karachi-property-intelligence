"""Read-only audit (step 3.8): first growth ratios 2026 / 2018-19 with and without flagged rows.

Uses the stage files of the three snapshots (no listing text). A row is usable if its price
and area are valid. Clean rows are usable rows without a price flag. The median price per
sq yd of every place is built twice: from all usable rows and from clean rows only.
The ratio table of the places is saved as aggregated numbers only (git-ignored).
Place key: 2018-19 and 2023 place_key (lower case), 2026 area_root (lower case).
"""
import sys

import pandas as pd

FILE_2019 = "data/interim/zameen_2018_2019_karachi_stage2.csv"
FILE_2023 = "data/interim/karachi_2023_stage2.csv"
FILE_2026 = "data/interim/karachi_2026_stage4.csv"
REPORT_FILE = ".notes/audit_phase3_growth_output.txt"
TABLE_FILE = "data/interim/growth_places_v1.csv"

MIN_ROWS = 30          # clean rows per place, type and purpose in a snapshot (as in 3.5)
BIGGEST_SHOWN = 6      # places with the biggest change shown in the terminal
TYPE_GROUPS = ["flat", "house", "portion"]
SNAPSHOTS = ["2018_19", "2023", "2026"]
PLACE_LEVELS = ["purpose", "type_group", "place_key"]
FLAG_LABELS = ["price_low", "price_high", "area_unit_suspect"]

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
    """Remember the result of one self check."""
    check_results.append((name, bool(passed)))


def clean_key(texts):
    """Lower case and strip place names so that the same place gets the same key."""
    return texts.str.strip().str.lower()


def spread_text(values):
    """Text with the 10th, 50th and 90th percentile of a series."""
    low, middle, high = values.quantile([0.1, 0.5, 0.9]).tolist()
    return f"p10 {low:.2f} p50 {middle:.2f} p90 {high:.2f}"


def build_table(data, snapshot, place_series, clean_column):
    """Common columns of one snapshot for the usable rows (clean or flagged)."""
    flagged = data["price_check"].isin(FLAG_LABELS)
    clean = data[clean_column] == 1
    table = pd.DataFrame({
        "snapshot": snapshot,
        "purpose": data["purpose"],
        "type_group": data["type_group"],
        "place_key": clean_key(place_series),
        "price_per_sq_yd": data["price_per_sq_yd"],
        "is_clean": clean.astype(int),
        "flagged": flagged.astype(int),
    })
    # Flagged rows are always usable (self checks of step 3.7), so usable = clean or flagged
    return table[clean | flagged]


# ---------- 1. Load the stage files and make one common table ----------
d19 = pd.read_csv(FILE_2019, low_memory=False)
d23 = pd.read_csv(FILE_2023, low_memory=False)
d26 = pd.read_csv(FILE_2026, low_memory=False)

common = pd.concat([
    build_table(d19, "2018_19", d19["place_key"], "growth_ready"),
    build_table(d23, "2023", d23["place_key"], "growth_ready"),
    build_table(d26, "2026", d26["area_root"], "model_ready"),
], ignore_index=True)
keep = (common["type_group"].isin(TYPE_GROUPS) & common["place_key"].notna()
        & (common["price_per_sq_yd"] > 0))
common = common[keep].reset_index(drop=True)

say(f"GROWTH AUDIT | usable rows of flat, house and portion with a place: {len(common)}")
say("A. rows per snapshot: usable, flagged (left out of the clean version) and clean")
for snapshot_name in SNAPSHOTS:
    part = common[common["snapshot"] == snapshot_name]
    flagged_count = int(part["flagged"].sum())
    say(f"  {snapshot_name}: usable {len(part)} | flagged {flagged_count} "
        f"({flagged_count / len(part):.1%}) | clean {int(part['is_clean'].sum())}")

# ---------- 2. Place medians, all usable rows and clean rows ----------
clean_rows = common[common["is_clean"] == 1]
clean_counts = (clean_rows.groupby(PLACE_LEVELS + ["snapshot"]).size()
                .unstack("snapshot", fill_value=0).reindex(columns=SNAPSHOTS, fill_value=0))
all_medians = (common.groupby(PLACE_LEVELS + ["snapshot"])["price_per_sq_yd"].median()
               .unstack("snapshot").reindex(columns=SNAPSHOTS))
clean_medians = (clean_rows.groupby(PLACE_LEVELS + ["snapshot"])["price_per_sq_yd"].median()
                 .unstack("snapshot").reindex(columns=SNAPSHOTS))

# Places with enough clean rows in 2018-19 and 2026
shared = clean_counts[(clean_counts["2018_19"] >= MIN_ROWS) & (clean_counts["2026"] >= MIN_ROWS)]
growth = shared[["2018_19", "2026"]].rename(columns={"2018_19": "n19", "2026": "n26"})
growth["ratio_all"] = (all_medians["2026"] / all_medians["2018_19"]).reindex(growth.index)
growth["ratio_clean"] = (clean_medians["2026"] / clean_medians["2018_19"]).reindex(growth.index)
growth["change"] = growth["ratio_clean"] / growth["ratio_all"] - 1

# ---------- B. ratio per purpose and type, with and without flagged rows ----------
say("")
say(f"B. median price per sq yd ratio 2026 / 2018-19 by place (places with {MIN_ROWS}+ clean rows)")
say("   all = all usable rows, clean = flagged rows left out, change = clean / all - 1")
for (purpose_name, type_name), part in growth.groupby(level=["purpose", "type_group"]):
    change = part["change"].abs()
    say(f"  {purpose_name} | {type_name} | places {len(part)}"
        f" | all {spread_text(part['ratio_all'])} | clean {spread_text(part['ratio_clean'])}"
        f" | abs change p50 {change.median():.1%} max {change.max():.1%}")

# ---------- C. headline per purpose ----------
say("")
say("C. headline: median of the place ratios per purpose")
say(growth.groupby(level="purpose")[["ratio_all", "ratio_clean"]].median().round(2).to_string())

# ---------- D. places where the flagged rows move the ratio most ----------
say("")
say(f"D. places with the biggest change from flags (top {BIGGEST_SHOWN})")
biggest = (growth.assign(abs_change=growth["change"].abs())
           .sort_values("abs_change", ascending=False).head(BIGGEST_SHOWN))
say(biggest[["n19", "n26", "ratio_all", "ratio_clean", "change"]].round(2).to_string())

# ---------- E. places that also have 2023 (clean rows only) ----------
chain_counts = clean_counts[(clean_counts["2018_19"] >= MIN_ROWS)
                            & (clean_counts["2023"] >= MIN_ROWS)
                            & (clean_counts["2026"] >= MIN_ROWS)]
chain = pd.DataFrame(index=chain_counts.index)
chain["r23_19"] = (clean_medians["2023"] / clean_medians["2018_19"]).reindex(chain.index)
chain["r26_23"] = (clean_medians["2026"] / clean_medians["2023"]).reindex(chain.index)
chain["r26_19"] = (clean_medians["2026"] / clean_medians["2018_19"]).reindex(chain.index)
say("")
say("E. places with 2023 rows, clean rows only (r23_19 = 2023 / 2018-19, r26_23 = 2026 / 2023)")
say(chain.round(2).to_string())

note("")
note("FULL TABLE: growth ratios of every shared place")
note(growth.round(2).to_string())

# ---------- Self checks ----------
check("flagged and clean rows never overlap",
      (common["is_clean"] + common["flagged"] == 1).all())
check("clean version has no flagged rows",
      int(((common["is_clean"] == 1) & (common["flagged"] == 1)).sum()) == 0)
check("at least one shared place", len(growth) > 0)
check("every shared place has both ratios", growth[["ratio_all", "ratio_clean"]].notna().all().all())
check("all ratios are positive",
      ((growth["ratio_all"] > 0) & (growth["ratio_clean"] > 0)).all())
check("only flat, house and portion", common["type_group"].isin(TYPE_GROUPS).all())

failed_names = []
for check_name, passed in check_results:
    if not passed:
        failed_names.append(check_name)
say("")
say(f"SELF CHECKS: {len(check_results) - len(failed_names)} of {len(check_results)} passed")
for failed_name in failed_names:
    say("  FAILED: " + failed_name)

with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(all_lines))
say(f"saved: {REPORT_FILE}")

# Save the aggregated place table only if every check passed
if failed_names:
    sys.exit(1)
growth.round(4).reset_index().to_csv(TABLE_FILE, index=False)
say(f"saved: {TABLE_FILE}")
