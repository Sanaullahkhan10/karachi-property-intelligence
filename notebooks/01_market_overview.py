# %% [markdown]
# # 01 Market overview
#
# **Question:** what does the Karachi asking market look like in the 2026 snapshot, how much do
# areas differ, what do rents earn against prices, and how much did asking levels rise since
# 2018-19?
#
# **Data:** three committed aggregate tables without listing rows:
# `area_price_stats_2026.csv` (median price per sq yd by purpose, property type and area),
# `area_yield_2026.csv` (gross rental yield by area and property type) and
# `growth_by_place.csv` (2026 over 2018-19 ratio by place).
#
# **How to read the numbers:** a typical area is the median of the area medians, so every area
# counts once. It is not a city-wide median and it is not weighted by listings. Groups with
# fewer than 5 areas or places are described but not compared. All prices are asking prices in
# nominal PKR and rents are treated as monthly (inferred, not confirmed). Notebooks 02, 03 and
# 04 go into prices, yield and growth in detail.

# %%
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from IPython.display import Markdown, display
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, NullFormatter

# %%
# The notebook runs in its own folder, so go up until the project folder is found.
ROOT = Path.cwd()
while not (ROOT / "pytest.ini").exists():
    if ROOT == ROOT.parent:
        raise FileNotFoundError("project folder not found")
    ROOT = ROOT.parent

sys.path.insert(0, str(ROOT / "src"))
from format_utils import format_half_up

PRICE_FILE = ROOT / "data" / "processed" / "area_price_stats_2026.csv"
YIELD_FILE = ROOT / "data" / "processed" / "area_yield_2026.csv"
GROWTH_FILE = ROOT / "data" / "processed" / "growth_by_place.csv"
FIGURE_FOLDER = ROOT / "reports" / "figures"

MIN_GROUP_SIZE = 5       # groups with fewer areas or places are described, not compared
MIN_PAIRS = 8            # least number of sale and rent pairs for the sale against rent sentence
RELIABLE_LISTINGS = 20   # yield groups need this many sale and rent listings to be ranked
YEARS_BETWEEN = 7.9      # middle of the 2018-19 listing dates to the 2026 scrape (as in notebook 04)
SQ_FT_PER_SQ_YD = 9
CRORE = 10000000
LAKH = 100000
TYPE_ORDER = ["flat", "house", "portion", "plot", "other"]
TEXT_COLUMNS = ["purpose", "type_group", "area", "place_key", "vs_typical", "confidence"]

TYPE_COLORS = {"flat": "#2a6f97", "house": "#d97a1e", "portion": "#3a9d6b"}
OTHER_COLOR = "#7f7f7f"

EXPECTED_COLUMNS = {
    "price": ["purpose", "type_group", "area", "listings", "median_price_per_sq_yd",
              "p25_price_per_sq_yd", "p75_price_per_sq_yd", "median_price_pkr", "median_area_sq_yd"],
    "yield": ["area", "type_group", "sale_listings", "rent_listings", "median_sale_per_sq_yd",
              "median_rent_per_sq_yd", "gross_yield_percent"],
    "growth": ["purpose", "type_group", "place_key", "rows_2018_19", "rows_2026", "ratio", "ci_low",
               "ci_high", "interval_width", "typical_ratio", "vs_typical", "confidence"],
}

# %%
# Load the three committed tables and check columns, keys and number columns.
price = pd.read_csv(PRICE_FILE, keep_default_na=False)
yields = pd.read_csv(YIELD_FILE, keep_default_na=False)
growth = pd.read_csv(GROWTH_FILE, keep_default_na=False)

checks = [
    ("price", price, ["purpose", "type_group", "area"]),
    ("yield", yields, ["area", "type_group"]),
    ("growth", growth, ["purpose", "type_group", "place_key"]),
]
for table_name, table, key_columns in checks:
    if list(table.columns) != EXPECTED_COLUMNS[table_name]:
        raise ValueError(table_name + " table columns changed: " + str(list(table.columns)))
    if table.duplicated(subset=key_columns).any():
        raise ValueError(table_name + " table has duplicate keys")
    for column in table.columns:
        if column not in TEXT_COLUMNS and not pd.api.types.is_numeric_dtype(table[column]):
            raise ValueError(table_name + " column is not numeric: " + column)
    print(table_name + " table: " + str(len(table)) + " rows")

