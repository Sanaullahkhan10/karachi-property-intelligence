# %% [markdown]
# # 05 Models and explanations (2026)
#
# **Question:** how well can the models price a listing in a Karachi area they have never seen,
# how wide are the price ranges they give, and what does the model use to decide?
#
# **Data:** the committed result tables in `reports/` (accuracy, tuning, interval coverage, SHAP
# importance and SHAP direction). They hold errors, coverage and feature level numbers only, no
# listing rows. The models predict the total asking price (sale) or the asking rent per month
# (rent, inferred to be monthly) of one listing, in PKR.
#
# **How to read the errors**
# - The error of one listing is |predicted - actual| / actual. The *median* is the middle
#   listing, so a few extreme prices do not dominate. "Within 20 percent" is the share of
#   listings with an error of at most 20 percent.
# - *Seen* scores use random folds, so an area (and sometimes a repeated listing of the same
#   home) can sit in both the training and the test data. *Unseen* scores hold out whole areas,
#   which is the honest test for a new neighbourhood. The headline numbers are the unseen ones.
# - *Checked* listings passed the price check against a reference group of their area.
#   *Not checked* listings had no such reference group, so their price was never verified.
#   They are reported apart.
# - The baseline applies the median price per sq yd of the same area and type to the size of
#   the listing. A model is only useful if it beats this simple rule.
#
# **Limits**
# - Asking prices from one scrape (2026-12-08), not final sale prices.
# - SHAP numbers describe how the model behaves, not why prices differ. Features that move
#   together (size, bedrooms, bathrooms) share the credit.

# %%
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from IPython.display import Markdown, display
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

# %%
# The notebook runs in its own folder, so go up until the project folder is found.
ROOT = Path.cwd()
while not (ROOT / "pytest.ini").exists():
    if ROOT == ROOT.parent:
        raise FileNotFoundError("project folder not found")
    ROOT = ROOT.parent

sys.path.insert(0, str(ROOT / "src"))
from format_utils import format_half_up, round_frame

REPORT_FOLDER = ROOT / "reports"
FIGURE_FOLDER = REPORT_FOLDER / "figures"
FAMILIES = ["sale_home", "rent_home", "sale_plot"]
FAMILY_TITLES = {
    "sale_home": "Sale, homes",
    "rent_home": "Rent, homes",
    "sale_plot": "Sale, plots",
}
MODEL_ORDER = [
    "baseline", "hist_gradient_boosting", "hist_gradient_boosting_tuned", "random_forest",
]
MODEL_NAMES = {
    "baseline": "Baseline",
    "hist_gradient_boosting": "Boosting",
    "hist_gradient_boosting_tuned": "Boosting, tuned",
    "random_forest": "Random forest (chosen)",
}
MODEL_COLORS = {
    "baseline": "#9a9a9a",
    "hist_gradient_boosting": "#9dbfe3",
    "hist_gradient_boosting_tuned": "#5b8fc9",
    "random_forest": "#1f4e8c",
}
BLUE = "#2b6cb0"
ORANGE = "#dd8452"
GRAY = "#9a9a9a"
LOCATION_FEATURES = ["latitude", "longitude", "dist_centre_km"]
CHOSEN_METHOD = "segment_status"
TOP_IMPORTANCE = 8
TOP_DIRECTION = 4
NOISE_GAP = 0.5

