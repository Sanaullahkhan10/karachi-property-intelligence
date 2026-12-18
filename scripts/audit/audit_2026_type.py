"""Read-only audit of property_type in the 2026 stage 1 file.

Question: what does the type other look like?
Does it behave like houses, flats, plots, or something else (shops, offices)?
Only counts and medians are printed. No listing text, no contact data.
"""

import os

import pandas as pd

STAGE1_FILE = "data/interim/karachi_2026_stage1.csv"
REPORT_FILE = ".notes/audit_2026_type_output.txt"

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def pct_known(series):
    """Share of rows (in percent) where the value is not missing."""
    return round(series.notna().mean() * 100, 1)


df = pd.read_csv(STAGE1_FILE)
say("rows: " + str(len(df)))

# Make sure number columns are numbers (text that is not a number becomes missing)
for col in ["bedrooms", "bathrooms", "area_sq_yd", "price_per_sq_yd"]:
    df[col] = pd.to_numeric(df[col], errors="coerce")

# Part 1: one summary line for every purpose and property type
for purpose in ["sale", "rent"]:
    say("")
    say("=== PART 1: " + purpose + " by property_type ===")
    part = df[df["purpose"] == purpose]
    for ptype in sorted(part["property_type"].dropna().unique()):
        rows = part[part["property_type"] == ptype]
        say(
            ptype
            + " | rows " + str(len(rows))
            + " | bedrooms known % " + str(pct_known(rows["bedrooms"]))
            + " | median bedrooms " + str(rows["bedrooms"].median())
            + " | floor known % " + str(pct_known(rows["floor_raw"]))
            + " | built year known % " + str(pct_known(rows["built_year_raw"]))
            + " | median area sq yd " + str(rows["area_sq_yd"].median())
            + " | median price per sq yd " + str(round(rows["price_per_sq_yd"].median(), 0))
        )

# Part 2: inside other, split rows by bedrooms known or not
for purpose in ["sale", "rent"]:
    say("")
    say("=== PART 2: other, " + purpose + ", with and without bedrooms ===")
    others = df[(df["purpose"] == purpose) & (df["property_type"] == "other")]
    groups = [
        ("with bedrooms", others[others["bedrooms"].notna()]),
        ("without bedrooms", others[others["bedrooms"].isna()]),
    ]
    for label, rows in groups:
        say(
            label
            + " | rows " + str(len(rows))
            + " | bathrooms known % " + str(pct_known(rows["bathrooms"]))
            + " | median area sq yd " + str(rows["area_sq_yd"].median())
            + " | median price per sq yd " + str(round(rows["price_per_sq_yd"].median(), 0))
        )

# Part 3: bedroom counts inside other
say("")
say("=== PART 3: bedroom counts inside other (top 8, includes missing) ===")
others_all = df[df["property_type"] == "other"]
say(others_all["bedrooms"].value_counts(dropna=False).head(8).to_string())

# Part 4: how rows spread over area bands (percent of rows in each band)
bands = [0, 60, 120, 240, 500, 1000, 1000000]
band_names = ["under 60", "60-120", "120-240", "240-500", "500-1000", "over 1000"]
for purpose in ["sale", "rent"]:
    say("")
    say("=== PART 4: " + purpose + ", area bands in sq yd (percent of rows) ===")
    part = df[df["purpose"] == purpose]
    for ptype in ["house", "portion", "flat", "plot", "other"]:
        rows = part[part["property_type"] == ptype]
        if len(rows) == 0:
            continue
        cut = pd.cut(rows["area_sq_yd"], bins=bands, labels=band_names)
        shares = (cut.value_counts(normalize=True).reindex(band_names) * 100).round(1)
        say(ptype + " | " + " | ".join(name + " " + str(shares[name]) for name in band_names))

# Save the report (utf-8) so it can be reviewed later
os.makedirs(".notes", exist_ok=True)
say("")
say("saved: " + REPORT_FILE)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")