# %%
# Helpers for text and charts.
def color_for(type_group):
    # Pick the chart color of a property type.
    return TYPE_COLORS.get(type_group, OTHER_COLOR)


def pkr_text(value):
    # Karachi style amounts: crore, lakh or plain rupees.
    if value >= CRORE:
        return format_half_up(value / CRORE, 2) + " crore"
    if value >= LAKH:
        return format_half_up(value / LAKH, 2) + " lakh"
    return format_half_up(value, 0, thousands=True)


def markdown_table(header, rows):
    # Build a Markdown table from a header list and a list of rows (each row is a list of text).
    lines = ["| " + " | ".join(header) + " |"]
    lines.append("| " + " | ".join(["---"] * len(header)) + " |")
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def sorted_types(types):
    # Property types in the fixed order used in all notebooks.
    present = set(types)
    return [name for name in TYPE_ORDER if name in present]


def yearly_rate(ratio):
    # Yearly rate that turns 1.0 into the ratio over YEARS_BETWEEN years (a translation, not a trend).
    return (ratio ** (1 / YEARS_BETWEEN) - 1) * 100


def tidy_axes(ax):
    # Light grid and no top or right border, for a cleaner chart.
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)


def tick_text(value, _position):
    # Axis labels with thousands separators.
    return format_half_up(value, 0, thousands=True)


JITTER = [-0.2, -0.1, 0.0, 0.1, 0.2]


def draw_strips(ax, groups, log_axis):
    # One row per group and one dot per area or place. Solid dots are reliable, hollow dots are not.
    # A group is a dict with label, color, solid values, hollow values and a median (or None).
    for index, group in enumerate(groups):
        y = len(groups) - 1 - index
        points = []
        for value in group["solid"]:
            points.append((value, False))
        for value in group["hollow"]:
            points.append((value, True))
        points.sort()
        solid_x = []
        solid_y = []
        hollow_x = []
        hollow_y = []
        for position, (value, is_hollow) in enumerate(points):
            height = y + JITTER[position % len(JITTER)]
            if is_hollow:
                hollow_x.append(value)
                hollow_y.append(height)
            else:
                solid_x.append(value)
                solid_y.append(height)
        ax.scatter(solid_x, solid_y, s=34, color=group["color"], alpha=0.85,
                   edgecolors="white", linewidths=0.6, zorder=3)
        ax.scatter(hollow_x, hollow_y, s=34, facecolors="none", edgecolors=group["color"],
                   linewidths=1.1, zorder=3)
        if group["median"] is not None:
            ax.plot([group["median"], group["median"]], [y - 0.34, y + 0.34],
                    color="#222222", linewidth=2.2, zorder=4)
    ax.set_yticks(range(len(groups)))
    ax.set_yticklabels([group["label"] for group in reversed(groups)])
    ax.set_ylim(-0.6, len(groups) - 0.4)
    if log_axis:
        ax.set_xscale("log")
        ax.xaxis.set_major_formatter(FuncFormatter(tick_text))
        ax.xaxis.set_minor_formatter(NullFormatter())
    tidy_axes(ax)


def add_legend(fig, hollow_text):
    # One legend below the charts. The hollow entry is only added when a chart has hollow dots.
    handles = [Line2D([], [], marker="o", linestyle="", color="#555555", label="reliable dot")]
    if hollow_text is not None:
        handles.append(Line2D([], [], marker="o", linestyle="", markerfacecolor="none",
                              color="#555555", label=hollow_text))
    handles.append(Line2D([], [], color="#222222", linewidth=2.2, label="typical (median of the dots)"))
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=8)


def save_chart(fig, file_name):
    # Save a chart into the figures folder.
    FIGURE_FOLDER.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURE_FOLDER / file_name, dpi=150, bbox_inches="tight")

# %%
# Price numbers: one entry per purpose and property type.
price_groups = {}
for purpose in ["sale", "rent"]:
    for type_group in sorted_types(price["type_group"]):
        group = price[(price["purpose"] == purpose) & (price["type_group"] == type_group)]
        if len(group) == 0:
            continue
        ordered = group.sort_values("median_price_per_sq_yd")
        price_groups[(purpose, type_group)] = {
            "areas": len(group),
            "listings": int(group["listings"].sum()),
            "typical": float(group["median_price_per_sq_yd"].median()),
            "typical_pkr": float(group["median_price_pkr"].median()),
            "values": list(ordered["median_price_per_sq_yd"]),
            "low_area": ordered.iloc[0]["area"],
            "high_area": ordered.iloc[-1]["area"],
        }


