# %% [markdown]
# # 03 Rental yield and value (2026)
#
# **Question:** which Karachi areas give the highest gross rental yield, how much do you pay
# per sq yd for it, and is a high yield just a sign of a cheap area?
#
# **Data:** `data/processed/area_yield_2026.csv`, a committed aggregate table without listing
# rows. It comes from the SQL view `v_area_yield` (model ready listings of the 2026 snapshot).
#
# **How yield is calculated:** gross yield percent = 12 x median monthly rent per sq yd divided
# by median sale price per sq yd. It is gross: it ignores tax, maintenance, empty months and
# buying costs. Payback years = 100 divided by the yield.

# %%
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter

# %%
# The notebook runs in its own folder, so go up until the project folder is found.
ROOT = Path.cwd()
while not (ROOT / "pytest.ini").exists():
    if ROOT == ROOT.parent:
        raise FileNotFoundError("project folder not found")
    ROOT = ROOT.parent

sys.path.insert(0, str(ROOT / "src"))
from format_utils import format_half_up, round_frame

TABLE_FILE = ROOT / "data" / "processed" / "area_yield_2026.csv"
FIGURE_FOLDER = ROOT / "reports" / "figures"
MIN_LISTINGS = 10
RELIABLE_LISTINGS = 20
MIN_GROUPS_FOR_COMPARISON = 5
EXPECTED_COLUMNS = [
    "area", "type_group", "sale_listings", "rent_listings",
    "median_sale_per_sq_yd", "median_rent_per_sq_yd", "gross_yield_percent",
]
TYPE_COLORS = {"flat": "#2a6f97", "house": "#d97a1e", "portion": "#3a9d6b"}
OTHER_COLOR = "#7f7f7f"

table = pd.read_csv(TABLE_FILE, keep_default_na=False)

# %%
# Check the table before using it.
if list(table.columns) != EXPECTED_COLUMNS:
    raise ValueError("unexpected columns in the area yield table")
for column in EXPECTED_COLUMNS[2:]:
    if not pd.api.types.is_numeric_dtype(table[column]):
        raise ValueError("column is not numeric: " + column)
too_few_sale = (table["sale_listings"] < MIN_LISTINGS).any()
too_few_rent = (table["rent_listings"] < MIN_LISTINGS).any()
if too_few_sale or too_few_rent:
    raise ValueError("a group has fewer than 10 sale or rent listings")
if table.duplicated(subset=["area", "type_group"]).any():
    raise ValueError("a group appears twice")
if (table["area"] == "").any():
    raise ValueError("an area name is empty")

# The yield column must match its own formula (small rounding differences are fine).
calculated = 12 * table["median_rent_per_sq_yd"] / table["median_sale_per_sq_yd"] * 100
if ((calculated - table["gross_yield_percent"]).abs() > 0.02).any():
    raise ValueError("gross yield does not match 12 x rent / sale price")

# Reliable groups have enough listings on both sides.
enough_sale = table["sale_listings"] >= RELIABLE_LISTINGS
enough_rent = table["rent_listings"] >= RELIABLE_LISTINGS
table["reliable"] = enough_sale & enough_rent
table["payback_years"] = 100 / table["gross_yield_percent"]
reliable = table[table["reliable"]].copy()
if len(reliable) < 10:
    raise ValueError("too few reliable groups")
print(str(len(table)) + " groups, " + str(len(reliable)) + " reliable (20+ sale and 20+ rent)")

# %% [markdown]
# ## Overview by property type
#
# Yield is gross, in percent per year. Reliable groups have 20 or more sale and rent listings.

# %%
overview = table.groupby("type_group").agg(
    groups=("area", "size"),
    reliable_groups=("reliable", "sum"),
    lowest_yield=("gross_yield_percent", "min"),
    typical_yield=("gross_yield_percent", "median"),
    highest_yield=("gross_yield_percent", "max"),
    typical_payback_years=("payback_years", "median"),
)
print(round_frame(overview, 2).to_string())

# %%
# Small helpers for the charts.
CHARTS = []


def format_thousands(value, _position):
    # Show axis numbers with thousands separators.
    return format(int(value), ",")


def color_for(type_group):
    # Pick the chart color of a property type.
    return TYPE_COLORS.get(type_group, OTHER_COLOR)


def tidy_axes(ax, grid_axis):
    # Light grid and no top or right border, for a cleaner chart.
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)


def save_chart(fig, file_name):
    # Save a chart into the figures folder and remember its name.
    FIGURE_FOLDER.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURE_FOLDER / file_name, dpi=150, bbox_inches="tight")
    CHARTS.append(file_name)


