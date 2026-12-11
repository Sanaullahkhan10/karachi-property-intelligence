"""Read-only audit: can the three snapshots be compared by place, type and purpose?

Uses only the stage 1 and stage 4 files (no listing text). Nothing is changed.
Place key: 2018-19 location, 2023 top place (place_top), 2026 area_root.
The summary goes to the terminal, the full output goes to .notes.
"""
import pandas as pd

FILE_2019 = "data/interim/zameen_2018_2019_karachi_stage1.csv"
FILE_2023 = "data/interim/karachi_2023_stage1.csv"
FILE_2026 = "data/interim/karachi_2026_stage4.csv"
REPORT_FILE = ".notes/audit_phase3_compare_output.txt"

MIN_ROWS = 30            # usable rows needed per place, type and purpose in a snapshot
TYPE_GROUPS = ["flat", "house", "portion"]
SALE_ROWS_SHOWN = 12     # preview rows in the terminal (sale)
RENT_ROWS_SHOWN = 6      # preview rows in the terminal (rent)
GAP_LIMIT = 0.2          # repeats change a ratio by more than 20 percent
KEY_LEVELS = ["purpose", "type_group", "place_key"]

all_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    all_lines.append(str(text))


def note(text=""):
    """Keep a line for the report file only."""
    all_lines.append(str(text))


def clean_key(texts):
    """Lower case and strip place names so that the same place gets the same key."""
    return texts.str.strip().str.lower()


def spread_text(values):
    """Text with the 10th, 50th and 90th percentile of a series."""
    low, middle, high = values.quantile([0.1, 0.5, 0.9]).tolist()
    return f"p10 {low:.2f} p50 {middle:.2f} p90 {high:.2f}"


def build_table(data, snapshot, place_column, usable):
    """Common columns of one snapshot, only for the usable rows."""
    table = pd.DataFrame({
        "snapshot": snapshot,
        "purpose": data["purpose"],
        "type_group": data["type_group"],
        "place": data[place_column],
        "place_key": clean_key(data[place_column]),
        "area_sq_yd": data["area_sq_yd"],
        "price_per_sq_yd": data["price_per_sq_yd"],
        "repeat": data["dup_key_repeat"],
    })
    return table[usable]


def key_medians(table):
    """Median area and median price per sq yd for each purpose, type, place and snapshot."""
    grouped = table.groupby(KEY_LEVELS + ["snapshot"])
    result = grouped.agg(area=("area_sq_yd", "median"), price=("price_per_sq_yd", "median"))
    return result.unstack("snapshot")


# ---------- 1. Load the three stage files and make one common table ----------
d19 = pd.read_csv(FILE_2019, low_memory=False)
d23 = pd.read_csv(FILE_2023, low_memory=False)
d26 = pd.read_csv(FILE_2026, low_memory=False)

# usable = price and area valid and no area flag (same simple rule for all three snapshots)
usable_19 = ((d19["price_bad"] == 0) & (d19["area_bad"] == 0)
             & (d19["area_under_30"] == 0) & (d19["area_over_5000"] == 0))
usable_23 = ((d23["price_bad"] == 0) & (d23["area_missing"] == 0)
             & (d23["area_under_30"] == 0) & (d23["area_over_5000"] == 0)
             & (d23["purpose_doubt"] == 0))
usable_26 = ((d26["price_per_sq_yd"] > 0) & (d26["area_under_30"] == 0)
             & (d26["area_over_5000"] == 0))

common = pd.concat([
    build_table(d19, "2018_19", "location_raw", usable_19),
    build_table(d23, "2023", "place_top", usable_23),
    build_table(d26, "2026", "area_root", usable_26),
], ignore_index=True)
keep = (common["type_group"].isin(TYPE_GROUPS) & common["place_key"].notna()
        & common["price_per_sq_yd"].notna())
common = common[keep]

say("COMPARE AUDIT | usable rows of flat, house and portion (price and area valid, no area flag)")
say(pd.crosstab(common["snapshot"], common["purpose"]).to_string())

# ---------- A. place names ----------
t19 = common[common["snapshot"] == "2018_19"]
t23 = common[common["snapshot"] == "2023"]
t26 = common[common["snapshot"] == "2026"]
names_2026 = set(clean_key(d26["area_root"]).dropna())
names_2019 = set(t19["place_key"])
found_19 = t19["place_key"].isin(names_2026)
found_23 = t23["place_key"].isin(names_2026)
found_23_in_19 = t23["place_key"].isin(names_2019)
say("")
say("A. place names (lower case) against the 2026 area_root names")
say(f"  2018-19: {found_19.mean():.1%} of rows ({int(found_19.sum())} of {len(t19)})"
    f" | distinct places {t19['place_key'].nunique()}")