def compared_types(purpose):
    # Property types with enough areas to be compared for this purpose.
    names = []
    for type_group in TYPE_ORDER:
        info = price_groups.get((purpose, type_group))
        if info is not None and info["areas"] >= MIN_GROUP_SIZE:
            names.append(type_group)
    return names


def typical_sentence(purpose):
    # The typical area value of every compared type, as one text.
    parts = []
    for type_group in compared_types(purpose):
        parts.append(type_group + " " + format_half_up(price_groups[(purpose, type_group)]["typical"], 0, thousands=True))
    return ", ".join(parts)

# %%
# Yield numbers. A group is reliable when both sides have enough listings (same rule as notebook 03).
yields["reliable"] = (yields["sale_listings"] >= RELIABLE_LISTINGS) & (yields["rent_listings"] >= RELIABLE_LISTINGS)

# Re-check the yield formula on every group: yield = 12 x monthly rent / price x 100.
expected_yield = 12 * yields["median_rent_per_sq_yd"] / yields["median_sale_per_sq_yd"] * 100
yield_gap = float((expected_yield - yields["gross_yield_percent"]).abs().max())
if yield_gap > 0.05:
    raise ValueError("yield formula check failed, largest gap " + format_half_up(yield_gap, 3))

reliable_all = yields[yields["reliable"]].sort_values("gross_yield_percent")
yield_groups = {}
for type_group in sorted_types(yields["type_group"]):
    group = yields[yields["type_group"] == type_group]
    solid = group[group["reliable"]].sort_values("gross_yield_percent")
    yield_groups[type_group] = {
        "reliable": len(solid),
        "noisy": len(group) - len(solid),
        "solid": list(solid["gross_yield_percent"]),
        "hollow": list(group[~group["reliable"]]["gross_yield_percent"]),
        "typical": float(solid["gross_yield_percent"].median()) if len(solid) > 0 else None,
    }
yield_types = [name for name in yield_groups if yield_groups[name]["reliable"] >= MIN_GROUP_SIZE]
print("yield formula check passed, largest gap " + format_half_up(yield_gap, 3) + " points")

# %%
# Growth numbers: one entry per purpose, with the property types inside it.
growth_groups = {}
for purpose in ["sale", "rent"]:
    part = growth[growth["purpose"] == purpose]
    typical = float(part["ratio"].median())
    if abs(float(part["typical_ratio"].median()) - typical) > 0.005:
        raise ValueError(purpose + ": typical_ratio column differs from the median of the ratios")
    counts = {}
    for label in ["high", "medium", "low"]:
        counts[label] = int((part["confidence"] == label).sum())
    by_type = {}
    for type_group in sorted_types(part["type_group"]):
        rows = part[part["type_group"] == type_group]
        by_type[type_group] = {
            "places": len(rows),
            "solid": list(rows[rows["confidence"] != "low"]["ratio"]),
            "hollow": list(rows[rows["confidence"] == "low"]["ratio"]),
            "typical": float(rows["ratio"].median()),
            "lowest": float(rows["ratio"].min()),
            "highest": float(rows["ratio"].max()),
        }
    growth_groups[purpose] = {"places": len(part), "typical": typical, "counts": counts, "by_type": by_type}

# Sale and rent ratios of the same place and property type.
paired = growth[growth["purpose"] == "sale"].merge(
    growth[growth["purpose"] == "rent"], on=["type_group", "place_key"], suffixes=("_sale", "_rent"))

# %% [markdown]
# ## Headlines
# Generated from the three tables, so the numbers always match the data.