METRIC_COLUMNS = [
    "family", "scheme", "model", "subset", "rows", "mae_pkr", "mape_percent",
    "median_ape_percent", "within_20_percent",
]
TABLE_COLUMNS = {
    "baseline_metrics": [
        "family", "scheme", "subset", "rows", "mae_pkr", "mape_percent",
        "median_ape_percent", "within_20_percent",
    ],
    "model_metrics": METRIC_COLUMNS,
    "tuned_metrics": METRIC_COLUMNS,
    "interval_coverage": [
        "family", "method", "level_percent", "group_type", "group", "rows",
        "coverage_percent", "median_width_percent",
    ],
    "shap_importance": [
        "family", "feature", "rank", "mean_abs_shap", "share_percent",
        "typical_effect_percent", "rows_explained",
    ],
    "shap_direction": [
        "family", "feature", "band", "band_order", "rows", "sample_rows",
        "mean_push_percent", "feature_rows_shown_percent",
    ],
}
TABLE_KEYS = {
    "baseline_metrics": ["family", "scheme", "subset"],
    "model_metrics": ["family", "scheme", "model", "subset"],
    "tuned_metrics": ["family", "scheme", "model", "subset"],
    "interval_coverage": ["family", "method", "level_percent", "group_type", "group"],
    "shap_importance": ["family", "feature"],
    "shap_direction": ["family", "feature", "band"],
}
TEXT_TABLES = ["interval_coverage", "shap_direction"]

tables = {}
for table_name, columns in TABLE_COLUMNS.items():
    table = pd.read_csv(
        REPORT_FOLDER / (table_name + ".csv"),
        keep_default_na=table_name not in TEXT_TABLES,
    )
    if list(table.columns) != columns:
        raise ValueError("unexpected columns in " + table_name)
    if table.duplicated(subset=TABLE_KEYS[table_name]).any():
        raise ValueError("the same key appears twice in " + table_name)
    tables[table_name] = table
    print(table_name + ": " + str(len(table)) + " rows")

CHARTS = []
failed_checks = []


# %%
def check(name, ok):
    # Print one check line. A failed check is counted and stops the commit.
    if ok:
        print("CHECK ok: " + name)
    else:
        print("CHECK FAILED: " + name)
        failed_checks.append(name)


def value_of(table, column, **filters):
    # Return one number from the single row that matches all filters.
    part = table
    for filter_name, wanted in filters.items():
        part = part[part[filter_name] == wanted]
    if len(part) != 1:
        raise ValueError("expected one row for " + str(filters) + ", found " + str(len(part)))
    return float(part[column].iloc[0])


def pct(value, digits=1):
    # Format a percent number, for example 17.2%.
    return format_half_up(value, digits) + "%"


def signed_pct(value):
    # Format a push on the price with one decimal (the precision of the table), e.g. +39.4%.
    text = format_half_up(value, 1)
    if not text.startswith("-"):
        text = "+" + text
    return text + "%"


def signed_points(value):
    # Format a change in percentage points with one decimal, for example +1.2.
    text = format_half_up(value, 1)
    if not text.startswith("-"):
        text = "+" + text
    return text


def shown_name(name):
    # Direction tables show the area in sq yd, not as a log value.
    if name.startswith("log_"):
        return name[len("log_"):]
    return name


def show_markdown(text):
    # Show text as formatted markdown in the notebook output.
    display(Markdown(text))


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


def accuracy_value(model, family, scheme, subset, column):
    # The baseline comes from model_metrics, the other three from tuned_metrics (one method).
    if model == "baseline":
        table = tables["model_metrics"]
    else:
        table = tables["tuned_metrics"]
    return value_of(
        table, column, family=family, scheme=scheme, model=model, subset=subset
    )


# %% [markdown]
# ## Consistency checks
#
# The result tables were written by different scripts. Before using them, check that the
# numbers they share agree.

# %%
# Check 1: the baseline rows are the same in two tables.
baseline_gap = 0.0
for row in tables["baseline_metrics"].to_dict("records"):
    other = value_of(
        tables["model_metrics"], "median_ape_percent",
        family=row["family"], scheme=row["scheme"], model="baseline", subset=row["subset"],
    )
    baseline_gap = max(baseline_gap, abs(other - row["median_ape_percent"]))
check(
    "baseline rows agree in baseline_metrics and model_metrics (largest gap "
    + format_half_up(baseline_gap, 3) + " points)",
    baseline_gap <= 0.06,
)

