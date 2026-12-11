"""Read-only audit of the society hierarchy in the stage 2 file (step 2.9).

Question: does the same place appear under different labels?
Parts:
  1. How the raw location text is built and where society and phase_block sit in it.
  2. Names used as society and also as phase_block: do they share the same coordinate pins?
  3. phase_block names that appear under more than one society.
Only place names, counts and coordinates are printed. No listing text.
"""

import os
import sys

import pandas as pd

STAGE2_FILE = "data/interim/karachi_2026_stage2.csv"
RAW_FILE = "data/raw/karachi_2026_final.csv"
REPORT_FILE = ".notes/audit_2026_hierarchy_output.txt"

COORD_DECIMALS = 4   # about 11 m, so the same pin always gives the same point
MIN_ROWS = 30        # names with fewer rows (as society plus as phase_block) are skipped
TOP_N = 25           # how many lines to print in the long lists

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def position_from_end(parts, value):
    """Return 1 if value is the last part, 2 if the second last, and so on.
    Return 0 if it is not found and -1 if the value is missing."""
    if not isinstance(value, str):
        return -1
    for steps in range(1, len(parts) + 1):
        if parts[-steps] == value:
            return steps
    return 0


def point_set(rows):
    """Return the set of rounded (latitude, longitude) points of these rows."""
    coords = rows[["latitude", "longitude"]].dropna().round(COORD_DECIMALS)
    return set(zip(coords["latitude"], coords["longitude"]))


# ---------- Load stage 2 and the raw location text (joined by row_id) ----------
stage2 = pd.read_csv(
    STAGE2_FILE,
    usecols=["row_id", "purpose", "society_raw", "phase_block_raw", "latitude", "longitude"],
)
raw = pd.read_csv(
    RAW_FILE, low_memory=False, encoding="utf-8-sig",
    usecols=["location", "latitude", "url"],   # url is used only to check that the raw row exists
)
raw["row_id"] = raw.index  # same rule as in cleaning.py
raw = raw.rename(columns={"latitude": "latitude_raw"})
data = stage2.merge(raw, on="row_id", how="left")

# Safety check: every row must point to the right raw row
if len(data) != len(stage2):
    say("STOP: the join changed the number of rows.")
    sys.exit(1)
no_raw_row = int(data["url"].isna().sum())
lat_new = pd.to_numeric(data["latitude"], errors="coerce")
lat_old = pd.to_numeric(data["latitude_raw"], errors="coerce")
same_lat = ((lat_new - lat_old).abs() < 0.000001) | (lat_new.isna() & lat_old.isna())
bad_lat = int((~same_lat).sum())
say("rows: " + str(len(data)) + " | no raw row " + str(no_raw_row) + " | latitude differs " + str(bad_lat))
if no_raw_row > 0 or bad_lat > 0:
    say("STOP: row_id does not match the raw file.")
    sys.exit(1)

# ---------- PART 1: how the location text is built ----------
say("")
say("=== PART 1: location text structure ===")
say("location missing: " + str(int(data["location"].isna().sum())))

# Split every location text at the commas
parts_list = []
for text in data["location"].fillna(""):
    parts_list.append([piece.strip() for piece in text.split(",")])
data["n_parts"] = [len(parts) for parts in parts_list]

# Find where society_raw and phase_block_raw sit, counted from the end of the text
society_pos = []
block_pos = []
for parts, society, block in zip(parts_list, data["society_raw"], data["phase_block_raw"]):
    society_pos.append(position_from_end(parts, society))
    block_pos.append(position_from_end(parts, block))
data["society_pos"] = society_pos
data["block_pos"] = block_pos

say("")
say("number of comma parts (parts, rows):")
say(data["n_parts"].value_counts().sort_index().to_string())
say("")
say("last part of the location (top 5):")
say(pd.Series([parts[-1] for parts in parts_list]).value_counts().head(5).to_string())
say("")
say("position of society_raw from the end (rows: number of parts, columns: position; 0 = not found):")
say(pd.crosstab(data["n_parts"], data["society_pos"]).to_string())
say("")
say("position of phase_block_raw from the end (-1 = phase_block missing, 0 = not found):")
say(pd.crosstab(data["n_parts"], data["block_pos"]).to_string())
say("")
say("most common location texts (place names only), top 8:")
say(data["location"].value_counts().head(8).to_string())

# ---------- PART 2: names used as society and as phase_block ----------
say("")
say("=== PART 2: names used both as society and as phase_block ===")
society_names = set(data["society_raw"].dropna())
block_names = set(data["phase_block_raw"].dropna())
overlap_names = society_names & block_names
rows_with_block = int(data["phase_block_raw"].notna().sum())
block_in_society = int(data["phase_block_raw"].isin(society_names).sum())
society_in_block = int(data["society_raw"].isin(block_names).sum())
say("names in both columns: " + str(len(overlap_names)))
say("rows whose phase_block is also a society name: " + str(block_in_society)
    + " of " + str(rows_with_block) + " rows with a phase_block")
say("rows whose society is also a phase_block name: " + str(society_in_block)
    + " of " + str(len(data)) + " rows")

overlap_rows = []
for name in overlap_names:
    as_society = data[data["society_raw"] == name]
    as_block = data[data["phase_block_raw"] == name]
    total = len(as_society) + len(as_block)
    if total < MIN_ROWS:
        continue
    points_society = point_set(as_society)
    points_block = point_set(as_block)
    common = len(points_society & points_block)
    smaller = min(len(points_society), len(points_block))
    common_share = -1
    if smaller > 0:
        common_share = round(common / smaller * 100)
    overlap_rows.append((total, name, len(as_society), len(as_block),
                         len(points_society), len(points_block), common, common_share))
overlap_rows.sort(reverse=True)

say("")
say("columns: name | rows as society | rows as phase_block | pins as society | pins as phase_block"
    " | pins in common | common as percent of the smaller pin set (-1 = no pins)")
for total, name, n_soc, n_blk, pins_soc, pins_blk, common, common_share in overlap_rows[:TOP_N]:
    say(name + " | " + str(n_soc) + " | " + str(n_blk) + " | " + str(pins_soc)
        + " | " + str(pins_blk) + " | " + str(common) + " | " + str(common_share))

# ---------- PART 3: phase_block names under more than one society ----------
say("")
say("=== PART 3: phase_block names that appear under more than one society ===")
with_block = data.dropna(subset=["phase_block_raw"])
parent_table = with_block.groupby("phase_block_raw")["society_raw"].agg(["nunique", "size"])
multi = parent_table[(parent_table["nunique"] > 1) & (parent_table["size"] >= MIN_ROWS)]
multi = multi.sort_values("size", ascending=False)
say("count (with at least " + str(MIN_ROWS) + " rows): " + str(len(multi)))
for name in multi.head(TOP_N).index:
    parents = with_block[with_block["phase_block_raw"] == name]["society_raw"].value_counts().head(4)
    parent_text = " ; ".join(str(parent) + " (" + str(count) + ")" for parent, count in parents.items())
    say(name + " | " + str(multi.loc[name, "size"]) + " rows | parents: " + parent_text)

# Save the report (utf-8)
os.makedirs(".notes", exist_ok=True)
say("")
say("saved: " + REPORT_FILE)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")
