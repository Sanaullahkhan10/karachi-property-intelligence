"""Read-only audit: floor and built year text in the stage 1 file.

We look at the text formats, test a simple number parse, and compare it
with the friend columns. Nothing is changed and no listing text is printed.
"""

import os
import sys

import pandas as pd

STAGE1_FILE = "data/interim/karachi_2026_stage1.csv"
RAW_FILE = "data/raw/karachi_2026_final.csv"
FRIEND_FILE = "data/raw/karachi_2026.csv"
REPORT_FILE = ".notes/audit_2026_floor_year_output.txt"

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def compare_columns(ours, theirs, label):
    """Count how often our test parse and the friend column agree."""
    both_known = ours.notna() & theirs.notna()
    same = both_known & ((ours - theirs).abs() < 0.5)
    only_ours = ours.notna() & theirs.isna()
    only_friend = ours.isna() & theirs.notna()
    say(
        label
        + " | both known " + str(int(both_known.sum()))
        + " | same " + str(int(same.sum()))
        + " | different " + str(int((both_known & ~same).sum()))
        + " | only ours " + str(int(only_ours.sum()))
        + " | only friend " + str(int(only_friend.sum()))
    )


# Load stage 1, the raw url (to join with the friend file) and the friend columns
stage1 = pd.read_csv(
    STAGE1_FILE, usecols=["row_id", "purpose", "property_type", "floor_raw", "built_year_raw"]
)
raw = pd.read_csv(RAW_FILE, low_memory=False, encoding="utf-8-sig", usecols=["url"])
raw["row_id"] = raw.index  # same rule as in cleaning.py
friend = pd.read_csv(
    FRIEND_FILE, low_memory=False,
    usecols=["url", "floor_num", "built_year_num", "property_age"],
)
friend = friend.dropna(subset=["url"]).drop_duplicates(subset="url")
for col in ["floor_num", "built_year_num", "property_age"]:
    friend[col] = pd.to_numeric(friend[col], errors="coerce")

data = stage1.merge(raw, on="row_id", how="left")
data = data.merge(friend, on="url", how="left", indicator=True)
if len(data) != len(stage1):
    say("STOP: the join changed the number of rows.")
    sys.exit(1)

# Test parse (not the final rule): first number for floor, first 4 digit number for year
data["floor_try"] = pd.to_numeric(data["floor_raw"].str.extract(r"(\d+)")[0], errors="coerce")
data["year_try"] = pd.to_numeric(data["built_year_raw"].str.extract(r"(\d{4})")[0], errors="coerce")

# ---------- PART 1: floor ----------
say("=== PART 1: floor_raw ===")
say("rows with floor text: " + str(int(data["floor_raw"].notna().sum())))
say("")
say("text formats (numbers replaced by #):")
floor_patterns = data["floor_raw"].dropna().str.replace(r"\d+", "#", regex=True)
say(floor_patterns.value_counts().head(15).to_string())

floor_no_number = data[data["floor_raw"].notna() & data["floor_try"].isna()]
say("")
say("floor text without any number: " + str(len(floor_no_number)))
if len(floor_no_number) > 0:
    say(floor_no_number["floor_raw"].value_counts().head(15).to_string())

say("")
say("floor number summary:")
say(data["floor_try"].describe().to_string())
say("")
say("rare high floors (floor number, rows):")
say(data.loc[data["floor_try"] >= 25, "floor_try"].value_counts().sort_index().head(30).to_string())

# ---------- PART 2: built year ----------
say("")
say("=== PART 2: built_year_raw ===")
say("rows with built year text: " + str(int(data["built_year_raw"].notna().sum())))
say("")
say("text formats (numbers replaced by #):")
year_patterns = data["built_year_raw"].dropna().str.replace(r"\d+", "#", regex=True)
say(year_patterns.value_counts().head(15).to_string())

year_no_number = data[data["built_year_raw"].notna() & data["year_try"].isna()]
say("")
say("year text without a 4 digit year: " + str(len(year_no_number)))

year_bins = [0, 1949, 1999, 2019, 2026, 3000]
year_labels = ["before 1950", "1950-1999", "2000-2019", "2020-2026", "after 2026"]
bucket = pd.cut(data["year_try"], bins=year_bins, labels=year_labels)
say("")
say("year buckets (rows):")
say(bucket.value_counts().reindex(year_labels).to_string())

odd_years = data.loc[(data["year_try"] < 1970) | (data["year_try"] > 2026), "year_try"]
say("")
say("odd years (year, rows):")
say(odd_years.value_counts().sort_index().head(30).to_string())

# ---------- PART 3: compare with the friend columns ----------
both = data[data["_merge"] == "both"]
say("")
say("=== PART 3: our test parse versus the friend columns (rows in both files: " + str(len(both)) + ") ===")
compare_columns(both["floor_try"], both["floor_num"], "floor")
compare_columns(both["year_try"], both["built_year_num"], "built year")

say("")
say("friend property_age + built_year_num (shows the reference year he used), top 5:")
age_plus_year = both["property_age"] + both["built_year_num"]
say(age_plus_year.value_counts().head(5).to_string())

# Save the report (utf-8)
os.makedirs(".notes", exist_ok=True)
say("")
say("saved: " + REPORT_FILE)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")