# Check 2: the forest rows of the tuned table equal the model table. The rent_home rows
# are left out because the tuned table still uses the older feature set (shown below).
for family in ["sale_home", "sale_plot"]:
    forest_gap = 0.0
    for scheme in ["seen", "unseen"]:
        for subset in ["checked", "not_checked"]:
            in_tuned = accuracy_value("random_forest", family, scheme, subset, "median_ape_percent")
            in_model = value_of(
                tables["model_metrics"], "median_ape_percent",
                family=family, scheme=scheme, model="random_forest", subset=subset,
            )
            forest_gap = max(forest_gap, abs(in_tuned - in_model))
    check(
        family + ": forest rows agree in tuned_metrics and model_metrics (largest gap "
        + format_half_up(forest_gap, 3) + " points)",
        forest_gap <= 0.06,
    )

# Check 3: the SHAP shares of every family add up to 100.
for family in FAMILIES:
    share_total = tables["shap_importance"].query("family == @family")["share_percent"].sum()
    check(
        family + ": SHAP shares add up to 100 (total " + format_half_up(share_total, 2) + ")",
        abs(share_total - 100) <= 0.1,
    )

# Check 4: every feature of the direction table is a feature of the importance table.
for family in FAMILIES:
    importance_names = {
        shown_name(name)
        for name in tables["shap_importance"].query("family == @family")["feature"]
    }
    direction_names = set(tables["shap_direction"].query("family == @family")["feature"])
    check(family + ": direction features are known features", direction_names <= importance_names)

# %% [markdown]
# ## 1. Accuracy on new areas
#
# The chart compares the baseline with three models on **unseen** areas and **checked**
# listings. Lower is better. The random forest is the chosen model.

# %%
# One table with the four models, both schemes and both listing groups.
accuracy_rows = []
for family in FAMILIES:
    for model in MODEL_ORDER:
        for scheme in ["seen", "unseen"]:
            for subset in ["checked", "not_checked"]:
                accuracy_rows.append({
                    "family": family,
                    "model": MODEL_NAMES[model],
                    "scheme": scheme,
                    "subset": subset,
                    "listings": int(accuracy_value(model, family, scheme, subset, "rows")),
                    "median_error_percent": accuracy_value(
                        model, family, scheme, subset, "median_ape_percent"),
                    "within_20_percent": accuracy_value(
                        model, family, scheme, subset, "within_20_percent"),
                })
accuracy = pd.DataFrame(accuracy_rows)
unseen_checked = accuracy[(accuracy["scheme"] == "unseen") & (accuracy["subset"] == "checked")]
print("Unseen areas, checked listings")
print(round_frame(unseen_checked.drop(columns=["scheme", "subset"]), 1).to_string(index=False))

# %%
# Short text for every family, built from the numbers.
lines = []
for family in FAMILIES:
    errors = {}
    for model in MODEL_ORDER:
        errors[model] = accuracy_value(model, family, "unseen", "checked", "median_ape_percent")
    best_model = min(errors, key=errors.get)
    forest = errors["random_forest"]
    baseline_error = errors["baseline"]
    within = accuracy_value("random_forest", family, "unseen", "checked", "within_20_percent")
    not_checked = accuracy_value(
        "random_forest", family, "unseen", "not_checked", "median_ape_percent")
    # Compare the forest with the baseline (the model must be lower to be useful).
    if forest < baseline_error:
        versus_baseline = format_half_up(baseline_error - forest, 1) + " points lower"
    else:
        versus_baseline = (
            format_half_up(forest - baseline_error, 1) + " points higher, so it does not beat it"
        )
    text = (
        "- **" + FAMILY_TITLES[family] + ":** on new areas the random forest has a median error of "
        + pct(forest) + " (baseline " + pct(baseline_error) + ", " + versus_baseline + "). "
        + pct(within) + " of checked listings are priced within 20 percent. "
    )
    # Compare the forest with the most accurate of the four models.
    gap = forest - errors[best_model]
    if best_model == "random_forest":
        text += "It is also the most accurate of the four models. "
    elif gap < 0.05:
        text += "It ties with " + MODEL_NAMES[best_model] + ". "
    else:
        text += (
            MODEL_NAMES[best_model] + " is " + format_half_up(gap, 1)
            + " points more accurate. "
        )
        if gap <= NOISE_GAP:
            text += "A gap this small can be fold noise. "
    text += (
        "Listings the price check could not verify (not checked) have a median error of "
        + pct(not_checked) + "."
    )
    lines.append(text)
