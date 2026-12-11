"""Step 3.9: bootstrap intervals for the place growth ratios, 2026 vs 2018-19.

Same rows and place keys as step 3.8: clean rows of flat, house and portion,
places with at least 30 clean rows in both snapshots, without the wide areas of
stage 3. The ratio of a place is
the median price per sq yd in 2026 divided by the one in 2018-19. The interval
comes from resampling the rows of each snapshot (95 percent, percentile method).
It shows sampling noise only: asking prices, repeated listings and quality
differences are not covered. The stage files are only read.
"""

import sys

import numpy as np
import pandas as pd

from growth_utils import bootstrap_median_ratios, percentile_interval, wide_place_keys

FILE_2019 = "data/interim/zameen_2018_2019_karachi_stage2.csv"
FILE_2026 = "data/interim/karachi_2026_stage4.csv"
FILE_STEP_38 = "data/interim/growth_places_v1.csv"
REPORT_FILE = ".notes/audit_phase3_intervals_output.txt"
TABLE_FILE = "data/interim/growth_places_v2.csv"

MIN_ROWS = 30        # clean rows per place, type and purpose in a snapshot (as in 3.8)
REPEATS = 2000       # bootstrap draws per place
SEED = 42
TYPE_GROUPS = ["flat", "house", "portion"]
PLACE_LEVELS = ["purpose", "type_group", "place_key"]
WIDEST_SHOWN = 6
OUTSIDE_SHOWN = 8
ROUNDING_TOLERANCE = 1e-4   # the step 3.8 table is saved with 4 decimals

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


def clean_prices(data, place_column, clean_column):
    """Clean rows of the three home types with a place and a valid price per sq yd."""
    keep = ((data[clean_column] == 1) & data["type_group"].isin(TYPE_GROUPS)
            & data[place_column].notna() & (data["price_per_sq_yd"] > 0))
    table = data.loc[keep, ["purpose", "type_group", "price_per_sq_yd"]].copy()
    table["place_key"] = data.loc[keep, place_column].astype(str).str.strip().str.lower()
    return table


def prices_by_place(table):
    """Dictionary: (purpose, type group, place) -> array of prices per sq yd."""
    groups = {}
    for key, values in table.groupby(PLACE_LEVELS)["price_per_sq_yd"]:
        groups[key] = values.to_numpy()
    return groups


# ---------- 1. Load the two snapshots (only the columns we need) ----------
columns_2019 = ["purpose", "type_group", "place_key", "price_per_sq_yd", "growth_ready"]
columns_2026 = ["purpose", "type_group", "area", "area_root", "area_quality",
                "price_per_sq_yd", "model_ready"]
d19 = pd.read_csv(FILE_2019, usecols=columns_2019, low_memory=False)
d26 = pd.read_csv(FILE_2026, usecols=columns_2026, low_memory=False)
prices_2019 = prices_by_place(clean_prices(d19, "place_key", "growth_ready"))
prices_2026 = prices_by_place(clean_prices(d26, "area_root", "model_ready"))

# Places with enough clean rows in both snapshots
places = []
for key in sorted(prices_2019):
    if key in prices_2026 and len(prices_2019[key]) >= MIN_ROWS \
            and len(prices_2026[key]) >= MIN_ROWS:
        places.append(key)

# Wide areas are left out, as in the other area statistics (stage 3 rule)
wide_rows = d26[d26["area_quality"] == "wide"]
wide_keys = wide_place_keys(wide_rows["area"].dropna(), wide_rows["area_root"].dropna())
dropped = [key for key in places if key[2] in wide_keys]
places = [key for key in places if key[2] not in wide_keys]

# ---------- 2. Point ratio and bootstrap interval for each place ----------
rng = np.random.default_rng(SEED)
rows = []
draws_by_purpose = {}
for key in places:
    purpose, type_group, place_key = key
    old_prices = prices_2019[key]
    new_prices = prices_2026[key]
    draws = bootstrap_median_ratios(new_prices, old_prices, REPEATS, rng)
    low, high = percentile_interval(draws)
    rows.append({
        "purpose": purpose, "type_group": type_group, "place_key": place_key,
        "n19": len(old_prices), "n26": len(new_prices),
        "ratio": np.median(new_prices) / np.median(old_prices),
        "ci_low": low, "ci_high": high,
    })
    draws_by_purpose.setdefault(purpose, []).append(draws)
table = pd.DataFrame(rows)
table["rel_width"] = (table["ci_high"] - table["ci_low"]) / table["ratio"]

