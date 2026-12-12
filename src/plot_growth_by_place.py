"""Step 3.12: charts of the place growth ratios with intervals.

Input: data/processed/growth_by_place.csv (step 3.10). Output: one chart per
purpose in reports/figures. Dot = ratio of the median price per sq yd (2026 vs
2018-19), bar = 95 percent bootstrap interval, marker fill = confidence label.
The charts hold place names and numbers only.
"""

import sys

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.lines import Line2D

from format_utils import format_half_up
from growth_utils import display_place

plt.switch_backend("Agg")   # draw to files only, no window

FILE_INPUT = "data/processed/growth_by_place.csv"
FIGURE_FOLDER = "reports/figures"
REPORT_FILE = ".notes/plot_growth_output.txt"

PURPOSES = ["sale", "rent"]
FIGURE_WIDTH = 9          # inches
ROW_HEIGHT = 0.3          # inches per place
DPI = 150
MIN_IMAGE_WIDTH = 1000    # pixels
SHORT_WORD = 4            # words up to this length are listed for a capital letters check
BAR_COLOR = "#1f4e79"
TYPICAL_COLOR = "#b5651d"
# Marker face by confidence: dark = high, light = medium, empty = low
FACE_COLORS = {"high": "#1f4e79", "medium": "#8fb3d9", "low": "white"}
FOOTNOTE = ("Dot = ratio of the two medians. Bar = 95 percent bootstrap interval (sampling noise only).\n"
            "Nominal asking prices. Places with 30+ clean listings of that type in both snapshots.")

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


def draw_chart(rows, purpose, path):
    """Draw one dot and interval chart, save it and return what was drawn."""
    # Plot from the bottom up, so the highest ratio ends at the top
    rows = rows.sort_values("ratio", ascending=True).reset_index(drop=True)
    places = [display_place(place) for place in rows["place_key"]]
    labels = [f"{place} ({type_name})" for place, type_name in zip(places, rows["type_group"])]
    positions = list(range(len(rows)))
    typical = float(rows["typical_ratio"].iloc[0])

    fig, ax = plt.subplots(figsize=(FIGURE_WIDTH, ROW_HEIGHT * len(rows) + 2.2))

    # Reference lines, interval bars, then the dots on top
    ax.axvline(1.0, color="grey", linestyle=":", linewidth=1, zorder=1)
    ax.axvline(typical, color=TYPICAL_COLOR, linestyle="--", linewidth=1.2, zorder=1)
    ax.hlines(positions, rows["ci_low"], rows["ci_high"], color=BAR_COLOR, linewidth=1.6, zorder=2)
    faces = [FACE_COLORS[label] for label in rows["confidence"]]
    scatter = ax.scatter(rows["ratio"], positions, s=38, facecolors=faces,
                         edgecolors=BAR_COLOR, linewidths=1.2, zorder=3)

    # Axes and text
    ax.set_yticks(positions)
    ax.set_yticklabels(labels, fontsize=8.5)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    ax.set_xlim(min(0.8, rows["ci_low"].min() - 0.1), rows["ci_high"].max() + 0.2)
    ax.set_xlabel("Ratio of the median price per sq yd, 2026 / 2018-19")
    ax.set_title(f"{purpose.title()}: median price per sq yd, 2026 vs 2018-19, by place",
                 loc="left", fontsize=12, fontweight="bold")
    ax.xaxis.grid(True, color="#e5e5e5")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    # Legend: marker fill is the confidence label
    handles = []
    for label_name in ["high", "medium", "low"]:
        handles.append(Line2D([0], [0], marker="o", color="none", markersize=7,
                              markerfacecolor=FACE_COLORS[label_name], markeredgecolor=BAR_COLOR,
                              label=label_name))
    handles.append(Line2D([0], [0], color=TYPICAL_COLOR, linestyle="--",
                          label=f"median of places {format_half_up(typical, 2)}"))
    handles.append(Line2D([0], [0], color="grey", linestyle=":", label="no change (1.0)"))
    ax.legend(handles=handles, loc="lower right", fontsize=8, title="Confidence (interval precision)",
              title_fontsize=8)

    fig.text(0.01, 0.01, FOOTNOTE, fontsize=7.5, color="#555555", ha="left", va="bottom")
    fig.tight_layout(rect=[0, 0.06, 1, 1])
    fig.savefig(path, dpi=DPI)

    info = {
        "path": path, "labels": labels, "places": places,
        "plotted_ratios": [float(value) for value in scatter.get_offsets()[:, 0]],
        "tick_labels": [tick.get_text() for tick in ax.get_yticklabels()],
        "xlim": ax.get_xlim(),
    }
    plt.close(fig)
    return info


# ---------- 1. Draw one chart per purpose ----------
table = pd.read_csv(FILE_INPUT)
infos = {}
for purpose_name in PURPOSES:
    rows_of_purpose = table[table["purpose"] == purpose_name]
    infos[purpose_name] = draw_chart(rows_of_purpose, purpose_name,
                                     f"{FIGURE_FOLDER}/growth_{purpose_name}_by_place.png")

# ---------- 2. Report ----------
say("GROWTH CHARTS | dot = ratio, bar = 95 percent interval, marker fill = confidence")
for purpose_name in PURPOSES:
    info = infos[purpose_name]
    say(f"  {purpose_name}: places {len(info['labels'])} | top {info['tick_labels'][-1]} "
        f"{format_half_up(info['plotted_ratios'][-1], 2)} | bottom {info['tick_labels'][0]} "
        f"{format_half_up(info['plotted_ratios'][0], 2)}")
    say(f"     saved: {info['path']}")
    note("     labels from the bottom: " + " | ".join(info["labels"]))
short_words = sorted({word for info in infos.values() for place in info["places"]
                      for word in place.split() if len(word) <= SHORT_WORD})
say(f"  short words in the place labels (check the capital letters): {', '.join(short_words)}")

# ---------- 3. Self checks ----------
say()
say("A. self checks")
check("table has exactly the purposes sale and rent", set(table["purpose"]) == set(PURPOSES))
for purpose_name in PURPOSES:
    rows_of_purpose = table[table["purpose"] == purpose_name]
    info = infos[purpose_name]
    best = rows_of_purpose.loc[rows_of_purpose["ratio"].idxmax()]
    best_label = f"{display_place(best['place_key'])} ({best['type_group']})"
    plotted = info["plotted_ratios"]
    check(f"{purpose_name}: one dot per place ({len(rows_of_purpose)})",
          len(plotted) == len(rows_of_purpose))
    check(f"{purpose_name}: labels are unique", len(set(info["labels"])) == len(info["labels"]))
    check(f"{purpose_name}: ratios rise from bottom to top and the highest place is on top",
          plotted == sorted(plotted) and info["tick_labels"][-1] == best_label)
    check(f"{purpose_name}: every interval is inside the axis range",
          info["xlim"][0] <= rows_of_purpose["ci_low"].min()
          and info["xlim"][1] >= rows_of_purpose["ci_high"].max())
    check(f"{purpose_name}: image file is wide enough",
          plt.imread(info["path"]).shape[1] >= MIN_IMAGE_WIDTH)
say(f"SELF CHECKS: {sum(check_results)} of {len(check_results)} passed")

with open(REPORT_FILE, "w", encoding="utf-8") as report:
    report.write("\n".join(all_lines) + "\n")
say(f"saved: {REPORT_FILE}")
if not all(check_results):
    sys.exit(1)