show_markdown("\n".join(lines))

# %%
# Chart 1: median error on new areas, one panel per family.
fig, axes = plt.subplots(1, 3, figsize=(14, 3.8), sharey=True)
chart_order = list(reversed(MODEL_ORDER))
for index, family in enumerate(FAMILIES):
    ax = axes[index]
    values = []
    for model in chart_order:
        values.append(accuracy_value(model, family, "unseen", "checked", "median_ape_percent"))
    colors = [MODEL_COLORS[model] for model in chart_order]
    ax.barh(range(len(chart_order)), values, color=colors)
    for position, value in enumerate(values):
        ax.text(value, position, " " + pct(value), va="center", fontsize=9)
    ax.set_yticks(range(len(chart_order)))
    ax.set_yticklabels([MODEL_NAMES[model] for model in chart_order])
    ax.set_xlim(0, max(values) * 1.25)
    ax.set_title(FAMILY_TITLES[family])
    ax.set_xlabel("Median error on new areas (%), lower is better")
    tidy_axes(ax, "x")
fig.tight_layout()
save_chart(fig, "model_accuracy_unseen.png")
plt.show()

# %% [markdown]
# ### Listings that were not checked
#
# For these listings no reference group of the same area and type was available, so the price
# check could not tell whether the asking price itself is plausible.

# %%
not_checked_rows = []
for family in FAMILIES:
    for subset in ["checked", "not_checked"]:
        not_checked_rows.append({
            "family": family,
            "subset": subset,
            "listings": int(accuracy_value(
                "random_forest", family, "unseen", subset, "rows")),
            "median_error_percent": accuracy_value(
                "random_forest", family, "unseen", subset, "median_ape_percent"),
            "within_20_percent": accuracy_value(
                "random_forest", family, "unseen", subset, "within_20_percent"),
        })
print("Random forest on new areas")
print(round_frame(pd.DataFrame(not_checked_rows), 1).to_string(index=False))

# %%
# The rent_home rows of the tuned table use the older feature set (before years_to_completion
# was dropped), so show how far they are from the final forest in the model table.
rent_in_tuned = accuracy_value(
    "random_forest", "rent_home", "unseen", "checked", "median_ape_percent")
rent_in_model = value_of(
    tables["model_metrics"], "median_ape_percent",
    family="rent_home", scheme="unseen", model="random_forest", subset="checked",
)
show_markdown(
    "*Note on rent homes:* the tuned table still uses the feature set from before the column "
    "`years_to_completion` was dropped from the rent features (9 suspicious rows). For the "
    "random forest on new areas the tuned table gives " + pct(rent_in_tuned, 2)
    + " and the final model table gives " + pct(rent_in_model, 2) + "."
)

# %% [markdown]
# ## 2. Seen and unseen scores
#
# Seen scores are lower than unseen scores. Two things can explain this: repeated listings of the
# same home in the training and the test data, and areas that appear in both. The table below
# removes the repeated listings from both schemes to separate the two. Unseen scores hold out
# whole areas, so they are the honest numbers.