# %% [markdown]
# ## Highest and lowest yields
#
# Only reliable groups are ranked. The numbers next to each bar are the sale and rent listing counts.

# %%
count = min(8, len(reliable) // 2)
ranked = reliable.sort_values("gross_yield_percent")
extremes = pd.concat([ranked.head(count), ranked.tail(count)])
labels = [row["area"] + " (" + row["type_group"] + ")" for _, row in extremes.iterrows()]
colors = [color_for(name) for name in extremes["type_group"]]
positions = list(range(len(extremes)))

fig, ax = plt.subplots(figsize=(9, 0.42 * len(extremes) + 1.6))
ax.barh(positions, extremes["gross_yield_percent"], color=colors)
ax.set_yticks(positions)
ax.set_yticklabels(labels)
for position, (_, row) in zip(positions, extremes.iterrows(), strict=True):
    note = format_half_up(row["gross_yield_percent"], 2) + "%  (" + str(row["sale_listings"])
    note = note + " sale, " + str(row["rent_listings"]) + " rent)"
    ax.text(row["gross_yield_percent"] + 0.05, position, note, va="center", fontsize=8)
used_types = extremes["type_group"].unique().tolist()
handles = [Patch(color=color_for(name), label=name) for name in used_types]
ax.legend(handles=handles, title="Property type", frameon=False, loc="lower right")
ax.set_xlim(0, extremes["gross_yield_percent"].max() * 1.35)
ax.set_xlabel("Gross rental yield (percent per year)")
ax.set_title("Highest and lowest gross rental yields (reliable groups only)",
             loc="left", fontweight="bold")
tidy_axes(ax, "x")
save_chart(fig, "yield_top_bottom.png")
plt.show()

# %% [markdown]
# ## Yield against price
#
# Each dot is an area and property type. Cheaper areas are on the left. Filled dots are reliable
# groups, hollow dots have fewer than 20 sale or 20 rent listings.

# %%
fig, ax = plt.subplots(figsize=(9, 5.5))
for type_group, group in table.groupby("type_group"):
    color = color_for(type_group)
    solid = group[group["reliable"]]
    hollow = group[~group["reliable"]]
    ax.scatter(solid["median_sale_per_sq_yd"], solid["gross_yield_percent"],
               s=45, color=color, alpha=0.85, label=type_group)
    ax.scatter(hollow["median_sale_per_sq_yd"], hollow["gross_yield_percent"],
               s=45, facecolors="none", edgecolors=color, alpha=0.8)

typical_yield = table["gross_yield_percent"].median()
ax.axhline(typical_yield, color="#555555", linestyle="--", linewidth=1)
ax.text(table["median_sale_per_sq_yd"].min(), typical_yield + 0.08,
        "median of groups: " + format_half_up(typical_yield, 2) + "%", fontsize=8, color="#555555")
for _, row in reliable.nlargest(5, "gross_yield_percent").iterrows():
    ax.annotate(row["area"], (row["median_sale_per_sq_yd"], row["gross_yield_percent"]),
                xytext=(5, 5), textcoords="offset points", fontsize=8)

ax.set_xscale("log")
ax.set_xticks([60000, 100000, 200000, 400000, 600000])
ax.xaxis.set_major_formatter(FuncFormatter(format_thousands))
ax.minorticks_off()
ax.set_xlabel("Median sale price per sq yd (PKR, log scale)")
ax.set_ylabel("Gross rental yield (percent per year)")
ax.set_title("Yield against price by area and property type", loc="left", fontweight="bold")
ax.legend(title="Property type", frameon=False)
tidy_axes(ax, "both")
save_chart(fig, "yield_vs_price.png")
plt.show()

# %% [markdown]
# ## Yield by property type
#
# Only property types with at least five groups are shown. All groups are included here,
# also the noisy ones.

# %%
type_counts = table["type_group"].value_counts()
shown_types = type_counts[type_counts >= MIN_GROUPS_FOR_COMPARISON].index.tolist()
if shown_types:
    box_data = [table.loc[table["type_group"] == name, "gross_yield_percent"]
                for name in shown_types]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    box = ax.boxplot(box_data, patch_artist=True, widths=0.5, medianprops={"color": "#222222"})
    for patch, name in zip(box["boxes"], shown_types, strict=True):
        patch.set_facecolor(color_for(name))
        patch.set_alpha(0.75)
    tick_labels = [name + " (" + str(type_counts[name]) + " groups)" for name in shown_types]
    ax.set_xticks(range(1, len(shown_types) + 1))
    ax.set_xticklabels(tick_labels)
    ax.set_ylabel("Gross rental yield (percent per year)")
    ax.set_title("Gross yield by property type", loc="left", fontweight="bold")
    tidy_axes(ax, "y")
    save_chart(fig, "yield_by_type.png")
    plt.show()
else:
    print("No property type has enough groups for a box chart.")

# %%
# Check that every chart file was saved.
for file_name in CHARTS:
    if not (FIGURE_FOLDER / file_name).exists():
        raise FileNotFoundError(file_name)
print(str(len(CHARTS)) + " charts saved in reports/figures")

# %% [markdown]
# ## Insights
# The text below is calculated from the table every time the notebook runs, so the numbers
# always match the data.

# %%
def show_markdown(text):
    # Show text as formatted markdown in the notebook output.
    from IPython.display import Markdown, display

    display(Markdown(text))


def pct(value):
    # Format a percent value with two decimals.
    return format_half_up(value, 2) + "%"


def money(value):
    # Format an amount as PKR with thousands separators.
    return "PKR " + format_half_up(value, 0, thousands=True)


def describe_groups(rows):
    # Describe groups as "area type yield (price to buy per sq yd)".
    parts = []
    for _, row in rows.iterrows():
        part = row["area"] + " " + row["type_group"] + " " + pct(row["gross_yield_percent"])
        part = part + " (" + money(row["median_sale_per_sq_yd"]) + " per sq yd to buy)"
        parts.append(part)
    return "; ".join(parts)


lines = []

yields = table["gross_yield_percent"]
typical = yields.median()
line = "- **Typical yield.** Across " + str(len(table)) + " area and type groups the median "
line = line + "gross yield is " + pct(typical) + ", and the middle half of groups lies between "
line = line + pct(yields.quantile(0.25)) + " and " + pct(yields.quantile(0.75)) + ". "
line = line + "At the median, gross rent pays back the price in about " + format_half_up(100 / typical, 0)
line = line + " years, before any costs."
lines.append(line)

type_parts = []
for name in shown_types:
    values = table.loc[table["type_group"] == name, "gross_yield_percent"]
    type_parts.append(name + " " + pct(values.median()) + " (" + str(len(values)) + " groups)")
if type_parts:
    lines.append("- **Median yield by property type.** " + "; ".join(type_parts) + ".")

best = describe_groups(reliable.nlargest(5, "gross_yield_percent"))
lines.append("- **Highest yields (reliable groups).** " + best + ".")
worst = describe_groups(reliable.nsmallest(5, "gross_yield_percent"))
lines.append("- **Lowest yields (reliable groups).** " + worst + ".")

link = reliable["gross_yield_percent"].corr(reliable["median_sale_per_sq_yd"], method="spearman")
if link <= -0.3:
    meaning = "cheaper areas tend to have higher yields"
elif link >= 0.3:
    meaning = "more expensive areas tend to have higher yields"
else:
    meaning = "there is no clear link between price level and yield"
line = "- **Price and yield.** Across " + str(len(reliable)) + " reliable groups the rank "
line = line + "correlation between sale price per sq yd and yield is " + format_half_up(link, 2)
line = line + ", so " + meaning + ". This is a pattern in asking prices, not proof of a cause."
lines.append(line)

price_middle = reliable["median_sale_per_sq_yd"].median()
cheaper_half = reliable[reliable["median_sale_per_sq_yd"] <= price_middle]
value_picks = describe_groups(cheaper_half.nlargest(3, "gross_yield_percent"))
line = "- **Highest yields in the cheaper half of reliable groups** (sale price at or below "
line = line + money(price_middle) + " per sq yd). " + value_picks + "."
lines.append(line)

noisy_count = len(table) - len(reliable)
line = "- **Reliability.** " + str(noisy_count) + " of " + str(len(table)) + " groups ("
line = line + format_half_up(100 * noisy_count / len(table), 0) + " percent) have fewer than 20 sale "
line = line + "or 20 rent listings. Their yields can move a lot with a few listings, so they are "
line = line + "not ranked."
lines.append(line)

show_markdown("\n".join(lines))

# %% [markdown]
# ## Limits to keep in mind
# - Asking prices and asking rents from one scrape on 2026-12-08, not final deals, in nominal PKR.
# - Rent is treated as monthly. This is inferred from the data and not confirmed by the source.
# - Yield is gross. It ignores tax, maintenance, empty months, agent fees and buying costs.
# - A group is an area and property type with at least 10 sale and 10 rent listings. Plots are
#   not included and very wide areas are left out.
# - Groups with fewer than 20 sale or 20 rent listings are noisy. They are shown as hollow dots
#   but not ranked.
# - Sale and rent listings in one area can describe different homes (size, age, condition),
#   which can push yield up or down.
# - An area name can combine several societies with different price levels.
# - This describes asking data. It is not investment advice.