# %%
sale_part = price[price["purpose"] == "sale"]
rent_part = price[price["purpose"] == "rent"]
low_row = reliable_all.iloc[0]
high_row = reliable_all.iloc[-1]
headlines = [
    "- **Coverage.** The price table has " + str(len(price)) + " groups in " + str(price["area"].nunique())
    + " areas and covers " + format(int(price["listings"].sum()), ",") + " listings (sale "
    + format(int(sale_part["listings"].sum()), ",") + ", rent "
    + format(int(rent_part["listings"].sum()), ",") + "). Only groups with at least 30 listings are in it.",
    "- **Sale price level.** Typical area asking price per sq yd in PKR: " + typical_sentence("sale") + ".",
    "- **Rent level.** Typical area asking monthly rent per sq yd in PKR (monthly is inferred): "
    + typical_sentence("rent") + ".",
    "- **Rental yield.** Across " + str(len(reliable_all)) + " reliable groups (" + str(RELIABLE_LISTINGS)
    + " or more sale and rent listings) the typical gross yield is "
    + format_half_up(float(reliable_all["gross_yield_percent"].median()), 2) + " percent, from "
    + format_half_up(float(low_row["gross_yield_percent"]), 2) + " percent (" + str(low_row["area"]) + " "
    + str(low_row["type_group"]) + ") to " + format_half_up(float(high_row["gross_yield_percent"]), 2)
    + " percent (" + str(high_row["area"]) + " " + str(high_row["type_group"]) + ").",
    "- **Growth since 2018-19.** The typical place ratio is " + format_half_up(growth_groups["sale"]["typical"], 2)
    + "x for sale prices and " + format_half_up(growth_groups["rent"]["typical"], 2) + "x for rents, roughly "
    + format_half_up(yearly_rate(growth_groups["sale"]["typical"]), 0) + " and "
    + format_half_up(yearly_rate(growth_groups["rent"]["typical"]), 0) + " percent a year in nominal PKR.",
]
display(Markdown("\n".join(headlines)))

# %% [markdown]
# ## 1. Price levels by area
# Each dot is one area. The black bar is the typical area (median of the area medians). The
# axis is logarithmic, so equal distances mean equal price ratios.

# %%
# Tables: one row per property type that has enough areas.
for purpose, title in [("sale", "Sale: asking price per sq yd (PKR)"),
                       ("rent", "Rent: asking monthly rent per sq yd (PKR, monthly is inferred)")]:
    rows = []
    for type_group in compared_types(purpose):
        info = price_groups[(purpose, type_group)]
        typical_text = format_half_up(info["typical"], 0, thousands=True)
        if type_group == "flat":
            typical_text = typical_text + " (" + format_half_up(info["typical"] / SQ_FT_PER_SQ_YD, 0, thousands=True) + " per sq ft)"
        rows.append([
            type_group, str(info["areas"]), format(info["listings"], ","), typical_text,
            pkr_text(info["typical_pkr"]),
            info["low_area"] + " " + format_half_up(info["values"][0], 0, thousands=True),
            info["high_area"] + " " + format_half_up(info["values"][-1], 0, thousands=True),
        ])
    listing_header = "Typical price" if purpose == "sale" else "Typical monthly rent"
    display(Markdown("**" + title + "**"))
    display(Markdown(markdown_table(
        ["Type", "Areas", "Listings", "Typical area per sq yd", listing_header, "Cheapest area", "Dearest area"],
        rows)))

# %%
# Chart 1: price and rent per sq yd by area.
fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
panels = [
    ("sale", "Sale: asking price per sq yd", "PKR per sq yd, log scale"),
    ("rent", "Rent: asking monthly rent per sq yd", "PKR per month per sq yd, log scale"),
]
for ax, (purpose, title, x_label) in zip(axes, panels):
    groups = []
    for type_group in compared_types(purpose):
        info = price_groups[(purpose, type_group)]
        groups.append({
            "label": type_group + " (" + str(info["areas"]) + " areas)",
            "color": color_for(type_group),
            "solid": info["values"],
            "hollow": [],
            "median": info["typical"],
        })
    draw_strips(ax, groups, True)
    ax.set_title(title, loc="left", fontsize=10)
    ax.set_xlabel(x_label)
add_legend(fig, None)
fig.tight_layout(rect=(0, 0.07, 1, 1))
save_chart(fig, "overview_price_levels.png")
plt.show()

# %%
# Insights for prices and rents, generated from the numbers.
lines = []
for purpose, title in [("sale", "Sale prices"), ("rent", "Rents")]:
    order = sorted(compared_types(purpose), key=lambda name: price_groups[(purpose, name)]["typical"])
    lines.append("- **" + title + ": order of types.** From the lowest to the highest typical area value per sq yd: "
                 + ", ".join(order) + ". Types differ in size, so this is not a like for like comparison.")
    spread = []
    for type_group in compared_types(purpose):
        info = price_groups[(purpose, type_group)]
        times = info["values"][-1] / info["values"][0]
        spread.append(type_group + " " + format_half_up(times, 1) + "x (" + info["high_area"] + " against "
                      + info["low_area"] + ")")
    lines.append("- **" + title + ": spread between areas.** Dearest area against cheapest area: "
                 + "; ".join(spread) + ". A city-wide number hides these differences.")