# %%
SCENARIOS = [
    ("seen", "checked", "Seen areas", GRAY),
    ("seen", "checked_no_repeats", "Seen areas, repeats removed", "#c9c9c9"),
    ("unseen", "checked", "New areas", "#5b8fc9"),
    ("unseen", "checked_no_repeats", "New areas, repeats removed", "#1f4e8c"),
]
scenario_rows = []
for family in FAMILIES:
    for scheme, subset, label, _ in SCENARIOS:
        scenario_rows.append({
            "family": family,
            "scenario": label,
            "listings": int(accuracy_value("random_forest", family, scheme, subset, "rows")),
            "median_error_percent": accuracy_value(
                "random_forest", family, scheme, subset, "median_ape_percent"),
        })
scenarios = pd.DataFrame(scenario_rows)
print("Random forest, checked listings")
print(round_frame(scenarios, 1).to_string(index=False))

# %%
# Short text built from the numbers.
lines = []
seen_changes = []
unseen_changes = []
area_gaps = []
for family in FAMILIES:
    seen = accuracy_value("random_forest", family, "seen", "checked", "median_ape_percent")
    seen_clean = accuracy_value(
        "random_forest", family, "seen", "checked_no_repeats", "median_ape_percent")
    unseen = accuracy_value("random_forest", family, "unseen", "checked", "median_ape_percent")
    unseen_clean = accuracy_value(
        "random_forest", family, "unseen", "checked_no_repeats", "median_ape_percent")
    seen_changes.append(seen_clean - seen)
    unseen_changes.append(unseen_clean - unseen)
    area_gaps.append(unseen_clean - seen_clean)
    lines.append(
        "- **" + FAMILY_TITLES[family] + ":** seen areas " + pct(seen) + " ("
        + pct(seen_clean) + " without repeated listings), new areas " + pct(unseen) + " ("
        + pct(unseen_clean) + " without repeated listings)."
    )
lines.append("")
lines.append(
    "Removing repeated listings changes the seen error by "
    + signed_points(min(seen_changes)) + " to " + signed_points(max(seen_changes))
    + " points and the new-area error by " + signed_points(min(unseen_changes)) + " to "
    + signed_points(max(unseen_changes)) + " points. With repeated listings removed from both, "
    "the new-area error minus the seen error is " + signed_points(min(area_gaps)) + " to "
    + signed_points(max(area_gaps)) + " points."
)
show_markdown("\n".join(lines))

# %%
# Chart 2: seen and unseen, with and without repeated listings, for the random forest.
fig, ax = plt.subplots(figsize=(10, 4.4))
bar_width = 0.2
for scenario_index, (scheme, subset, label, color) in enumerate(SCENARIOS):
    positions = []
    values = []
    for family_index, family in enumerate(FAMILIES):
        positions.append(family_index + (scenario_index - 1.5) * bar_width)
        values.append(
            accuracy_value("random_forest", family, scheme, subset, "median_ape_percent"))
    ax.bar(positions, values, width=bar_width, color=color, label=label)
    for position, value in zip(positions, values, strict=True):
        ax.text(position, value, pct(value, 1), ha="center", va="bottom", fontsize=8)
ax.set_xticks(range(len(FAMILIES)))
ax.set_xticklabels([FAMILY_TITLES[family] for family in FAMILIES])
ax.set_ylabel("Median error (%), lower is better")
ax.margins(y=0.25)
ax.legend(frameon=False, loc="upper left", ncol=2)
tidy_axes(ax, "y")
fig.tight_layout()
save_chart(fig, "model_seen_vs_unseen.png")
plt.show()

# %% [markdown]
# ## 3. How reliable are the price ranges?
#
# Each prediction comes with a range. An 80 percent range should contain the true price for
# about 80 percent of listings. The table shows how often it did, measured on out-of-fold
# errors of other folds. The *width* is the range (upper minus lower) as a percent of the
# predicted price: a width of 100 means the range is as wide as the prediction itself. The
# grouping of the ranges (property type and check status) was chosen on the same out-of-fold
# data, so the gaps are slightly optimistic.

