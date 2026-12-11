"""Read-only audit (step 2.14): wrong-unit areas and fat plot price tails.

Part A: area unit test for flat, house, portion and other rows.
  Area ratio = area / median area of rows with the same type group and bedrooms.
  Idea: if an area was typed in sq ft but read as sq yd, it is about 9 times too
  big (1 sq yd = 9 sq ft), so the price per sq yd is about 9 times too small.
  Bedrooms do not depend on price, so they give an independent check.
Part B: sale plots, price ratio by area quality, plot size and area.
Only the stage 3 file is read. No listing text is printed.
"""
import pandas as pd

STAGE3_FILE = "data/interim/karachi_2026_stage3.csv"
OUTPUT_FILE = ".notes/audit_2026_area_units_output.txt"
MIN_REF = 20            # a reference group needs at least this many rows
LOW_PRICE_RATIO = 0.2   # very cheap per sq yd inside its group
BIG_AREA_RATIO = 5      # area at least 5 times the median for its bedrooms
SMALL_AREA_RATIO = 0.2  # area at most 0.2 times the median for its bedrooms

lines = []  # every printed line is also kept here for the output file


def say(text=""):
    """Print one line and keep it for the output file."""
    print(text)
    lines.append(str(text))


def flag_is_true(series):
    """Turn a True/False column (maybe read as text) into real booleans."""
    return series.astype(str).str.lower().isin(["true", "1"])


def add_price_ratio(good):
    """Add ref_level, ref_median and ratio (price per sq yd / reference median)."""
    good = good.copy()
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
    good["ratio"] = good["price_per_yd"] / good["ref_median"]
    return good


def ratio_group_lines(frame, title):
    """Print price ratio facts for each purpose and type group."""
    say("")
    say(title)
    for (purpose_name, type_name), part in frame.groupby(["purpose", "type_group"]):
        say("  " + str(purpose_name) + " | " + str(type_name) + " | rows " + str(len(part))
            + " | median price ratio " + format(part["ratio"].median(), ".2f")
            + " | price ratio below 0.33: " + str((part["ratio"] < 0.33).sum())
            + " | above 3: " + str((part["ratio"] > 3).sum()))


def show_rows(frame, title):
    """Print rows using only non-text columns."""
    say("")
    say(title)
    for _, row in frame.iterrows():
        say("  row " + str(row["row_id"]) + " | " + str(row["purpose"]) + " | " + str(row["type_group"])
            + " | " + str(row["area"]) + " | area " + format(row["area_sq_yd"], ",.0f") + " sq yd"
            + " | beds " + str(row["bedrooms"])
            + " | price per sq yd " + format(row["price_per_yd"], ",.0f")
            + " | price ratio " + format(row["ratio"], ".2f")
            + " | area ratio " + format(row["area_ratio"], ".1f"))


def plot_line(label, part):
    """Print the tail counts of one group of sale plots."""
    low = (part["ratio"] < 0.33).sum()
    high = (part["ratio"] > 3).sum()
    say("  " + str(label) + " | rows " + str(len(part))
        + " | median ratio " + format(part["ratio"].median(), ".2f")
        + " | below 0.33: " + str(low) + " (" + format(low / len(part) * 100, ".1f") + " percent)"
        + " | above 3: " + str(high) + " (" + format(high / len(part) * 100, ".1f") + " percent)")


df = pd.read_csv(STAGE3_FILE)
df["price_pkr"] = pd.to_numeric(df["price_pkr"], errors="coerce")
df["area_sq_yd"] = pd.to_numeric(df["area_sq_yd"], errors="coerce")
df["bedrooms"] = pd.to_numeric(df["bedrooms"], errors="coerce")
df["price_per_yd"] = df["price_pkr"] / df["area_sq_yd"]
usable = (
    df["price_pkr"].notna() & (df["price_pkr"] > 0)
    & df["area_sq_yd"].notna() & (df["area_sq_yd"] > 0)
    & ~flag_is_true(df["area_under_30"])
    & ~flag_is_true(df["area_over_5000"])
)
checked = add_price_ratio(df[usable])
checked = checked[checked["ref_level"] != "none"].copy()
say("rows with a price ratio: " + str(len(checked)))

# ---------------- PART A ----------------
say("")
say("PART A: area unit test (flat, house, portion, other)")
part_a = checked[(checked["type_group"] != "plot") & checked["bedrooms"].between(1, 10)].copy()
bed_keys = ["type_group", "bedrooms"]
part_a["bed_group_size"] = part_a.groupby(bed_keys)["area_sq_yd"].transform("size")
part_a["bed_median_area"] = part_a.groupby(bed_keys)["area_sq_yd"].transform("median")
part_a = part_a[part_a["bed_group_size"] >= MIN_REF].copy()
part_a["area_ratio"] = part_a["area_sq_yd"] / part_a["bed_median_area"]
say("rows with 1 to 10 bedrooms and a bedroom reference: " + str(len(part_a)))

