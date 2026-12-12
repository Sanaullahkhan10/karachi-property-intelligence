# %% [markdown]
# # 04 Price growth since 2018-19
#
# **Question:** by how much did asking prices and asking rents per sq yd rise in each Karachi
# place between the 2018-19 snapshot and the 2026 snapshot, and how sure are we?
#
# **Data:** `data/processed/growth_by_place.csv`, a committed aggregate table without listing
# rows. For one purpose (sale or rent), property type (flat, house, portion) and place, the
# ratio is the median price per sq yd in 2026 divided by the median in 2018-19. A ratio of 2.0
# means the typical asking price doubled.
#
# **How sure:** the interval is a 95 percent bootstrap interval (2000 draws, seed 42). It shows
# sampling noise only. The confidence label is high when the interval is at most 15 percent of
# the ratio and both snapshots have 50 or more listings, low when the interval is more than 25
# percent of the ratio, and medium otherwise.

# %%
from datetime import date
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from IPython.display import Image, Markdown, display
from matplotlib.lines import Line2D

# %%
# The notebook runs in its own folder, so go up until the project folder is found.
ROOT = Path.cwd()
while not (ROOT / "pytest.ini").exists():
    if ROOT == ROOT.parent:
        raise FileNotFoundError("project folder not found")
    ROOT = ROOT.parent

TABLE_FILE = ROOT / "data" / "processed" / "growth_by_place.csv"
NAME_FILES = [
    ROOT / "data" / "processed" / "area_price_stats_2026.csv",
    ROOT / "data" / "processed" / "area_yield_2026.csv",
]
FIGURE_FOLDER = ROOT / "reports" / "figures"
EXISTING_CHARTS = ["growth_sale_by_place.png", "growth_rent_by_place.png"]
MIN_ROWS = 30
MIN_PLACES_PER_TYPE = 3
MIN_PAIRS = 8
EXPECTED_COLUMNS = [
    "purpose", "type_group", "place_key", "rows_2018_19", "rows_2026", "ratio",
    "ci_low", "ci_high", "interval_width", "typical_ratio", "vs_typical", "confidence",
]
NUMBER_COLUMNS = [
    "rows_2018_19", "rows_2026", "ratio", "ci_low", "ci_high", "interval_width", "typical_ratio",
]
# Listing dates of the 2018-19 file and the scrape date of the 2026 file.
FIRST_START = date(2018, 8, 7)
FIRST_END = date(2019, 7, 18)
SECOND_DATE = date(2026, 12, 8)
TYPE_COLORS = {"flat": "#2a6f97", "house": "#d97a1e", "portion": "#3a9d6b"}
OTHER_COLOR = "#7f7f7f"

table = pd.read_csv(TABLE_FILE, keep_default_na=False)

# %%
# Check the table before using it.
if list(table.columns) != EXPECTED_COLUMNS:
    raise ValueError("unexpected columns in the growth table")
for column in NUMBER_COLUMNS:
    if not pd.api.types.is_numeric_dtype(table[column]):
        raise ValueError("column is not numeric: " + column)
if not set(table["purpose"]).issubset({"sale", "rent"}):
    raise ValueError("purpose must be sale or rent")
if table.duplicated(subset=["purpose", "type_group", "place_key"]).any():
    raise ValueError("a group appears twice")
if (table["rows_2018_19"] < MIN_ROWS).any() or (table["rows_2026"] < MIN_ROWS).any():
    raise ValueError("a place has fewer than 30 listings in one snapshot")

# The interval width is stored as a share of the ratio, so it must match the interval.
width_gap = (table["ci_high"] - table["ci_low"]) / table["ratio"] - table["interval_width"]
if (width_gap.abs() > 0.001).any():
    raise ValueError("interval width does not match the interval")
if (table.groupby("purpose")["typical_ratio"].nunique() > 1).any():
    raise ValueError("typical ratio changes inside one purpose")
print(str(len(table)) + " rows (place, property type and purpose)")

