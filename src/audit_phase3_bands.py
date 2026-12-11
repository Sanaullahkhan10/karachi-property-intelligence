"""Read-only audit: does the size mix explain the price ratios between the snapshots?

The listings of each purpose and type group are split into size bands (quartiles of the
pooled area). The price ratio is then built band by band, so small and big properties are
compared like with like. Uses only the stage files (no listing text). Nothing is changed.
Place key: 2018-19 location, 2023 top place (place_top), 2026 area_root.
"""
import pandas as pd

FILE_2019 = "data/interim/zameen_2018_2019_karachi_stage1.csv"
FILE_2023 = "data/interim/karachi_2023_stage1.csv"
FILE_2026 = "data/interim/karachi_2026_stage4.csv"
REPORT_FILE = ".notes/audit_phase3_bands_output.txt"

MIN_ROWS = 30         # usable rows per place, type and purpose in a snapshot (as in step 3.5)
MIN_BAND_ROWS = 10    # usable rows per size band in a snapshot, smaller bands are skipped
BAND_COUNT = 4        # number of size bands (quartiles)
MIN_BANDS_USED = 2    # a like-for-like ratio needs at least this many bands
BIGGEST_SHOWN = 6     # places with the biggest change shown in the terminal
TYPE_GROUPS = ["flat", "house", "portion"]
SNAPSHOTS = ["2018_19", "2023", "2026"]
PLACE_LEVELS = ["purpose", "type_group", "place_key"]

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
        "place_key": clean_key(data[place_column]),
        "area_sq_yd": data["area_sq_yd"],
        "price_per_sq_yd": data["price_per_sq_yd"],
    })
    return table[usable]


def add_bands(common):
    """Give every row a size band number and return one text line per purpose and type."""
    common["band"] = -1
    edge_lines = []
    for (purpose_name, type_name), part in common.groupby(["purpose", "type_group"]):
        codes, edges = pd.qcut(part["area_sq_yd"], BAND_COUNT, labels=False,
                               retbins=True, duplicates="drop")
        common.loc[part.index, "band"] = codes.astype(int)
        edge_text = " | ".join(str(round(edge)) for edge in edges)
        edge_lines.append(f"{purpose_name} {type_name}: {edge_text}")
    return edge_lines


# ---------- 1. Load the stage files and make one common table ----------
d19 = pd.read_csv(FILE_2019, low_memory=False)
d23 = pd.read_csv(FILE_2023, low_memory=False)
d26 = pd.read_csv(FILE_2026, low_memory=False)

# usable = price and area valid and no area flag (same simple rule as step 3.5)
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
common = common[keep].reset_index(drop=True)
edge_lines = add_bands(common)

say(f"BAND AUDIT | usable rows of flat, house and portion: {len(common)}")
say("")
say("A. size band edges in sq yd (quartiles of the pooled area, same purpose and type)")
for line in edge_lines:
    say("  " + line)

# ---------- 2. Place level numbers (all sizes together, as in step 3.5) ----------
place_group = common.groupby(PLACE_LEVELS + ["snapshot"])
place_counts = (place_group.size().unstack("snapshot", fill_value=0)
                .reindex(columns=SNAPSHOTS, fill_value=0))
place_medians = (place_group["price_per_sq_yd"].median().unstack("snapshot")
                 .reindex(columns=SNAPSHOTS))
shared = place_counts[(place_counts["2018_19"] >= MIN_ROWS) & (place_counts["2026"] >= MIN_ROWS)]
shared_counts = shared.groupby(level=["purpose", "type_group"]).size()
naive = place_medians["2026"] / place_medians["2018_19"]

# ---------- 3. Band level numbers ----------
band_stats = (common.groupby(PLACE_LEVELS + ["band", "snapshot"])["price_per_sq_yd"]
              .agg(["size", "median"]))
