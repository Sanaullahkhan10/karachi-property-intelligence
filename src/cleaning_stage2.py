"""Stage 2 cleaning of the 2026 Karachi file (step 2.7).

Input : data/interim/karachi_2026_stage1.csv (made by src/cleaning.py)
        data/raw/karachi_2026_final.csv (raw file; only the title is read, to test the
        word studio. The title and the link are never saved.)
Output: data/interim/karachi_2026_stage2.csv (git-ignored)
Report: .notes/cleaning_stage2_report.txt

New columns:
  type_group, type_rule : property type, with the studio rule
  floor_num, floor_status : floor as a number, with a quality status
  built_year_num, built_year_status, property_age : built year as a number, with a status

Rules (version 1, written from the audits of steps 2.5 and 2.6):
  1. type_group is property_type, except: a row with type other and the word studio
     in the title becomes flat. All other rows with type other stay other.
  2. floor_num is a number from 0 to 60. Any other number becomes missing.
  3. built year: a 4 digit year from 1950 to 2026 is ok (property_age = 2026 - year).
     2027 to 2032 is future_year (year kept, no age). Other 4 digit years are invalid_year.
     A number that is not 4 digits is not_a_year. Both become missing.
"""

import os
import re
import sys

import pandas as pd

STAGE1_FILE = "data/interim/karachi_2026_stage1.csv"
RAW_FILE = "data/raw/karachi_2026_final.csv"
FRIEND_FILE = "data/raw/karachi_2026.csv"
OUT_FILE = "data/interim/karachi_2026_stage2.csv"
REPORT_FILE = ".notes/cleaning_stage2_report.txt"

REFERENCE_YEAR = 2026    # year of the scrape (one scrape date: 2026-12-08)
FLOOR_MIN = 0
FLOOR_MAX = 60           # real floors in the data stop at 43, the next value is 201
YEAR_MIN = 1950
YEAR_FUTURE_MAX = 2032   # the data has years up to 2032, then jumps to 2050 and 2222

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def find_first_number(text):
    """Return the first group of digits in the text (as text), or None."""
    if not isinstance(text, str):
        return None
    found = re.findall(r"\d+", text)
    if len(found) == 0:
        return None
    return found[0]


def parse_floor(text):
    """Return (floor number, status) for a text like Floor : 12."""
    if not isinstance(text, str):
        return float("nan"), "no_text"
    digits = find_first_number(text)
    if digits is None:
        return float("nan"), "no_number"
    number = int(digits)
    if number < FLOOR_MIN or number > FLOOR_MAX:
        return float("nan"), "out_of_range"
    return float(number), "ok"


def parse_built_year(text):
    """Return (year, status) for a text like Built in year : 2019."""
    if not isinstance(text, str):
        return float("nan"), "no_text"
    digits = find_first_number(text)
    if digits is None:
        return float("nan"), "no_number"
    if len(digits) != 4:
        return float("nan"), "not_a_year"
    year = int(digits)
    if year < YEAR_MIN:
        return float("nan"), "invalid_year"
    if year <= REFERENCE_YEAR:
        return float(year), "ok"
    if year <= YEAR_FUTURE_MAX:
        return float(year), "future_year"
    return float("nan"), "invalid_year"


def make_type_group(property_type, title):
    """Return (type_group, rule). Only other rows with the word studio become flat."""
    if property_type == "other" and isinstance(title, str):
        if re.search(r"\bstudio", title.lower()):
            return "flat", "studio_title"
    return property_type, "raw"


def compare_columns(ours, theirs, label):
    """Count how often our column and the friend column agree."""
    both_known = ours.notna() & theirs.notna()
    same = both_known & ((ours - theirs).abs() < 0.5)
    say(
        label
        + " | both known " + str(int(both_known.sum()))
        + " | same " + str(int(same.sum()))
        + " | different " + str(int((both_known & ~same).sum()))
        + " | only ours " + str(int((ours.notna() & theirs.isna()).sum()))
        + " | only friend " + str(int((ours.isna() & theirs.notna()).sum()))
    )


