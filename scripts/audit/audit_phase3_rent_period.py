"""Step 3.11: rent period check with a gross yield test (read-only).

The growth table compares rent in 2026 with rent in 2018-19. That is only fair if
both files use the same rent period. The 2026 period was inferred as monthly from
the gross yield. Here the same test is run on both files, with the same clean rows
and place keys as the growth table (flat, house, portion).
Gross yield of a place = 12 x median rent per sq yd / median sale price per sq yd,
only for places with enough sale and rent rows. The stage files are only read.
"""

import sys

import numpy as np
import pandas as pd

FILE_2019 = "data/interim/zameen_2018_2019_karachi_stage2.csv"
FILE_2026 = "data/interim/karachi_2026_stage4.csv"
FILE_GROWTH = "data/processed/growth_by_place.csv"
REPORT_FILE = ".notes/audit_phase3_rent_period_output.txt"

MIN_ROWS = 10             # sale rows and rent rows per place and type (as in the 2026 yield audit)
FACTOR = 2.0              # a yield ratio between 1/FACTOR and FACTOR is called close
FAR_SHOWN = 5             # places farthest from a ratio of 1 shown in the terminal
TYPE_GROUPS = ["flat", "house", "portion"]
SNAPSHOTS = ["2018_19", "2026"]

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


def load_clean(path, place_column, clean_column, snapshot):
    """Clean rows of the three home types with a place and a valid price per sq yd."""
    columns = ["purpose", "type_group", place_column, "price_pkr", "area_sq_yd",
               "price_per_sq_yd", clean_column]
    data = pd.read_csv(path, usecols=columns, low_memory=False)
    keep = ((data[clean_column] == 1) & data["type_group"].isin(TYPE_GROUPS)
            & data[place_column].notna() & (data["price_per_sq_yd"] > 0))
    table = data.loc[keep, ["purpose", "type_group", "price_pkr", "area_sq_yd",
                            "price_per_sq_yd"]].copy()
    table["place_key"] = data.loc[keep, place_column].astype(str).str.strip().str.lower()
    table["snapshot"] = snapshot
    return table


def place_yields(table):
    """Gross yield per type and place, only where sale and rent rows are enough."""
    groups = ["type_group", "place_key"]
    sale = (table[table["purpose"] == "sale"].groupby(groups)["price_per_sq_yd"]
            .agg(sale_median="median", sale_rows="count"))
    rent = (table[table["purpose"] == "rent"].groupby(groups)["price_per_sq_yd"]
            .agg(rent_median="median", rent_rows="count"))
    both = sale.join(rent, how="inner")
    both = both[(both["sale_rows"] >= MIN_ROWS) & (both["rent_rows"] >= MIN_ROWS)].copy()
    both["yield_pct"] = both["rent_median"] * 12 / both["sale_median"] * 100
    return both


# ---------- 1. Load both snapshots with the same rows as the growth table ----------
tables = {
    "2018_19": load_clean(FILE_2019, "place_key", "growth_ready", "2018_19"),
    "2026": load_clean(FILE_2026, "area_root", "model_ready", "2026"),
}

say("RENT PERIOD CHECK | gross yield = 12 x rent per sq yd / sale price per sq yd")
say("A. clean rows of flat, house and portion")
counts = pd.concat(tables.values()).groupby(["snapshot", "purpose"]).size().unstack(fill_value=0)
say(counts.to_string())
say()

# ---------- 2. Typical rent in PKR and typical size of the rent rows ----------
say("B. median rent in PKR (price_pkr of rent rows) and median area in sq yd, by type")
rent_pkr = {}
rent_area = {}
for name in SNAPSHOTS:
    rents = tables[name][tables[name]["purpose"] == "rent"]
    rent_pkr[name] = rents.groupby("type_group")["price_pkr"].median()
    rent_area[name] = rents.groupby("type_group")["area_sq_yd"].median()
say(pd.DataFrame(rent_pkr).round(0).to_string())
say(pd.DataFrame(rent_area).round(0).to_string())
say()