# Softer checks: print the result instead of stopping.
outside = (table["ratio"] < table["ci_low"]) | (table["ratio"] > table["ci_high"])
print("Ratios outside their own interval:", int(outside.sum()))
both_enough = (table["rows_2018_19"] >= 50) & (table["rows_2026"] >= 50)
expected = pd.Series("medium", index=table.index)
expected.loc[table["interval_width"] > 0.25] = "low"
expected.loc[(table["interval_width"] <= 0.15) & both_enough] = "high"
differs = int((expected != table["confidence"]).sum())
print("Rows where the confidence label differs from the rule:", differs)
print("Median of place ratios:", table.groupby("purpose")["ratio"].median().round(2).to_dict())
print("Typical ratio column:", table.groupby("purpose")["typical_ratio"].first().round(2).to_dict())
print("Confidence labels:", table["confidence"].value_counts().to_dict())
print("vs_typical labels:", table["vs_typical"].value_counts().to_dict())

# %%
# Build readable place names (for example DHA instead of Dha) from the other committed tables.
name_by_key = {}
for name_file in NAME_FILES:
    names = pd.read_csv(name_file, keep_default_na=False)["area"]
    for name in names:
        if name.lower() not in name_by_key:
            name_by_key[name.lower()] = name


def place_name(key):
    # Use the known spelling of a place, or capitalise each word.
    if key in name_by_key:
        return name_by_key[key]
    return key.title()


table["place"] = [place_name(key) for key in table["place_key"]]
known = sum(1 for key in table["place_key"] if key in name_by_key)
print(str(known) + " of " + str(len(table)) + " place names found in the other tables")

# %% [markdown]
# ## Overview
#
# A ratio is the 2026 median divided by the 2018-19 median (asking prices per sq yd, or monthly
# rent per sq yd). Places are counted once per property type.

# %%
overview = table.groupby(["purpose", "type_group"]).agg(
    places=("place_key", "size"),
    lowest=("ratio", "min"),
    typical=("ratio", "median"),
    highest=("ratio", "max"),
    high_confidence=("confidence", lambda values: int((values == "high").sum())),
)
print(overview.round(2).to_string())

# %% [markdown]
# ## Growth by place
#
# Each dot is a ratio, the bar is its 95 percent interval, and a filled marker means higher
# confidence. The dashed line is the median of the place ratios.

# %%
for file_name in EXISTING_CHARTS:
    chart_path = FIGURE_FOLDER / file_name
    if not chart_path.exists():
        raise FileNotFoundError(file_name)
    display(Image(filename=str(chart_path)))

# %%
# Small helpers for the new charts.
CHARTS = []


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
# ## Growth by property type
#
# Every dot is one place. Hollow dots have low confidence.

# %%
fig, axes = plt.subplots(1, 2, figsize=(10, 4.8), sharey=True)
for ax, purpose in zip(axes, ["sale", "rent"], strict=True):
    part = table[table["purpose"] == purpose]
    if part.empty:
        continue
    types = sorted(part["type_group"].unique().tolist())
    for index, type_group in enumerate(types):
        group = part[part["type_group"] == type_group].sort_values("ratio")
        step = 0.0
        if len(group) > 1:
            step = 0.4 / (len(group) - 1)
        position = 0
        for _, row in group.iterrows():
            x_value = index - 0.2 + step * position
            position = position + 1
            color = color_for(type_group)
            if row["confidence"] == "low":
                ax.scatter([x_value], [row["ratio"]], s=40, facecolors="none", edgecolors=color)
            else:
                ax.scatter([x_value], [row["ratio"]], s=40, color=color, alpha=0.85)
    typical = part["typical_ratio"].iloc[0]
    ax.axhline(typical, color="#555555", linestyle="--", linewidth=1)
    ax.text(-0.45, typical + 0.04, "median of places: " + format(typical, ".2f") + "x",
            fontsize=8, color="#555555")
    ax.set_xticks(range(len(types)))
    ax.set_xticklabels([name + " (" + str(int((part["type_group"] == name).sum())) + ")"
                        for name in types])
    ax.set_xlim(-0.6, len(types) - 0.4)
    ax.set_title(purpose.title(), loc="left")
    tidy_axes(ax, "y")