small = []
for (purpose, type_group), info in price_groups.items():
    if info["areas"] < MIN_GROUP_SIZE:
        small.append(purpose + " " + type_group + " (" + str(info["areas"]) + " area"
                     + ("" if info["areas"] == 1 else "s") + ")")
if len(small) > 0:
    lines.append("- **Not compared** (fewer than " + str(MIN_GROUP_SIZE) + " areas): " + ", ".join(small) + ".")
display(Markdown("\n".join(lines)))

# %% [markdown]
# ## 2. Rental yield
# Gross yield is 12 times the median monthly rent divided by the median price per sq yd of the
# same area and property type. Solid dots are reliable groups (20 or more sale and 20 or more
# rent listings). Hollow dots are noisy groups and are never ranked.

# %%
# Table: reliable groups per property type.
rows = []
for type_group in yield_types:
    info = yield_groups[type_group]
    rows.append([type_group, str(info["reliable"]), str(info["noisy"]), format_half_up(info["typical"], 2),
                 format_half_up(info["solid"][0], 2), format_half_up(info["solid"][-1], 2)])
display(Markdown(markdown_table(
    ["Type", "Reliable groups", "Noisy groups", "Typical yield (percent)", "Lowest", "Highest"], rows)))

# %%
# Chart 2: gross yield by property type.
fig, ax = plt.subplots(figsize=(8, 3.6))
groups = []
for type_group in yield_types:
    info = yield_groups[type_group]
    groups.append({
        "label": type_group + " (" + str(info["reliable"]) + " reliable, " + str(info["noisy"]) + " noisy)",
        "color": color_for(type_group),
        "solid": info["solid"],
        "hollow": info["hollow"],
        "median": info["typical"],
    })
draw_strips(ax, groups, False)
ax.set_title("Gross yield by property type", loc="left", fontsize=10)
ax.set_xlabel("Gross yield in percent (12 x monthly rent / price)")
add_legend(fig, "noisy group (under 20 listings on one side)")
fig.tight_layout(rect=(0, 0.1, 1, 1))
save_chart(fig, "overview_yield.png")
plt.show()

# %%
# Insights for yield, generated from the numbers.
lines = [
    "- **Typical yield.** The median of " + str(len(reliable_all)) + " reliable groups is "
    + format_half_up(float(reliable_all["gross_yield_percent"].median()), 2) + " percent. "
    + str(len(yields) - len(reliable_all)) + " further groups have 10 to 19 listings on one side, are noisy and are not ranked.",
    "- **Extremes.** Highest reliable group: " + str(high_row["area"]) + " " + str(high_row["type_group"]) + " at "
    + format_half_up(float(high_row["gross_yield_percent"]), 2) + " percent. Lowest: " + str(low_row["area"]) + " "
    + str(low_row["type_group"]) + " at " + format_half_up(float(low_row["gross_yield_percent"]), 2) + " percent.",
    "- **Formula check.** The yield column matches 12 x rent / price in all " + str(len(yields))
    + " groups (largest gap " + format_half_up(yield_gap, 3) + " points). Rent is treated as monthly, which is inferred.",
]
few = []
for type_group, info in yield_groups.items():
    if info["reliable"] < MIN_GROUP_SIZE:
        few.append(type_group + " (" + str(info["reliable"]) + " reliable)")
if len(few) > 0:
    lines.append("- **Not compared** (fewer than " + str(MIN_GROUP_SIZE) + " reliable groups): " + ", ".join(few) + ".")
display(Markdown("\n".join(lines)))

# %% [markdown]
# ## 3. Growth since 2018-19
# The ratio is the 2026 median price per sq yd divided by the 2018-19 median in the same place,
# property type and purpose. 1.0 means no change. Solid dots have medium or high confidence,
# hollow dots have low confidence. Only flat, house and portion exist in the 2018-19 file.

# %%
# Table: typical place ratio per purpose and property type.
rows = []
for purpose in ["sale", "rent"]:
    info = growth_groups[purpose]
    rows.append([purpose, "all compared types", str(info["places"]), format_half_up(info["typical"], 2) + "x", "", ""])
    for type_group, type_info in info["by_type"].items():
        if type_info["places"] >= MIN_GROUP_SIZE:
            rows.append([purpose, type_group, str(type_info["places"]), format_half_up(type_info["typical"], 2) + "x",
                         format_half_up(type_info["lowest"], 2) + "x", format_half_up(type_info["highest"], 2) + "x"])