# %%
LEVELS = [80, 90]
SUBSETS = ["checked", "not_checked"]
coverage_rows = []
for family in FAMILIES:
    for subset in SUBSETS:
        for level in LEVELS:
            filters = {
                "family": family, "method": CHOSEN_METHOD, "level_percent": level,
                "group_type": "subset", "group": subset,
            }
            coverage_rows.append({
                "family": family,
                "listings_group": subset,
                "level": level,
                "listings": int(value_of(tables["interval_coverage"], "rows", **filters)),
                "coverage_percent": value_of(
                    tables["interval_coverage"], "coverage_percent", **filters),
                "median_width_percent": value_of(
                    tables["interval_coverage"], "median_width_percent", **filters),
            })
coverage = pd.DataFrame(coverage_rows)
print("Range coverage and width, grouping: " + CHOSEN_METHOD)
print(round_frame(coverage, 1).to_string(index=False))


def coverage_value(family, subset, level, column):
    # Return one number of the coverage table.
    part = coverage[
        (coverage["family"] == family)
        & (coverage["listings_group"] == subset)
        & (coverage["level"] == level)
    ]
    return float(part[column].iloc[0])


def width_range_text(part):
    # Describe the widths of some groups as "low to high percent".
    return (
        format_half_up(part["median_width_percent"].min(), 0) + " to "
        + format_half_up(part["median_width_percent"].max(), 0) + " percent"
    )


# %%
# Short text built from the numbers.
lines = []
for level in LEVELS:
    part = coverage[coverage["level"] == level]
    low = part.loc[part["coverage_percent"].idxmin()]
    high = part.loc[part["coverage_percent"].idxmax()]
    below = int((part["coverage_percent"] < level).sum())
    lines.append(
        "- **" + str(level) + " percent ranges:** coverage runs from "
        + pct(low["coverage_percent"]) + " (" + FAMILY_TITLES[low["family"]] + ", "
        + low["listings_group"].replace("_", " ") + ") to " + pct(high["coverage_percent"])
        + " (" + FAMILY_TITLES[high["family"]] + ", " + high["listings_group"].replace("_", " ")
        + ") and is below the target in " + str(below) + " of " + str(len(part)) + " groups. "
        "The median width is " + width_range_text(part[part["listings_group"] == "checked"])
        + " of the predicted price for checked listings and "
        + width_range_text(part[part["listings_group"] == "not_checked"])
        + " for listings that were not checked."
    )
show_markdown("\n".join(lines))

# %%
# Chart 3: measured coverage against the target level (left) and the width of the ranges (right).
cells = []
for family in FAMILIES:
    for subset in SUBSETS:
        cells.append((family, subset))
fig, (ax, width_ax) = plt.subplots(1, 2, figsize=(14, 4.6), sharey=True)
for index, (family, subset) in enumerate(cells):
    y_position = len(cells) - 1 - index
    for level, color, marker, offset in [(80, BLUE, "o", 0.17), (90, ORANGE, "s", -0.17)]:
        value = coverage_value(family, subset, level, "coverage_percent")
        ax.scatter(value, y_position, color=color, marker=marker, s=70, zorder=3)
        ax.text(value, y_position + 0.22, format_half_up(value, 1), ha="center", fontsize=8)
        width = coverage_value(family, subset, level, "median_width_percent")
        width_ax.barh(y_position + offset, width, height=0.3, color=color)
        width_ax.text(
            width, y_position + offset, " " + format_half_up(width, 0) + "%",
            va="center", fontsize=8,
        )
