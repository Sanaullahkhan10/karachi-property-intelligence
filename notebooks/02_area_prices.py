# %% [markdown]
# # 02 Area prices (2026)
#
# **Question:** which Karachi areas have the highest and the lowest asking prices per sq yd,
# and how wide is the gap inside each property type?
#
# **Data:** `data/processed/area_price_stats_2026.csv`, a committed aggregate table without
# listing rows. It comes from the SQL view `v_area_price_stats` (model ready listings of the
# 2026 snapshot).
#
# **Limits**
# - Asking prices from listings, not final prices, in nominal PKR.
# - Rent is treated as monthly (inferred, not confirmed by the source).
# - Only groups of purpose, property type and area with 30 or more listings are in the table,
#   so small areas are missing.
# - An area name can combine several societies with different price levels, so a median
#   describes the area name, not each society.
# - Sale and rent are never mixed.

# %%
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

# %%
# The notebook runs in its own folder, so go up until the project folder is found.
ROOT = Path.cwd()
while not (ROOT / "pytest.ini").exists():
    if ROOT == ROOT.parent:
        raise FileNotFoundError("project folder not found")
    ROOT = ROOT.parent

sys.path.insert(0, str(ROOT / "src"))
from format_utils import format_half_up, round_columns, round_half_up

TABLE_FILE = ROOT / "data" / "processed" / "area_price_stats_2026.csv"
FIGURE_FOLDER = ROOT / "reports" / "figures"
MIN_LISTINGS = 30
EXPECTED_COLUMNS = [
    "purpose", "type_group", "area", "listings",
    "median_price_per_sq_yd", "p25_price_per_sq_yd", "p75_price_per_sq_yd",
    "median_price_pkr", "median_area_sq_yd",
]

table = pd.read_csv(TABLE_FILE, keep_default_na=False)

# %%
# Check the table before using it.
if list(table.columns) != EXPECTED_COLUMNS:
    raise ValueError("unexpected columns in the area price table")
if (table["listings"] < MIN_LISTINGS).any():
    raise ValueError("a group has fewer than 30 listings")
if table.duplicated(subset=["purpose", "type_group", "area"]).any():
    raise ValueError("a group appears twice")
if (table["area"] == "").any():
    raise ValueError("an area name is empty")
print(str(len(table)) + " groups, " + format(int(table["listings"].sum()), ",") + " listings")

# %% [markdown]
# ## Overview by purpose and property type
#
# Medians are in PKR per sq yd (monthly rent per sq yd for rent). The last column is the
# highest area median divided by the lowest one.

# %%
overview = table.groupby(["purpose", "type_group"]).agg(
    groups=("area", "size"),
    listings=("listings", "sum"),
    lowest_median=("median_price_per_sq_yd", "min"),
    typical_median=("median_price_per_sq_yd", "median"),
    highest_median=("median_price_per_sq_yd", "max"),
)
overview["highest_to_lowest"] = overview["highest_median"] / overview["lowest_median"]
overview = round_columns(overview, {
    "lowest_median": 0, "typical_median": 0, "highest_median": 0, "highest_to_lowest": 1,
})
print(overview.to_string())

# %% [markdown]
# ## Highest and lowest areas
#
# Orange bars are the lowest area medians, blue bars the highest. The line on each bar goes from
# the 25th to the 75th percentile of the listings in that area. The label shows the number of
# listings (n).


# %%
def plot_extremes(purpose, type_group, count=10):
    """Draw the highest and lowest area medians of one purpose and property type."""
    part = table[(table["purpose"] == purpose) & (table["type_group"] == type_group)]
    part = part.sort_values("median_price_per_sq_yd", ascending=False)
    count = min(count, len(part) // 2)
    # Lowest first, so the highest area is drawn at the top
    shown = pd.concat([part.head(count), part.tail(count)]).iloc[::-1]

    medians = shown["median_price_per_sq_yd"]
    left = medians - shown["p25_price_per_sq_yd"]
    right = shown["p75_price_per_sq_yd"] - medians
    labels = [
        name + " (n=" + str(number) + ")"
        for name, number in zip(shown["area"], shown["listings"])
    ]
    colors = ["tab:orange"] * count + ["tab:blue"] * count

    fig, ax = plt.subplots(figsize=(10, 0.35 * len(shown) + 1.8))
    ax.barh(range(len(shown)), medians, xerr=[left, right], color=colors, ecolor="dimgray")
    ax.axhline(count - 0.5, color="gray", linestyle="--", linewidth=1)
    ax.set_yticks(range(len(shown)))
    ax.set_yticklabels(labels)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: format_half_up(value, 0, thousands=True)))
    if purpose == "sale":
        ax.set_xlabel("Median asking price per sq yd (PKR)")
    else:
        ax.set_xlabel("Median asking rent per sq yd (PKR, assumed monthly)")
    ax.set_title(
        purpose.title() + " " + type_group + ": " + str(count) + " highest and "
        + str(count) + " lowest area medians (line = 25th to 75th percentile)"
    )
    fig.savefig(
        FIGURE_FOLDER / ("area_prices_" + purpose + "_" + type_group + ".png"),
        dpi=130, bbox_inches="tight",
    )
    plt.show()

    top = shown.iloc[-1]
    bottom = shown.iloc[0]
    print(
        purpose + " " + type_group + " | highest: " + top["area"] + " "
        + format_half_up(top["median_price_per_sq_yd"], 0, thousands=True) + " (n=" + str(top["listings"])
        + ") | lowest: " + bottom["area"] + " "
        + format_half_up(bottom["median_price_per_sq_yd"], 0, thousands=True) + " (n=" + str(bottom["listings"]) + ")"
    )


