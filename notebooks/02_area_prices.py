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
overview = overview.round({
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
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: format(value, ",.0f")))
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
        + format(top["median_price_per_sq_yd"], ",.0f") + " (n=" + str(top["listings"])
        + ") | lowest: " + bottom["area"] + " "
        + format(bottom["median_price_per_sq_yd"], ",.0f") + " (n=" + str(bottom["listings"]) + ")"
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