ax.axvline(80, color=BLUE, linestyle="--", linewidth=1)
ax.axvline(90, color=ORANGE, linestyle="--", linewidth=1)
ax.set_yticks(range(len(cells)))
ax.set_yticklabels([
    FAMILY_TITLES[family] + ": " + subset.replace("_", " ")
    for family, subset in reversed(cells)
])
ax.set_xlim(70, 95)
ax.set_ylim(-0.6, len(cells) - 0.3)
ax.set_xlabel("Share of true prices inside the range (%), dashed line = target")
fig.legend(
    handles=[
        Line2D([0], [0], marker="o", color="w", markerfacecolor=BLUE, markersize=9,
               label="80 percent range"),
        Line2D([0], [0], marker="s", color="w", markerfacecolor=ORANGE, markersize=9,
               label="90 percent range"),
    ],
    loc="lower center", ncol=2, frameon=False,
)
tidy_axes(ax, "x")
width_ax.set_xlim(0, coverage["median_width_percent"].max() * 1.15)
width_ax.set_xlabel("Median width of the range (% of the predicted price)")
tidy_axes(width_ax, "x")
fig.tight_layout(rect=(0, 0.07, 1, 1))
save_chart(fig, "interval_coverage.png")
plt.show()

# %% [markdown]
# ## 4. What the model uses
#
# SHAP splits every prediction into pushes by feature. The importance is the average size of
# these pushes. Latitude, longitude and the distance to the centre all describe the location,
# so the chart colours them alike and the text adds them up.

# %%
importance = tables["shap_importance"]
GROUPS = [
    ("location (latitude, longitude and distance to the centre together)", LOCATION_FEATURES),
    ("area size", ["log_area_sq_yd"]),
    ("bedrooms and bathrooms", ["bedrooms", "bathrooms"]),
]
lines = []
for family in FAMILIES:
    shares = importance[importance["family"] == family].set_index("feature")["share_percent"]
    pieces = []
    for label, names in GROUPS:
        present = [name for name in names if name in shares.index]
        if present:
            pieces.append(label + " " + pct(sum(shares[name] for name in present)))
    lines.append("- **" + FAMILY_TITLES[family] + ":** " + "; ".join(pieces) + ".")
show_markdown("\n".join(lines))

# %%
# Chart 4: top features per family, location features in orange.
fig, axes = plt.subplots(1, 3, figsize=(15, 4.4))
for index, family in enumerate(FAMILIES):
    ax = axes[index]
    part = importance[importance["family"] == family].sort_values("rank").head(TOP_IMPORTANCE)
    part = part.iloc[::-1]
    colors = [ORANGE if name in LOCATION_FEATURES else BLUE for name in part["feature"]]
    values = list(part["share_percent"])
    ax.barh(range(len(part)), values, color=colors)
    for position, value in enumerate(values):
        ax.text(value, position, " " + pct(value), va="center", fontsize=8)
    ax.set_yticks(range(len(part)))
    ax.set_yticklabels([shown_name(name) for name in part["feature"]])
    ax.set_xlim(0, max(values) * 1.22)
    ax.set_title(FAMILY_TITLES[family])
    ax.set_xlabel("Share of SHAP importance (%)")
    tidy_axes(ax, "x")
fig.legend(
    handles=[
        Patch(color=ORANGE, label="location feature"),
        Patch(color=BLUE, label="other feature"),
    ],
    loc="lower center", ncol=2, frameon=False,
)
fig.tight_layout(rect=(0, 0.07, 1, 1))
save_chart(fig, "shap_importance.png")
plt.show()

# %% [markdown]
# ## 5. Which way does each feature push the price?
#
# Each bar is the average push of one band of a feature on the predicted price: +20 percent
# means listings in this band are priced 20 percent above the model's average prediction
# because of this feature. Bands with fewer than 30 explained listings are not shown.
# Latitude and longitude have no bands, because one coordinate alone says little.

# %%
direction = tables["shap_direction"]


def direction_features(family):
    # The most important features of a family that have a direction table.
    ranked = importance[importance["family"] == family].sort_values("rank")
    available = set(direction[direction["family"] == family]["feature"])
    names = []
    for raw_name in ranked["feature"]:
        feature = shown_name(raw_name)
        if feature in available:
            names.append(feature)
    return names[:TOP_DIRECTION]


