"""Read-only audit: is rent monthly? Gross yield check by area and type group.

Gross yield percent = median rent per sq yd x 12 / median sale price per sq yd x 100.
Only the stage 3 file is read. No listing text is printed.
"""
import pandas as pd

STAGE3_FILE = "data/interim/karachi_2026_stage3.csv"
OUTPUT_FILE = ".notes/audit_2026_rent_yield_output.txt"
MIN_EACH = 10  # a group needs at least this many sale rows AND this many rent rows

lines = []  # every printed line is also kept here for the output file


def say(text=""):
    """Print one line and keep it for the output file."""
    print(text)
    lines.append(str(text))


def flag_is_true(series):
    """Turn a True/False column (maybe read as text) into real booleans."""
    return series.astype(str).str.lower().isin(["true", "1"])


def show_groups(frame):
    """Print one line per (area, type group) pair."""
    for _, row in frame.iterrows():
        say(
            "  " + str(row["area"]) + " | " + str(row["type_group"])
            + " | sale rows " + str(row["n_sale"])
            + " | rent rows " + str(row["n_rent"])
            + " | sale per sq yd " + format(row["sale_per_yd"], ",.0f")
            + " | rent per sq yd " + format(row["rent_per_yd"], ",.0f")
            + " | yield " + format(row["yield_pct"], ".2f") + " percent"
        )


df = pd.read_csv(STAGE3_FILE)
say("rows in file: " + str(len(df)))

# 1. Look at the purpose values first (we do not assume their spelling)
say("")
say("purpose values:")
say(df["purpose"].value_counts(dropna=False).to_string())
purpose_text = df["purpose"].astype(str).str.lower()
df["is_sale"] = purpose_text.str.contains("sale")
df["is_rent"] = purpose_text.str.contains("rent")
say("sale rows: " + str(df["is_sale"].sum()) + " | rent rows: " + str(df["is_rent"].sum())
    + " | both or neither: " + str((df["is_sale"] == df["is_rent"]).sum()))

# 2. Keep only rows we can trust for this check
price = pd.to_numeric(df["price_pkr"], errors="coerce")
area_yd = pd.to_numeric(df["area_sq_yd"], errors="coerce")
df["price_per_yd"] = price / area_yd
usable = (
    price.notna() & (price > 0) & area_yd.notna() & (area_yd > 0)
    & ~flag_is_true(df["area_under_30"])
    & ~flag_is_true(df["area_over_5000"])
    & (df["area_quality"] == "ok")
)
good = df[usable]
say("")
say("usable rows (price and area ok, no area flag, area quality ok): " + str(len(good)))

# 3. Median price per sq yd for every (area, type group) pair
groups = []
for key, part in good.groupby(["area", "type_group"]):
    sale_part = part[part["is_sale"]]
    rent_part = part[part["is_rent"]]
    if len(sale_part) < MIN_EACH or len(rent_part) < MIN_EACH:
        continue
    sale_median = sale_part["price_per_yd"].median()
    rent_median = rent_part["price_per_yd"].median()
    groups.append({
        "area": key[0],
        "type_group": key[1],
        "n_sale": len(sale_part),
        "n_rent": len(rent_part),
        "sale_per_yd": sale_median,
        "rent_per_yd": rent_median,
        "yield_pct": rent_median * 12 / sale_median * 100,
    })

result = pd.DataFrame(groups)
if len(result) == 0:
    raise SystemExit("no group has enough sale and rent rows: lower MIN_EACH and run again")
say("")
say("groups with at least " + str(MIN_EACH) + " sale and rent rows: " + str(len(result)))
say("rows covered: sale " + str(result["n_sale"].sum()) + ", rent " + str(result["n_rent"].sum()))

# 4. Spread of the yield across groups
say("")
say("gross yield percent across groups:")
for q in [0, 0.1, 0.25, 0.5, 0.75, 0.9, 1]:
    say("  p" + str(int(q * 100)) + ": " + format(result["yield_pct"].quantile(q), ".2f"))

# 5. Same view by type group
say("")
say("by type group: groups | median yield percent | median rent per sq yd | median sale per sq yd")
for type_name, part in result.groupby("type_group"):
    say("  " + str(type_name) + " | " + str(len(part))
        + " | " + format(part["yield_pct"].median(), ".2f")
        + " | " + format(part["rent_per_yd"].median(), ",.0f")
        + " | " + format(part["sale_per_yd"].median(), ",.0f"))

# 6. Lowest and highest yields (these show where units or outliers may be wrong)
sorted_result = result.sort_values("yield_pct")
say("")
say("lowest 8 yields:")
show_groups(sorted_result.head(8))
say("")
say("highest 8 yields:")
show_groups(sorted_result.tail(8))

# 7. City-wide medians by type group (all usable rows, not only matched groups)
say("")
say("city-wide median price per sq yd: type group | sale rows | sale median | rent rows | rent median")
for type_name, part in good.groupby("type_group"):
    sale_rows = part[part["is_sale"]]
    rent_rows = part[part["is_rent"]]
    say("  " + str(type_name)
        + " | " + str(len(sale_rows)) + " | " + format(sale_rows["price_per_yd"].median(), ",.0f")
        + " | " + str(len(rent_rows)) + " | " + format(rent_rows["price_per_yd"].median(), ",.0f"))

# 8. Save the output file
with open(OUTPUT_FILE, "w", encoding="utf-8") as output_file:
    output_file.write("\n".join(lines) + "\n")
print("saved: " + OUTPUT_FILE)