axes[0].set_ylabel("2026 median divided by 2018-19 median")
handles = [
    Line2D([0], [0], marker="o", color="none", markerfacecolor="#555555",
           markeredgecolor="#555555", label="medium or high confidence"),
    Line2D([0], [0], marker="o", color="none", markerfacecolor="none",
           markeredgecolor="#555555", label="low confidence"),
]
axes[0].legend(handles=handles, frameon=False, loc="upper left", fontsize=8)
fig.suptitle("Price growth ratio by property type and place", x=0.01, ha="left",
             fontweight="bold")
save_chart(fig, "growth_by_type.png")
plt.show()

# %% [markdown]
# ## Did rents grow more than prices?
#
# Each dot is a place and property type that has both a sale ratio and a rent ratio. Dots above
# the dashed line are places where rents grew more than prices.

# %%
sale_rows = table[table["purpose"] == "sale"]
rent_rows = table[table["purpose"] == "rent"]
paired = sale_rows.merge(rent_rows, on=["type_group", "place_key"], suffixes=("_sale", "_rent"))
paired["gap"] = (paired["ratio_rent"] - paired["ratio_sale"]).abs()

if len(paired) >= MIN_PAIRS:
    low_limit = min(paired["ratio_sale"].min(), paired["ratio_rent"].min()) * 0.9
    high_limit = max(paired["ratio_sale"].max(), paired["ratio_rent"].max()) * 1.1
    fig, ax = plt.subplots(figsize=(6.5, 6))
    ax.plot([low_limit, high_limit], [low_limit, high_limit], color="#999999",
            linestyle="--", linewidth=1)
    for type_group, group in paired.groupby("type_group"):
        ax.scatter(group["ratio_sale"], group["ratio_rent"], s=50,
                   color=color_for(type_group), alpha=0.85, label=type_group)
    for _, row in paired.nlargest(3, "gap").iterrows():
        ax.annotate(row["place_sale"], (row["ratio_sale"], row["ratio_rent"]),
                    xytext=(5, 5), textcoords="offset points", fontsize=8)
    ax.text(low_limit + 0.02 * (high_limit - low_limit), high_limit * 0.99,
            "Above the dashed line: rents grew more than prices", fontsize=8, va="top")
    ax.set_xlim(low_limit, high_limit)
    ax.set_ylim(low_limit, high_limit)
    ax.set_aspect("equal")
    ax.set_xlabel("Sale price growth ratio")
    ax.set_ylabel("Rent growth ratio")
    ax.set_title("Rent growth against price growth", loc="left", fontweight="bold")
    ax.legend(title="Property type", frameon=False, loc="lower right")
    tidy_axes(ax, "both")
    save_chart(fig, "growth_sale_vs_rent.png")
    plt.show()
else:
    print("Only " + str(len(paired)) + " places have both sale and rent ratios, so no chart.")

# %%
# Check that every chart file was saved.
for file_name in CHARTS:
    if not (FIGURE_FOLDER / file_name).exists():
        raise FileNotFoundError(file_name)
print(str(len(CHARTS)) + " new charts saved in reports/figures")

# %% [markdown]
# ## Insights
# The text below is calculated from the table every time the notebook runs, so the numbers
# always match the data. The yearly rate only translates a ratio into a yearly figure. With two
# snapshots it is not a trend.

# %%
def show_markdown(text):
    # Show text as formatted markdown in the notebook output.
    display(Markdown(text))


def ratio_text(value):
    # Format a ratio, for example 1.98x.
    return format(value, ".2f") + "x"


def describe_places(rows):
    # Describe places as "place type ratio (interval low to high)".
    parts = []
    for _, row in rows.iterrows():
        part = row["place"] + " " + row["type_group"] + " " + ratio_text(row["ratio"])
        part = part + " (interval " + format(row["ci_low"], ".2f") + " to "
        part = part + format(row["ci_high"], ".2f") + ")"
        parts.append(part)
    return "; ".join(parts)


first_middle = FIRST_START + (FIRST_END - FIRST_START) / 2
years_between = (SECOND_DATE - first_middle).days / 365.25