say("")
say("A1. area ratio (area / median area, same type group and bedrooms): purpose | type group | rows | p1 | p50 | p99 | max | big | small")
for (purpose_name, type_name), part in part_a.groupby(["purpose", "type_group"]):
    ratio = part["area_ratio"]
    say("  " + str(purpose_name) + " | " + str(type_name) + " | " + str(len(part))
        + " | p1 " + format(ratio.quantile(0.01), ".2f")
        + " | p50 " + format(ratio.median(), ".2f")
        + " | p99 " + format(ratio.quantile(0.99), ".2f")
        + " | max " + format(ratio.max(), ".2f")
        + " | big (>= " + str(BIG_AREA_RATIO) + ") " + str((ratio >= BIG_AREA_RATIO).sum())
        + " | small (<= " + str(SMALL_AREA_RATIO) + ") " + str((ratio <= SMALL_AREA_RATIO).sum()))

say("")
say("A2. rows with price ratio below " + str(LOW_PRICE_RATIO) + ": is their area big for their bedrooms?")
cheap = part_a[part_a["ratio"] < LOW_PRICE_RATIO]
others = part_a[part_a["ratio"] >= LOW_PRICE_RATIO]
say("  cheap rows: " + str(len(cheap)))
if len(cheap) > 0:
    for q in [0.1, 0.25, 0.5, 0.75, 0.9]:
        say("  area ratio p" + str(int(q * 100)) + ": " + format(cheap["area_ratio"].quantile(q), ".2f"))
    cheap_big = (cheap["area_ratio"] >= 4).sum()
    others_big = (others["area_ratio"] >= 4).sum()
    say("  cheap rows with area ratio >= 4: " + str(cheap_big) + " of " + str(len(cheap))
        + " (" + format(cheap_big / len(cheap) * 100, ".1f") + " percent)")
    say("  all other rows with area ratio >= 4: " + str(others_big) + " of " + str(len(others))
        + " (" + format(others_big / len(others) * 100, ".1f") + " percent)")

big_mask = part_a["area_ratio"] >= BIG_AREA_RATIO
ratio_group_lines(part_a[big_mask], "A3. big-area rows (area ratio >= " + str(BIG_AREA_RATIO) + "): their price ratio")
ratio_group_lines(part_a[part_a["area_ratio"] <= SMALL_AREA_RATIO],
                  "A4. small-area rows (area ratio <= " + str(SMALL_AREA_RATIO) + "): their price ratio")

is_round = (part_a["area_sq_yd"] % 100 == 0)
say("")
say("A5. round areas (multiple of 100 sq yd): big-area rows " + format(is_round[big_mask].mean() * 100, ".1f")
    + " percent | other rows " + format(is_round[~big_mask].mean() * 100, ".1f") + " percent")

show_rows(part_a.sort_values("area_ratio", ascending=False).head(10), "A6. the 10 rows with the biggest area ratio:")

# ---------------- PART B ----------------
say("")
say("PART B: sale plots, price ratio to the median of the same area (or area root)")
plots = checked[(checked["purpose"] == "sale") & (checked["type_group"] == "plot")].copy()
say("sale plot rows with a price ratio: " + str(len(plots)))

say("")
say("B1. by area quality:")
for name, part in plots.groupby("area_quality"):
    plot_line(name, part)

say("")
say("B2. by reference level (area or area_root):")
for name, part in plots.groupby("ref_level"):
    plot_line(name, part)

plots["size_bucket"] = pd.cut(
    plots["area_sq_yd"],
    bins=[0, 150, 300, 600, 1000, 5000],
    labels=["up to 150", "150-300", "300-600", "600-1000", "1000-5000"],
)
say("")
say("B3. by plot size (sq yd):")
for name, part in plots.groupby("size_bucket", observed=True):
    plot_line(name, part)

area_totals = plots.groupby("area").size()
for title, mask in [("above 3", plots["ratio"] > 3), ("below 0.33", plots["ratio"] < 0.33)]:
    counts = plots[mask].groupby("area").size().sort_values(ascending=False).head(8)
    say("")
    say("B4. areas with the most plot rows " + title + " (rows in the tail | all plot rows of the area):")
    for area_name, count in counts.items():
        say("  " + str(area_name) + " | " + str(count) + " | " + str(area_totals[area_name]))

# Save the output file
with open(OUTPUT_FILE, "w", encoding="utf-8") as output_file:
    output_file.write("\n".join(lines) + "\n")
print("saved: " + OUTPUT_FILE)
