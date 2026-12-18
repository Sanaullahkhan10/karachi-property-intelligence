"""Read-only audit: do titles, links or descriptions tell the real type of the other rows?

Step 1: see how type words appear for the known types (flat, house, portion, plot).
Step 2: compare the other rows with these known groups.
Only percentages and numbers are printed. No listing text is printed or saved.
"""

import os
import sys

import pandas as pd

RAW_FILE = "data/raw/karachi_2026_final.csv"
FRIEND_FILE = "data/raw/karachi_2026.csv"
STAGE1_FILE = "data/interim/karachi_2026_stage1.csv"
REPORT_FILE = ".notes/audit_2026_text_words_output.txt"
MIN_GROUP_ROWS = 20  # smaller groups are skipped

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def make_group(row_type, friend_type):
    """Known types keep their name. Other rows are split by what the friend did."""
    if row_type != "other":
        return row_type
    if pd.isna(friend_type):
        return "other_not_in_friend"
    if friend_type == "other":
        return "other_stayed"
    return "other_to_" + friend_type


# Load stage 1, the raw text columns and the friend type (joined by row_id and url)
stage1 = pd.read_csv(
    STAGE1_FILE, usecols=["row_id", "purpose", "property_type", "bedrooms", "area_sq_yd"]
)
raw = pd.read_csv(
    RAW_FILE, low_memory=False, encoding="utf-8-sig", usecols=["title", "url", "description"]
)
raw["row_id"] = raw.index  # same rule as in cleaning.py (checked in step 2.4)
friend = pd.read_csv(FRIEND_FILE, low_memory=False, usecols=["url", "property_type"])
friend = friend.rename(columns={"property_type": "type_friend"})
friend = friend.dropna(subset=["url"]).drop_duplicates(subset="url")

data = stage1.merge(raw, on="row_id", how="left")
data = data.merge(friend, on="url", how="left")
if len(data) != len(stage1):
    say("STOP: the join changed the number of rows.")
    sys.exit(1)

data["group"] = [make_group(a, b) for a, b in zip(data["property_type"], data["type_friend"])]
data["area_sq_yd"] = pd.to_numeric(data["area_sq_yd"], errors="coerce")
data["bedrooms"] = pd.to_numeric(data["bedrooms"], errors="coerce")

# Keep only groups with enough rows, in a fixed order
wanted = ["flat", "house", "portion", "plot", "other_stayed", "other_to_house", "other_to_flat"]
counts = data["group"].value_counts()
group_names = [name for name in wanted if counts.get(name, 0) >= MIN_GROUP_ROWS]
say("groups (rows): " + " | ".join(name + " " + str(counts[name]) for name in group_names))

# Part 1: percent of rows whose text contains the word (word start, so warehouse is not house)
words = ["house", "bungalow", "villa", "portion", "flat", "apartment", "penthouse",
         "duplex", "townhouse", "plot", "commercial", "shop", "office", "building", "studio"]
sources = [("title", "title"), ("link", "url"), ("description", "description")]

for source_name, column in sources:
    text = data[column].fillna("").str.lower()
    say("")
    say("=== PART 1: " + source_name + " | percent of rows that contain the word ===")
    say("word | " + " | ".join(group_names))
    for word in words:
        contains = text.str.contains(r"\b" + word, regex=True)
        line = word
        for group in group_names:
            share = contains[data["group"] == group].mean() * 100
            line = line + " | " + str(round(share, 1))
        say(line)

# Part 2: area and bedroom ranges of the three other groups (to see the friend rule)
say("")
say("=== PART 2: area (sq yd) and bedrooms inside the other groups ===")
for group in ["other_stayed", "other_to_house", "other_to_flat"]:
    rows = data[data["group"] == group]
    area = rows["area_sq_yd"]
    beds = rows["bedrooms"]
    say(
        group
        + " | area min " + str(area.min())
        + " | p5 " + str(area.quantile(0.05))
        + " | p95 " + str(area.quantile(0.95))
        + " | max " + str(area.max())
        + " | bedrooms min " + str(beds.min())
        + " | max " + str(beds.max())
        + " | bedrooms missing % " + str(round(beds.isna().mean() * 100, 1))
    )

# Save the report (utf-8)
os.makedirs(".notes", exist_ok=True)
say("")
say("saved: " + REPORT_FILE)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")