lines = []
for purpose in ["sale", "rent"]:
    part = table[table["purpose"] == purpose]
    if part.empty:
        continue
    if purpose == "sale":
        label = "Sale prices"
    else:
        label = "Rents"
    typical = part["typical_ratio"].iloc[0]
    yearly = typical ** (1 / years_between) - 1
    solid = part[part["confidence"] != "low"]

    line = "- **" + label + ": typical place.** The median of " + str(len(part))
    line = line + " place ratios is " + ratio_text(typical) + ", so the typical 2026 asking level per sq yd is "
    line = line + str(round((typical - 1) * 100)) + " percent above 2018-19. Over about "
    line = line + format(years_between, ".1f") + " years that is roughly "
    line = line + str(round(yearly * 100)) + " percent per year in nominal PKR."
    lines.append(line)

    if len(solid) >= 3:
        lines.append("- **" + label + ": fastest growth** (medium or high confidence only). "
                     + describe_places(solid.nlargest(3, "ratio")) + ".")
        lines.append("- **" + label + ": slowest growth** (medium or high confidence only). "
                     + describe_places(solid.nsmallest(3, "ratio")) + ".")
        above = int((solid["ci_low"] > typical).sum())
        below = int((solid["ci_high"] < typical).sum())
        overlap = len(solid) - above - below
        line = "- **" + label + ": spread between places.** Of " + str(len(solid))
        line = line + " places with medium or high confidence, " + str(above)
        line = line + " have an interval fully above the typical ratio, " + str(below)
        line = line + " fully below it, and " + str(overlap) + " overlap it. "
        if above + below >= len(solid) / 2:
            line = line + "Places differ by more than sampling noise explains, so one citywide number hides real differences."
        else:
            line = line + "Most intervals overlap the typical ratio, so differences between places are mostly within sampling noise."
        lines.append(line)

    type_parts = []
    for type_group, group in part.groupby("type_group"):
        if len(group) >= MIN_PLACES_PER_TYPE:
            type_parts.append(type_group + " " + ratio_text(group["ratio"].median())
                              + " (" + str(len(group)) + " places)")
    if type_parts:
        lines.append("- **" + label + ": by property type** (median of place ratios, types with at least "
                     + str(MIN_PLACES_PER_TYPE) + " places). " + "; ".join(type_parts) + ".")

    counts = part["confidence"].value_counts()
    line = "- **" + label + ": confidence.** high " + str(int(counts.get("high", 0)))
    line = line + ", medium " + str(int(counts.get("medium", 0))) + ", low "
    line = line + str(int(counts.get("low", 0))) + ". Low confidence places are not ranked."
    lines.append(line)

if len(paired) >= MIN_PAIRS:
    faster = int((paired["ratio_rent"] > paired["ratio_sale"]).sum())
    relative = (paired["ratio_rent"] / paired["ratio_sale"]).median()
    line = "- **Rent compared with price.** In " + str(len(paired))
    line = line + " place and type pairs with both ratios, the rent ratio is larger than the sale ratio in "
    line = line + str(faster) + ". The median of rent ratio divided by sale ratio is "
    line = line + format(relative, ".2f") + ". "
    if relative > 1.05:
        line = line + "Rents rose more than prices, which means gross yields rose (if the rent period is the same in both files)."
    elif relative < 0.95:
        line = line + "Prices rose more than rents, which means gross yields fell (if the rent period is the same in both files)."
    else:
        line = line + "Rents and prices moved at a similar pace."
    lines.append(line)

show_markdown("\n".join(lines))

# %% [markdown]
# ## Limits to keep in mind
# - Asking prices and asking rents from two scrapes, not final deals, in nominal PKR. There is no
#   inflation adjustment, so this is not real growth.
# - The old file has no age or quality of the homes, so a ratio can also reflect a different mix
#   of homes in 2026.
# - A place is matched by name across the two files (2018-19 location and 2026 area). The same
#   name can cover different streets or societies in the two files.
# - The intervals show sampling noise only. They ignore repeated listings and asking-price bias.
# - Rent is treated as monthly in both files. This is inferred and not confirmed.
# - Only flat, house and portion are compared, because the 2018-19 file has no plots. Places
#   need 30 or more usable listings in both snapshots, and very wide areas are left out.
# - The 2023 file is not used here. It covers a few areas only.
# - The yearly rate uses the middle of the 2018-19 listing dates and the 2026 scrape date. It
#   translates a ratio and is not a measured trend.