def run_self_checks():
    """Small tests with known examples. The script stops if one of them fails."""
    assert parse_floor("Floor : 12") == (12.0, "ok")
    assert parse_floor("Floor: 3") == (3.0, "ok")
    number, status = parse_floor("Floor : 123456789")
    assert pd.isna(number) and status == "out_of_range"
    number, status = parse_floor(float("nan"))
    assert pd.isna(number) and status == "no_text"
    assert parse_built_year("Built in year : 2019") == (2019.0, "ok")
    assert parse_built_year("Built in year: 2026") == (2026.0, "ok")
    assert parse_built_year("Built in year : 2030") == (2030.0, "future_year")
    number, status = parse_built_year("Built in year : 2222")
    assert pd.isna(number) and status == "invalid_year"
    number, status = parse_built_year("Built in year : 15")
    assert pd.isna(number) and status == "not_a_year"
    number, status = parse_built_year("Built in year")
    assert pd.isna(number) and status == "no_number"
    number, status = parse_built_year(float("nan"))
    assert pd.isna(number) and status == "no_text"
    assert make_type_group("other", "Studio Apartment for Sale") == ("flat", "studio_title")
    assert make_type_group("other", "Property for Sale") == ("other", "raw")
    assert make_type_group("house", "Studio") == ("house", "raw")
    print("self checks passed")


run_self_checks()

# ---------- Load stage 1 and the raw title (joined by row_id) ----------
stage1 = pd.read_csv(STAGE1_FILE)
raw = pd.read_csv(
    RAW_FILE, low_memory=False, encoding="utf-8-sig",
    usecols=["title", "latitude", "url"],
)
raw["row_id"] = raw.index  # same rule as in cleaning.py (checked in step 2.4)
raw = raw.rename(columns={"latitude": "latitude_raw"})
data = stage1.merge(raw, on="row_id", how="left")

# Safety check: every stage 1 row must point to the right raw row (latitude must match)
if len(data) != len(stage1):
    say("STOP: the join changed the number of rows.")
    sys.exit(1)
no_raw_row = int(data["url"].isna().sum())
lat_new = pd.to_numeric(data["latitude"], errors="coerce")
lat_old = pd.to_numeric(data["latitude_raw"], errors="coerce")
same_lat = ((lat_new - lat_old).abs() < 0.000001) | (lat_new.isna() & lat_old.isna())
bad_lat = int((~same_lat).sum())
say("=== STAGE 2 CLEANING REPORT ===")
say("rows: " + str(len(data)) + " | no raw row " + str(no_raw_row) + " | latitude differs " + str(bad_lat))
if no_raw_row > 0 or bad_lat > 0:
    say("STOP: row_id does not match the raw file.")
    sys.exit(1)

# ---------- Rule 1: type_group ----------
type_groups = []
type_rules = []
for property_type, title in zip(data["property_type"], data["title"]):
    group, rule = make_type_group(property_type, title)
    type_groups.append(group)
    type_rules.append(rule)
data["type_group"] = type_groups
data["type_rule"] = type_rules

# ---------- Rule 2: floor ----------
floor_numbers = []
floor_statuses = []
for text in data["floor_raw"]:
    number, status = parse_floor(text)
    floor_numbers.append(number)
    floor_statuses.append(status)
data["floor_num"] = floor_numbers
data["floor_status"] = floor_statuses

# ---------- Rule 3: built year and property age ----------
years = []
year_statuses = []
for text in data["built_year_raw"]:
    year, status = parse_built_year(text)
    years.append(year)
    year_statuses.append(status)
data["built_year_num"] = years
data["built_year_status"] = year_statuses

ages = []
for year, status in zip(data["built_year_num"], data["built_year_status"]):
    if status == "ok":
        ages.append(REFERENCE_YEAR - year)
    else:
        ages.append(float("nan"))
data["property_age"] = ages

# ---------- Report: type group ----------
say("")
say("=== TYPE GROUP ===")
say("studio rule applied: " + str(int((data["type_rule"] == "studio_title").sum()))
    + " (the step 2.5 audit showed 27)")