# ---------- 3. Gross yield of each snapshot under three readings of the period ----------
yields = {name: place_yields(tables[name]) for name in SNAPSHOTS}
say(f"C. gross yield by place in percent (places with {MIN_ROWS}+ sale and {MIN_ROWS}+ rent rows)")
for name in SNAPSHOTS:
    values = yields[name]["yield_pct"]
    p10, p50, p90 = np.percentile(values, [10, 50, 90])
    say(f"  {name}: places {len(values)} | monthly reading p10 {p10:.2f} p50 {p50:.2f} p90 {p90:.2f}")
    say(f"     median if rent were weekly {p50 * 52 / 12:.2f} | if rent were annual {p50 / 12:.2f}")
say()

# ---------- 4. Same places in both snapshots ----------
matched = yields["2018_19"].join(yields["2026"], lsuffix="_19", rsuffix="_26", how="inner")
matched["yield_ratio"] = matched["yield_pct_26"] / matched["yield_pct_19"]
growth = pd.read_csv(FILE_GROWTH, usecols=["purpose", "typical_ratio"])
typical = growth.groupby("purpose")["typical_ratio"].first()
expected_ratio = typical["rent"] / typical["sale"]
share_close = ((matched["yield_ratio"] >= 1 / FACTOR) & (matched["yield_ratio"] <= FACTOR)).mean()
p10, p50, p90 = np.percentile(matched["yield_ratio"], [10, 50, 90])
say(f"D. same places in both snapshots: {len(matched)}")
say(f"  yield ratio 2026 / 2018-19: p10 {p10:.2f} p50 {p50:.2f} p90 {p90:.2f}")
say(f"  growth table: typical rent ratio / typical sale ratio = {expected_ratio:.2f}")
say(f"  share of places with a ratio between {1 / FACTOR:.1f} and {FACTOR:.1f}: {share_close:.0%}")
say("  median yield ratio by type")
say(matched.groupby(level="type_group")["yield_ratio"].agg(["count", "median"]).round(2).to_string())
matched["distance"] = np.abs(np.log(matched["yield_ratio"]))
far = matched.sort_values("distance", ascending=False).head(FAR_SHOWN)
say(f"  places farthest from a ratio of 1 (top {FAR_SHOWN})")
say(far[["yield_pct_19", "yield_pct_26", "yield_ratio", "sale_rows_19", "rent_rows_19",
         "sale_rows_26", "rent_rows_26"]].round(2).to_string())
note()
note("ALL MATCHED PLACES")
note(matched.drop(columns="distance").round(3).to_string())

# ---------- 5. Self checks ----------
say()
say("E. self checks")
check("sale and rent rows exist in both snapshots",
      {"sale", "rent"} <= set(counts.columns) and bool((counts[["sale", "rent"]] > 0).all().all()))
check("at least 10 places with a yield in each snapshot",
      all(len(yields[name]) >= 10 for name in SNAPSHOTS))
check("every yield is positive and finite",
      all(bool((np.isfinite(yields[name]["yield_pct"]) & (yields[name]["yield_pct"] > 0)).all())
          for name in SNAPSHOTS))

# Recompute the first 2018-19 yield by hand from the clean rows
first = yields["2018_19"].iloc[0]
type_name, place_name = yields["2018_19"].index[0]
old = tables["2018_19"]
in_place = (old["type_group"] == type_name) & (old["place_key"] == place_name)
sale_values = old[in_place & (old["purpose"] == "sale")]["price_per_sq_yd"].to_numpy()
rent_values = old[in_place & (old["purpose"] == "rent")]["price_per_sq_yd"].to_numpy()
by_hand = np.median(rent_values) * 12 / np.median(sale_values) * 100
check("first 2018-19 yield equals a hand recomputation", abs(by_hand - first["yield_pct"]) < 1e-9)

shared_keys = set(yields["2018_19"].index) & set(yields["2026"].index)
check("matched places are exactly the places present in both snapshots",
      len(matched) == len(shared_keys) and len(matched) > 0)
check("every matched place has enough sale and rent rows in both snapshots",
      bool((matched[["sale_rows_19", "rent_rows_19", "sale_rows_26", "rent_rows_26"]]
            >= MIN_ROWS).all().all()))
say(f"SELF CHECKS: {sum(check_results)} of {len(check_results)} passed")

with open(REPORT_FILE, "w", encoding="utf-8") as report:
    report.write("\n".join(all_lines) + "\n")
say(f"saved: {REPORT_FILE}")
if not all(check_results):
    sys.exit(1)