display(Markdown(markdown_table(["Purpose", "Type", "Places", "Typical ratio", "Lowest place", "Highest place"], rows)))

# %%
# Chart 3: growth ratio by property type.
fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
for ax, purpose in zip(axes, ["sale", "rent"]):
    groups = []
    for type_group, type_info in growth_groups[purpose]["by_type"].items():
        if type_info["places"] >= MIN_GROUP_SIZE:
            groups.append({
                "label": type_group + " (" + str(type_info["places"]) + " places)",
                "color": color_for(type_group),
                "solid": type_info["solid"],
                "hollow": type_info["hollow"],
                "median": type_info["typical"],
            })
    draw_strips(ax, groups, False)
    ax.axvline(1.0, color="#999999", linestyle=":", linewidth=1)
    ax.set_title(purpose.title() + ": 2026 over 2018-19", loc="left", fontsize=10)
    ax.set_xlabel("Ratio of the median price per sq yd (1.0 = no change)")
add_legend(fig, "low confidence place")
fig.tight_layout(rect=(0, 0.08, 1, 1))
save_chart(fig, "overview_growth.png")
plt.show()

# %%
# Insights for growth, generated from the numbers.
lines = []
for purpose, title in [("sale", "Sale prices"), ("rent", "Rents")]:
    info = growth_groups[purpose]
    parts = []
    for type_group, type_info in info["by_type"].items():
        if type_info["places"] >= MIN_GROUP_SIZE:
            parts.append(type_group + " " + format_half_up(type_info["typical"], 2) + "x (" + str(type_info["places"]) + " places)")
    lines.append(
        "- **" + title + ": typical place.** The median of " + str(info["places"]) + " place ratios is "
        + format_half_up(info["typical"], 2) + "x, so the typical asking level per sq yd is "
        + format_half_up((info["typical"] - 1) * 100, 0) + " percent above 2018-19. Over about " + str(YEARS_BETWEEN)
        + " years that is roughly " + format_half_up(yearly_rate(info["typical"]), 0)
        + " percent a year in nominal PKR. By type: " + ", ".join(parts) + ".")
    lines.append(
        "- **" + title + ": confidence.** high " + str(info["counts"]["high"]) + ", medium "
        + str(info["counts"]["medium"]) + ", low " + str(info["counts"]["low"]) + ". Low confidence places are shown hollow and never ranked.")
if len(paired) >= MIN_PAIRS:
    rent_higher = int((paired["ratio_rent"] > paired["ratio_sale"]).sum())
    pair_ratio = float((paired["ratio_rent"] / paired["ratio_sale"]).median())
    lines.append(
        "- **Rent compared with price.** In " + str(len(paired)) + " place and type pairs with both ratios, the rent ratio is larger than the sale ratio in "
        + str(rent_higher) + ". The median of rent ratio divided by sale ratio is " + format_half_up(pair_ratio, 2)
        + ". If the rent period is the same in both files, rents rose more than prices and gross yields rose.")
display(Markdown("\n".join(lines)))

# %% [markdown]
# ## Limits
# - All numbers are asking prices and asking rents, not sale prices. The 2026 file is one scrape
#   (2026-12-08) of Zameen.com listings collected by a friend. Its license is unverified, so
#   the README says so and raw data is never committed.
# - Rent is treated as monthly. This is inferred from yield checks and not confirmed.
# - The tables only hold groups with enough listings (30 or more for prices, 10 or more sale
#   and 10 or more rent for yield). Small areas are missing, wide areas (Gadap Town, SITE, Bin
#   Qasim Town, Port Qasim, University Road) are left out, and commercial plots are left out of
#   the plot statistics.
# - A typical area is the median of area medians. It is not a city-wide median.
# - Yield groups with 10 to 19 listings on one side are noisy and are not ranked.
# - Growth compares asking prices in nominal PKR. The 2018-19 file has no plots and no age or
#   quality information. Intervals show sampling noise only and ignore repeated listings.
#   Rent ratios assume the same rent period in both files. The yearly rate only translates
#   the ratio, it is not a trend.
#
# ## Where to go next
# Notebook `02_area_prices` shows every area, `03_yield_value` ranks yield and value, and
# `04_growth_story` shows growth by place with confidence intervals.