band_sizes = band_stats["size"].unstack("snapshot").reindex(columns=SNAPSHOTS).fillna(0)
band_medians = band_stats["median"].unstack("snapshot").reindex(columns=SNAPSHOTS)
bands = pd.DataFrame({
    "n19": band_sizes["2018_19"], "n23": band_sizes["2023"], "n26": band_sizes["2026"],
    "p19": band_medians["2018_19"], "p23": band_medians["2023"], "p26": band_medians["2026"],
}).reset_index()
place_tuples = pd.MultiIndex.from_frame(bands[PLACE_LEVELS])
bands = bands[place_tuples.isin(shared.index.tolist())].copy()   # shared places only
bands["ratio"] = bands["p26"] / bands["p19"]

enough = (bands["n19"] >= MIN_BAND_ROWS) & (bands["n26"] >= MIN_BAND_ROWS)
adjusted = bands[enough].groupby(PLACE_LEVELS)["ratio"].agg(adjusted="median", bands_used="size")
adjusted = adjusted[adjusted["bands_used"] >= MIN_BANDS_USED]
compare = adjusted.join(naive.rename("naive"))
compare["change"] = compare["adjusted"] / compare["naive"] - 1

# ---------- B. like-for-like against naive ratio ----------
say("")
say(f"B. price ratio 2026 / 2018-19 like for like (median over size bands with at least "
    f"{MIN_BAND_ROWS} rows in both snapshots)")
say("   naive = all sizes together (step 3.5); change = like for like / naive - 1")
for (purpose_name, type_name), part in compare.groupby(level=["purpose", "type_group"]):
    shared_n = int(shared_counts.get((purpose_name, type_name), 0))
    change = part["change"].abs()
    say(f"  {purpose_name} | {type_name} | places {len(part)} of {shared_n}"
        f" | like for like {spread_text(part['adjusted'])} | naive p50 {part['naive'].median():.2f}"
        f" | abs change p50 {change.median():.0%} max {change.max():.0%}")
say(f"  places with the biggest change (top {BIGGEST_SHOWN}):")
biggest = (compare.assign(abs_change=compare["change"].abs())
           .sort_values("abs_change", ascending=False).head(BIGGEST_SHOWN))
say(biggest[["bands_used", "naive", "adjusted", "change"]].round(2).to_string())

# ---------- C. the places that also have 2023 ----------
chain_places = place_counts[(place_counts["2018_19"] >= MIN_ROWS)
                            & (place_counts["2023"] >= MIN_ROWS)
                            & (place_counts["2026"] >= MIN_ROWS)]
chain_tuples = pd.MultiIndex.from_frame(bands[PLACE_LEVELS])
chain = bands[chain_tuples.isin(chain_places.index.tolist())]
chain = chain[(chain["n19"] >= MIN_BAND_ROWS) & (chain["n23"] >= MIN_BAND_ROWS)
              & (chain["n26"] >= MIN_BAND_ROWS)].copy()
chain["r23_19"] = chain["p23"] / chain["p19"]
chain["r26_23"] = chain["p26"] / chain["p23"]
chain["r26_19"] = chain["ratio"]

chain_median = chain.groupby(PLACE_LEVELS)[["r23_19", "r26_23", "r26_19"]].median()
chain_median["bands"] = chain.groupby(PLACE_LEVELS).size()
chain_median["naive_23_19"] = place_medians["2023"] / place_medians["2018_19"]
chain_median["naive_26_23"] = place_medians["2026"] / place_medians["2023"]
say("")
say("C. places with 2023 rows: like for like ratios (median over size bands) next to naive ones")
say("   r23_19 = 2023 / 2018-19, r26_23 = 2026 / 2023, r26_19 = 2026 / 2018-19")
say(chain_median.round(2).to_string())

note("")
note("FULL TABLE: like for like ratio of every shared place")
note(compare.round(2).to_string())
note("")
note("FULL TABLE: size bands of the places that also have 2023 rows")
chain_show = chain.set_index(PLACE_LEVELS + ["band"])
note(chain_show[["n19", "n23", "n26", "p19", "p23", "p26", "r23_19", "r26_23"]]
     .round(2).to_string())
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(all_lines))
say(f"saved: {REPORT_FILE}")