unmatched = t19.loc[~found_19, "place"].value_counts().head(6)
say("  top unmatched 2018-19 places: " + str(unmatched.to_dict()))
say(f"  2023: {found_23.mean():.1%} found in 2026 | {found_23_in_19.mean():.1%} found in 2018-19")
say("  2023 places (rows): " + str(t23["place"].value_counts().to_dict()))
say(f"  2026 rows whose area_root is also a 2018-19 place: "
    f"{t26['place_key'].isin(names_2019).mean():.1%}")

# ---------- B. places with enough rows ----------
counts = common.groupby(KEY_LEVELS + ["snapshot"]).size().unstack("snapshot", fill_value=0)
shared = counts[(counts["2018_19"] >= MIN_ROWS) & (counts["2026"] >= MIN_ROWS)]
say("")
say(f"B. places with at least {MIN_ROWS} usable rows in both 2018-19 and 2026")
for (purpose_name, type_name), part in shared.groupby(level=["purpose", "type_group"]):
    group_counts = counts.xs((purpose_name, type_name), level=["purpose", "type_group"])
    with_2023 = int((part["2023"] >= MIN_ROWS).sum())
    share_19 = part["2018_19"].sum() / group_counts["2018_19"].sum()
    share_26 = part["2026"].sum() / group_counts["2026"].sum()
    say(f"  {purpose_name} | {type_name} | places {len(part)} (also in 2023: {with_2023})"
        f" | share of 2018-19 rows {share_19:.0%} | share of 2026 rows {share_26:.0%}")

# ---------- C. medians per place ----------
all_medians = key_medians(common)
first_medians = key_medians(common[common["repeat"] == 0])   # first listings only
preview = pd.DataFrame(index=shared.index)
preview["n19"] = shared["2018_19"]
preview["n23"] = shared["2023"]
preview["n26"] = shared["2026"]
for snapshot_name, short in [("2018_19", "19"), ("2023", "23"), ("2026", "26")]:
    preview["area" + short] = all_medians[("area", snapshot_name)].reindex(preview.index)
    preview["price" + short] = all_medians[("price", snapshot_name)].reindex(preview.index)
thin_23 = preview["n23"] < MIN_ROWS
preview.loc[thin_23, ["area23", "price23"]] = float("nan")   # 2023 only where it has enough rows
preview["price_ratio"] = preview["price26"] / preview["price19"]
first_ratio = first_medians[("price", "2026")] / first_medians[("price", "2018_19")]
preview["price_ratio_first"] = first_ratio.reindex(preview.index)
preview["area_ratio"] = preview["area26"] / preview["area19"]

rounded = preview.copy()
for column in ["area19", "area23", "area26", "price19", "price23", "price26"]:
    rounded[column] = rounded[column].round(0)
for column in ["price_ratio", "price_ratio_first", "area_ratio"]:
    rounded[column] = rounded[column].round(2)
rounded = rounded.sort_values("n26", ascending=False)

show_columns = ["n19", "n23", "n26", "price19", "price23", "price26",
                "price_ratio", "price_ratio_first"]
say("")
say("C. median price per sq yd by place, biggest 2026 places first")
say("   price_ratio = 2026 / 2018-19 (all rows); price_ratio_first = first listings only")
for purpose_name, shown in [("sale", SALE_ROWS_SHOWN), ("rent", RENT_ROWS_SHOWN)]:
    part = rounded.xs(purpose_name, level="purpose")
    say(f"  {purpose_name} (top {shown} of {len(part)} places):")
    say(part[show_columns].head(shown).to_string())

# ---------- D. spread of the ratios, area mix, effect of repeats ----------
say("")
say("D. spread over places: price ratio, area ratio (is the size mix stable?), repeats")
for (purpose_name, type_name), part in preview.groupby(level=["purpose", "type_group"]):
    gap = (part["price_ratio"] / part["price_ratio_first"] - 1).abs() > GAP_LIMIT
    say(f"  {purpose_name} | {type_name} | places {len(part)}"
        f" | price ratio {spread_text(part['price_ratio'])}"
        f" | first listings p50 {part['price_ratio_first'].median():.2f}")
    say(f"      area ratio {spread_text(part['area_ratio'])}"
        f" | places where repeats move the ratio by over 20 percent: {int(gap.sum())}")

# ---------- E. the three places of 2023 ----------
say("")
say("E. places with enough 2023 rows: median price per sq yd in each snapshot")
say(rounded[rounded["n23"] >= MIN_ROWS][["n19", "n23", "n26", "price19", "price23", "price26"]]
    .to_string())

note("")
note("FULL TABLE (all shared places)")
note(rounded.to_string())
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(all_lines))
say(f"saved: {REPORT_FILE}")