def draw_direction(family):
    # Draw the band bars of the top features of one family (2 by 2 panels).
    features = direction_features(family)
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.6))
    panels = list(axes.flatten())
    for index, ax in enumerate(panels):
        if index >= len(features):
            ax.axis("off")
            continue
        part = direction[
            (direction["family"] == family) & (direction["feature"] == features[index])
        ].sort_values("band_order")
        bands = list(part["band"])
        pushes = list(part["mean_push_percent"])
        colors = [BLUE if push >= 0 else ORANGE for push in pushes]
        ax.bar(range(len(bands)), pushes, color=colors)
        ax.axhline(0, color="#444444", linewidth=0.8)
        for position, push in enumerate(pushes):
            vertical = "bottom" if push >= 0 else "top"
            ax.text(position, push, signed_pct(push), ha="center", va=vertical, fontsize=8)
        ax.set_xticks(range(len(bands)))
        ax.set_xticklabels(bands, rotation=30, ha="right")
        ax.set_title(features[index])
        ax.set_ylabel("Average push on the price (%)")
        ax.margins(y=0.15)
        tidy_axes(ax, "y")
    fig.suptitle(FAMILY_TITLES[family] + ": push of each feature band on the predicted price")
    fig.tight_layout()
    save_chart(fig, "shap_direction_" + family + ".png")
    plt.show()


# %%
# Short text: the lowest and the highest band of every shown feature.
lines = []
for family in FAMILIES:
    lines.append("**" + FAMILY_TITLES[family] + "**")
    for feature in direction_features(family):
        part = direction[(direction["family"] == family) & (direction["feature"] == feature)]
        lowest = part.loc[part["mean_push_percent"].idxmin()]
        highest = part.loc[part["mean_push_percent"].idxmax()]
        lines.append(
            "- " + feature + ": lowest push " + signed_pct(lowest["mean_push_percent"])
            + " (" + lowest["band"] + "), highest push "
            + signed_pct(highest["mean_push_percent"]) + " (" + highest["band"] + ")."
        )
    lines.append("")
show_markdown("\n".join(lines))

# %%
# Listings with a missing value get their own band. Show them, because a push from a missing
# value reflects how listings are written, not a real feature of the home.
missing_bands = direction[direction["band"] == "missing"]
lines = []
for family in FAMILIES:
    part = missing_bands[missing_bands["family"] == family]
    pieces = []
    for row in part.to_dict("records"):
        pieces.append(row["feature"] + " " + signed_pct(row["mean_push_percent"]))
    if pieces:
        lines.append("- **" + FAMILY_TITLES[family] + ":** " + ", ".join(pieces) + ".")
if lines:
    show_markdown(
        "Push of listings where the value is missing (shown only when the band has 30 or more "
        "listings):\n\n" + "\n".join(lines)
    )

# %%
draw_direction("sale_home")

# %%
draw_direction("rent_home")

# %%
draw_direction("sale_plot")

# %% [markdown]
# ## Summary of the limits
#
# - Errors are measured on asking prices of one scrape, so they describe how well the model
#   copies the market's asking behaviour, not how well it predicts a final sale price.
# - Unseen-area errors are the honest numbers. Seen-area errors are better because areas and
#   repeated listings are in both the training and the test data.
# - Listings without a reference group (not checked) are less reliable and are reported apart.
# - The price ranges come close to their target coverage, but they are wide (section 3 gives
#   the width). A wide range is the price of covering the true price at the target rate.
# - SHAP shows how the model uses its inputs. It does not prove that a feature causes a price.
#   Missing values can carry a push because of how listings are written.
# - Direction tables and importance use a fixed sample of 1,500 listings per family.

# %%
# Check that every chart file was saved.
for chart_name in CHARTS:
    if not (FIGURE_FOLDER / chart_name).exists():
        raise FileNotFoundError(chart_name)
print("saved " + str(len(CHARTS)) + " charts in reports/figures")
print("failed checks: " + str(len(failed_checks)))