say(pd.crosstab(data["purpose"], data["type_group"]).to_string())

# ---------- Report: floor ----------
say("")
say("=== FLOOR ===")
say(data["floor_status"].value_counts().to_string())
bad_floor = data[data["floor_status"] == "out_of_range"]
say("out of range numbers (number, rows):")
say(bad_floor["floor_raw"].apply(find_first_number).value_counts().to_string())
say("floor_num summary:")
say(data["floor_num"].describe().to_string())

# ---------- Report: built year ----------
say("")
say("=== BUILT YEAR ===")
say(data["built_year_status"].value_counts().to_string())

say("")
say("not_a_year: the number found in the text (number, rows), top 20:")
not_a_year = data[data["built_year_status"] == "not_a_year"]
say(not_a_year["built_year_raw"].apply(find_first_number).value_counts().head(20).to_string())

say("")
say("invalid_year: the number found in the text (number, rows), top 20:")
invalid_year = data[data["built_year_status"] == "invalid_year"]
say(invalid_year["built_year_raw"].apply(find_first_number).value_counts().head(20).to_string())

say("")
say("future_year rows by purpose and type_group:")
future_rows = data[data["built_year_status"] == "future_year"]
say(pd.crosstab(future_rows["purpose"], future_rows["type_group"]).to_string())
ok_rows = data[data["built_year_status"] == "ok"]
say("sale share % | ok rows " + str(round((ok_rows["purpose"] == "sale").mean() * 100, 1))
    + " | future rows " + str(round((future_rows["purpose"] == "sale").mean() * 100, 1)))
sale_ok = pd.to_numeric(ok_rows[ok_rows["purpose"] == "sale"]["price_per_sq_yd"], errors="coerce")
sale_future = pd.to_numeric(future_rows[future_rows["purpose"] == "sale"]["price_per_sq_yd"], errors="coerce")
say("median sale price per sq yd | ok rows " + str(round(sale_ok.median(), 0))
    + " | future rows " + str(round(sale_future.median(), 0)))
say("property_age summary (ok rows):")
say(data["property_age"].describe().to_string())

# ---------- Cross-check with the friend file (read-only, nothing is copied) ----------
say("")
say("=== CROSS-CHECK WITH THE FRIEND FILE ===")
friend = pd.read_csv(FRIEND_FILE, low_memory=False, usecols=["url", "floor_num", "built_year_num"])
friend = friend.dropna(subset=["url"]).drop_duplicates(subset="url")
friend["floor_num"] = pd.to_numeric(friend["floor_num"], errors="coerce")
friend["built_year_num"] = pd.to_numeric(friend["built_year_num"], errors="coerce")
friend = friend.rename(columns={"floor_num": "floor_friend", "built_year_num": "year_friend"})
both = data.merge(friend, on="url", how="inner")
say("rows in both files: " + str(len(both)))
compare_columns(both["floor_num"], both["floor_friend"], "floor")
year_ok_only = both["built_year_num"].where(both["built_year_status"] == "ok")
compare_columns(year_ok_only, both["year_friend"], "built year (ok rows only)")
say("")
say("ok years that the friend dropped (year, rows):")
say(year_ok_only[both["year_friend"].isna()].value_counts().sort_index().to_string())
say("friend has a year but our status is not ok: "
    + str(int((both["year_friend"].notna() & (both["built_year_status"] != "ok")).sum())))

# ---------- Save (never save title or link) ----------
new_columns = [
    "type_group", "type_rule", "floor_num", "floor_status",
    "built_year_num", "built_year_status", "property_age",
]
keep_columns = list(stage1.columns) + new_columns
for name in ["title", "url", "description"]:
    assert name not in keep_columns
data[keep_columns].to_csv(OUT_FILE, index=False)
say("")
say("saved: " + OUT_FILE + " | shape: " + str(data[keep_columns].shape))

os.makedirs(".notes", exist_ok=True)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")
