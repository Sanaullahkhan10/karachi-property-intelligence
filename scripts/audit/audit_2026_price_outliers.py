"""Read-only audit: price per sq yd outliers inside (purpose, type group, area) groups.

Ratio = price per sq yd / median price per sq yd of the reference group.
The reference group is the area if it has enough rows, else the area root.
Only the stage 3 file is read. No listing text is printed.
"""
import pandas as pd

STAGE3_FILE = "data/interim/karachi_2026_stage3.csv"
OUTPUT_FILE = ".notes/audit_2026_price_outliers_output.txt"
MIN_REF = 20  # a reference group needs at least this many rows
QUANTILES = [0.005, 0.01, 0.05, 0.5, 0.95, 0.99, 0.995]
LOW_LIMITS = [0.33, 0.5]  # candidate "too cheap" limits (ratio below)
HIGH_LIMITS = [2, 3, 4]  # candidate "too expensive" limits (ratio above)

lines = []  # every printed line is also kept here for the output file


def say(text=""):
    """Print one line and keep it for the output file."""
    print(text)
    lines.append(str(text))


def flag_is_true(series):
    """Turn a True/False column (maybe read as text) into real booleans."""
    return series.astype(str).str.lower().isin(["true", "1"])


def show_extremes(frame, title):
    """Print the given rows using only non-text columns."""
    say(title)
    for _, row in frame.iterrows():
        say(
            "  row " + str(row["row_id"]) + " | " + str(row["type_group"])
            + " | " + str(row["area"])
            + " | area " + format(row["area_sq_yd"], ",.0f") + " sq yd"
            + " | beds " + str(row["bedrooms"])
            + " | price " + format(row["price_pkr"], ",.0f")
            + " | per sq yd " + format(row["price_per_yd"], ",.0f")
            + " | ratio " + format(row["ratio"], ".2f")
        )


df = pd.read_csv(STAGE3_FILE)
df["price_pkr"] = pd.to_numeric(df["price_pkr"], errors="coerce")
df["area_sq_yd"] = pd.to_numeric(df["area_sq_yd"], errors="coerce")
df["price_per_yd"] = df["price_pkr"] / df["area_sq_yd"]
say("rows in file: " + str(len(df)))

# 1. Rows we can check: price and area present, no area flag
usable = (
    df["price_pkr"].notna() & (df["price_pkr"] > 0)
    & df["area_sq_yd"].notna() & (df["area_sq_yd"] > 0)
    & ~flag_is_true(df["area_under_30"])
    & ~flag_is_true(df["area_over_5000"])
)
good = df[usable].copy()
say("usable rows: " + str(len(good)) + " | not checked (missing price or area, or area flag): "
    + str(len(df) - len(good)))

# 2. Reference median: area first, then area root
good["ref_level"] = "none"
good["ref_median"] = float("nan")
for level_name, key_columns in [
    ("area", ["purpose", "type_group", "area"]),
    ("area_root", ["purpose", "type_group", "area_root"]),
]:
    group_sizes = good.groupby(key_columns)["price_per_yd"].transform("size")
    group_medians = good.groupby(key_columns)["price_per_yd"].transform("median")
    needs_reference = (good["ref_level"] == "none") & (group_sizes >= MIN_REF)
    good.loc[needs_reference, "ref_level"] = level_name
    good.loc[needs_reference, "ref_median"] = group_medians[needs_reference]

say("")
say("reference level by purpose (rows):")
say(pd.crosstab(good["purpose"], good["ref_level"]).to_string())
say("")
say("reference level by area quality (rows):")
say(pd.crosstab(good["area_quality"], good["ref_level"]).to_string())

# 3. Ratio to the reference median (only rows that have a reference)
checked = good[good["ref_level"] != "none"].copy()
checked["ratio"] = checked["price_per_yd"] / checked["ref_median"]
say("")
say("rows with a reference: " + str(len(checked)))

# 4. Ratio quantiles by purpose and type group
say("")
say("ratio quantiles: purpose | type group | rows | min | quantiles | max")
for (purpose_name, type_name), part in checked.groupby(["purpose", "type_group"]):
    ratio = part["ratio"]
    quantile_values = ratio.quantile(QUANTILES)
    quantile_text = " | ".join(
        "p" + format(q * 100, "g") + " " + format(v, ".2f") for q, v in quantile_values.items()
    )
    say("  " + str(purpose_name) + " | " + str(type_name) + " | " + str(len(ratio))
        + " | min " + format(ratio.min(), ".2f") + " | " + quantile_text
        + " | max " + format(ratio.max(), ".2f"))

# 5. How many rows each candidate limit would flag
say("")
header = ["rows"] + ["below " + str(x) for x in LOW_LIMITS] + ["above " + str(x) for x in HIGH_LIMITS]
say("candidate limits: purpose | type group | " + " | ".join(header))
for (purpose_name, type_name), part in checked.groupby(["purpose", "type_group"]):
    ratio = part["ratio"]
    cells = [str(len(ratio))]
    for limit in LOW_LIMITS:
        cells.append(str((ratio < limit).sum()))
    for limit in HIGH_LIMITS:
        cells.append(str((ratio > limit).sum()))
    say("  " + str(purpose_name) + " | " + str(type_name) + " | " + " | ".join(cells))

# 6. The most extreme rows per purpose
for purpose_name, part in checked.groupby("purpose"):
    ordered = part.sort_values("ratio")
    say("")
    show_extremes(ordered.head(8), str(purpose_name) + ": 8 lowest ratios")
    say("")
    show_extremes(ordered.tail(8).iloc[::-1], str(purpose_name) + ": 8 highest ratios")

# 7. Save the output file
with open(OUTPUT_FILE, "w", encoding="utf-8") as output_file:
    output_file.write("\n".join(lines) + "\n")
print("saved: " + OUTPUT_FILE)