# ---------- 3. Headline per purpose: median of the place ratios ----------
headline_rows = []
for purpose, draw_list in draws_by_purpose.items():
    headline_draws = np.median(np.vstack(draw_list), axis=0)
    low, high = percentile_interval(headline_draws)
    headline_rows.append({
        "purpose": purpose, "places": len(draw_list),
        "ratio": table.loc[table["purpose"] == purpose, "ratio"].median(),
        "ci_low": low, "ci_high": high,
    })
headline = pd.DataFrame(headline_rows).set_index("purpose")

# Does the interval of a place contain the headline ratio of its purpose?
table["headline"] = table["purpose"].map(headline["ratio"])
table["vs_headline"] = "overlaps"
table.loc[table["ci_low"] > table["headline"], "vs_headline"] = "above"
table.loc[table["ci_high"] < table["headline"], "vs_headline"] = "below"

# ---------- 4. Report ----------
say(f"GROWTH INTERVALS | places {len(table)} | draws {REPEATS} | seed {SEED} | 95 percent")
say("  left out as wide areas: " + ", ".join(f"{k[2]} ({k[0]} {k[1]})" for k in dropped))
say("A. headline per purpose (median of the place ratios; interval from row resampling only)")
say(headline.round(2).to_string())
say()
say("B. interval width (high minus low, as a share of the ratio) by purpose and type")
width_table = table.groupby(["purpose", "type_group"])["rel_width"].agg(["count", "median", "max"])
say(width_table.rename(columns={"count": "places", "median": "median_width",
                                "max": "max_width"}).round(2).to_string())
say()
say(f"C. widest intervals (top {WIDEST_SHOWN}): least reliable places")
show_columns = ["purpose", "type_group", "place_key", "n19", "n26", "ratio", "ci_low", "ci_high"]
widest = table.sort_values("rel_width", ascending=False).head(WIDEST_SHOWN)
say(widest[show_columns].round(2).to_string(index=False))
say()
say("D. places whose interval does not contain the headline ratio of their purpose")
say(table.groupby(["purpose", "vs_headline"]).size().unstack(fill_value=0).to_string())
outside = table[table["vs_headline"] != "overlaps"].copy()
outside["gap"] = outside["ratio"] / outside["headline"] - 1
outside = outside.sort_values("gap", key=lambda gap: gap.abs(), ascending=False)
say(f"   largest gaps (top {OUTSIDE_SHOWN}):")
say(outside[show_columns + ["headline"]].head(OUTSIDE_SHOWN).round(2).to_string(index=False))
note()
note("ALL PLACES")
note(table.round(3).to_string(index=False))

# ---------- 5. Self checks ----------
say()
say("E. self checks")
step38 = pd.read_csv(FILE_STEP_38)
step38 = step38[~step38["place_key"].isin(wide_keys)]
merged = table.merge(step38[PLACE_LEVELS + ["ratio_clean"]], on=PLACE_LEVELS,
                     how="outer", indicator=True)
same_places = bool((merged["_merge"] == "both").all())
check("same places as step 3.8 without the wide areas", same_places)
check("no wide area is left in the table", not table["place_key"].isin(wide_keys).any())
if same_places:
    biggest_diff = (merged["ratio"] - merged["ratio_clean"]).abs().max()
    check(f"point ratios equal step 3.8 ratio_clean (max difference {biggest_diff:.1e})",
          biggest_diff < ROUNDING_TOLERANCE)
    headline_38 = step38.groupby("purpose")["ratio_clean"].median().sort_index()
    check("headline ratios equal step 3.8",
          np.allclose(headline["ratio"].sort_index(), headline_38, atol=ROUNDING_TOLERANCE))
else:
    say(merged[merged["_merge"] != "both"][PLACE_LEVELS + ["_merge"]].head(10).to_string(index=False))
    check("point ratios equal step 3.8 ratio_clean", False)
check("every interval has 0 < low < high",
      ((table["ci_low"] > 0) & (table["ci_low"] < table["ci_high"])).all())
inside_share = ((table["ci_low"] <= table["ratio"]) & (table["ratio"] <= table["ci_high"])).mean()
check(f"point ratio inside its interval for {inside_share:.0%} of places (need 90 percent)",
      inside_share >= 0.9)
say(f"SELF CHECKS: {sum(check_results)} of {len(check_results)} passed")

with open(REPORT_FILE, "w", encoding="utf-8") as report:
    report.write("\n".join(all_lines) + "\n")
say(f"saved: {REPORT_FILE}")
if all(check_results):
    table.round(4).to_csv(TABLE_FILE, index=False)
    say(f"saved: {TABLE_FILE}")
else:
    sys.exit(1)