# %%
CHARTS = [
    ("sale", "flat"), ("sale", "house"), ("sale", "plot"),
    ("rent", "flat"), ("rent", "house"),
]
for chart_purpose, chart_type in CHARTS:
    plot_extremes(chart_purpose, chart_type)

# %%
# Check that every chart file was saved.
for chart_purpose, chart_type in CHARTS:
    chart_file = FIGURE_FOLDER / ("area_prices_" + chart_purpose + "_" + chart_type + ".png")
    if not chart_file.exists():
        raise FileNotFoundError(chart_file.name)
print("saved " + str(len(CHARTS)) + " charts in reports/figures")

# %% [markdown]
# ## Insights
# The text below is calculated from the table every time the notebook runs, so the numbers always match the data.

# %%
def show_markdown(text):
    # Show text as formatted markdown in the notebook output.
    from IPython.display import Markdown, display

    display(Markdown(text))


def money(value):
    # Format an amount as PKR with thousands separators.
    return "PKR " + format_half_up(value, 0, thousands=True)


def area_word(count):
    # Return "area" or "areas" for a count.
    if count == 1:
        return "area"
    return "areas"


TYPE_LABELS = {"other": "other (type not stated in the listing)"}
MIN_AREAS_FOR_COMPARISON = 5

insight_lines = []
for (purpose, type_group), group in table.groupby(["purpose", "type_group"]):
    prices = group["median_price_per_sq_yd"]
    lowest = group.loc[prices.idxmin()]
    highest = group.loc[prices.idxmax()]
    label = TYPE_LABELS.get(type_group, type_group)
    if purpose == "rent":
        unit = "per sq yd per month"
    else:
        unit = "per sq yd"
    total_listings = format(int(group["listings"].sum()), ",")
    start = "- **" + purpose.title() + " " + label + "** ("
    start = start + str(len(group)) + " " + area_word(len(group)) + ", "
    start = start + total_listings + " listings): "

    if len(group) < MIN_AREAS_FOR_COMPARISON:
        # Too few areas to compare, so only describe what is there.
        names = ", ".join(group["area"].tolist())
        line = start + "only " + names + " qualifies (" + money(prices.median())
        line = line + " " + unit + "), so areas cannot be compared."
    else:
        gap = highest["median_price_per_sq_yd"] / lowest["median_price_per_sq_yd"]
        line = start + "the typical area is " + money(prices.median()) + " " + unit
        if type_group == "flat":
            # Flats are usually quoted per sq ft in Karachi (1 sq yd = 9 sq ft).
            line = line + " (about " + money(prices.median() / 9) + " per sq ft)"
        line = line + ". The middle half of areas lies between "
        line = line + money(prices.quantile(0.25)) + " and "
        line = line + money(prices.quantile(0.75)) + ". "
        line = line + "The highest is " + highest["area"] + " ("
        line = line + money(highest["median_price_per_sq_yd"]) + ", "
        line = line + str(int(highest["listings"])) + " listings) and the lowest is "
        line = line + lowest["area"] + " (" + money(lowest["median_price_per_sq_yd"])
        line = line + ", " + str(int(lowest["listings"])) + " listings), a gap of "
        line = line + str(round_half_up(gap, 1)) + " times."
        if type_group == "plot":
            line = line + " Plot areas may mix commercial and residential plots,"
            line = line + " so this gap is not like for like."
    insight_lines.append(line)

show_markdown("\n".join(insight_lines))

# %%
# Do areas that are expensive for houses also look expensive for flats? (sale prices only)
sale_table = table[table["purpose"] == "sale"]
by_type = sale_table.pivot(index="area", columns="type_group", values="median_price_per_sq_yd")
shared = by_type[["house", "flat"]].dropna()
if len(shared) >= 15:
    rank_corr = shared["house"].corr(shared["flat"], method="spearman")
    show_markdown(
        "**Rank agreement between houses and flats.** In " + str(len(shared))
        + " areas that have both, the rank correlation of price per sq yd is "
        + str(round_half_up(rank_corr, 2)) + " (1.0 means the same order, 0 means no link)."
    )
else:
    show_markdown(
        "**Houses versus flats.** Only " + str(len(shared))
        + " areas have both houses and flats for sale in the table, which is too few"
        + " to compare their price order."
    )

# %% [markdown]
# ## Limits to keep in mind
# - These are asking prices from one scrape on 2026-12-08, not final sale prices.
# - Only areas with at least 30 usable listings are included, and very wide areas are left out. The tables describe the main parts of the city, not every small neighbourhood.
# - The table covers about 56 to 67 percent of the usable flat and house listings, 82 percent of the sale plots, 24 percent of the sale portions and 4 to 6 percent of the listings with no stated type.
# - Groups with fewer than five areas are described but not compared.
# - Plot areas may mix commercial and residential plots. Commercial plots usually cost much more per sq yd, so the top plot areas can be commercial areas.
# - A median describes the typical listing in an area. Mixed areas can hide large differences inside them.
# - Rent is treated as a monthly amount. This is inferred from the data and not confirmed by the source.
