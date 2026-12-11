"""Stage 3 cleaning for the 2026 Karachi file: place hierarchy and area column.

Input : data/interim/karachi_2026_stage2.csv
Output: data/interim/karachi_2026_stage3.csv   (stage 2 plus area columns)
        data/interim/area_centroids_2026.csv   (one row per area, no listing data)
        .notes/cleaning_stage3_report.txt

Idea: the location text is "child, parent" (for example "DHA Phase 8, DHA Defence").
We build a tree (child -> parent) from the data. Then every row gets an area:
the most specific place that has enough rows. A place with too few rows gives
its rows to its parent.
"""

import os
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

# ---------- settings ----------
IN_FILE = os.path.join("data", "interim", "karachi_2026_stage2.csv")
OUT_FILE = os.path.join("data", "interim", "karachi_2026_stage3.csv")
CENTROID_FILE = os.path.join("data", "interim", "area_centroids_2026.csv")
REPORT_FILE = os.path.join(".notes", "cleaning_stage3_report.txt")

MIN_ROWS = 30    # an area needs at least this many rows
WIDE_KM = 8.0    # p90 distance from the area centre above this means a wide area
MAX_DEPTH = 10   # safety limit when walking up the tree

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def clean_name(value):
    """Return a stripped text, or None when the value is empty."""
    if pd.isna(value):
        return None
    text = str(value).strip()
    if text == "":
        return None
    return text


def km_between(lat1, lon1, lat2, lon2):
    """Distance in km between points (haversine formula)."""
    earth_radius = 6371.0
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = np.radians(lon2) - np.radians(lon1)
    a = np.sin(d_phi / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(d_lambda / 2) ** 2
    return 2 * earth_radius * np.arcsin(np.sqrt(a))


# ---------- 1. load the file and check the columns we need ----------
df = pd.read_csv(IN_FILE, low_memory=False)
rows_in = len(df)
say("rows in: " + str(rows_in))

needed = ["society_raw", "phase_block_raw", "latitude", "longitude"]
missing = [c for c in needed if c not in df.columns]
if missing:
    print("Missing columns: " + str(missing))
    print("Columns in the file: " + str(list(df.columns)))
    raise SystemExit(1)

# ---------- 2. read the two location levels ----------
# society_raw = last part of the location (parent), phase_block_raw = first part (child).
# For "place, Karachi" rows the place is in society_raw and phase_block_raw is empty.
parents = [clean_name(v) for v in df["society_raw"]]
children = [clean_name(v) for v in df["phase_block_raw"]]

# the most specific place of each row
leaf_names = []
for child, parent in zip(children, parents):
    if child is not None:
        leaf_names.append(child)
    else:
        leaf_names.append(parent)  # None when the row has no location

# ---------- 3. build the tree: child -> parent ----------
edge_counts = defaultdict(Counter)
for child, parent in zip(children, parents):
    if child is not None and parent is not None:
        edge_counts[child][parent] += 1

parent_of = {}
conflict_names = {}
for child, counter in edge_counts.items():
    ranked = counter.most_common()
    parent_of[child] = ranked[0][0]  # the majority parent wins
    if len(ranked) > 1:
        conflict_names[child] = ranked


def chain_of(name):
    """List of names from the place itself up to its root."""
    chain = [name]
    while chain[-1] in parent_of and len(chain) < MAX_DEPTH:
        next_name = parent_of[chain[-1]]
        if next_name in chain:  # loop guard (the audit found no loops)
            break
        chain.append(next_name)
    return chain


all_names = set(n for n in leaf_names if n is not None)
all_names.update(parent_of.keys())
all_names.update(parent_of.values())
chain_cache = {name: chain_of(name) for name in all_names}

# ---------- 4. roll-up: small places give their rows to the parent ----------
own_rows = Counter(n for n in leaf_names if n is not None)
total = defaultdict(int)
for name, count in own_rows.items():
    total[name] = count

# deepest places first, so a parent has received the rows of all its children
names_deep_first = sorted(all_names, key=lambda n: len(chain_cache[n]), reverse=True)

moves_to = {}  # place -> parent that receives its rows
for name in names_deep_first:
    has_parent = name in parent_of
    if total[name] >= MIN_ROWS or not has_parent:
        continue  # this place keeps its own name
    moves_to[name] = parent_of[name]
    total[parent_of[name]] += total[name]


def final_area(name):
    """Follow the moves until we reach a place that keeps its own name."""
    steps = 0
    while name in moves_to and steps < MAX_DEPTH:
        name = moves_to[name]
        steps += 1
    return name


area_of = {name: final_area(name) for name in all_names}

# ---------- 5. add the area columns to every row ----------
df["area_leaf"] = leaf_names
df["area"] = [None if leaf is None else area_of[leaf] for leaf in leaf_names]
df["area_rolled_up"] = (df["area"] != df["area_leaf"]) & df["area"].notna()

# flag rows whose own parent text differs from the majority parent in the tree
conflict_flags = []
for child, parent in zip(children, parents):
    if child is not None and parent is not None and parent_of.get(child) != parent:
        conflict_flags.append(True)
    else:
        conflict_flags.append(False)
df["area_parent_conflict"] = conflict_flags

root_of = {name: chain_cache[name][-1] for name in all_names}
level_of = {name: len(chain_cache[name]) for name in all_names}
df["area_parent"] = df["area"].map(parent_of)
df["area_root"] = df["area"].map(root_of)
df["area_level"] = df["area"].map(level_of).astype("Int64")
df["area_rows"] = df["area"].map(df["area"].value_counts()).astype("Int64")

# ---------- 6. one row per area: centre, spread and quality ----------
coords = pd.DataFrame({
    "latitude": pd.to_numeric(df["latitude"], errors="coerce"),
    "longitude": pd.to_numeric(df["longitude"], errors="coerce"),
})

table_rows = []
for area_name, group in df[df["area"].notna()].groupby("area"):
    n_rows = len(group)
    points = coords.loc[group.index].dropna()
    if len(points) >= 3:
        centre_lat = points["latitude"].median()
        centre_lon = points["longitude"].median()
        distances = km_between(points["latitude"].values, points["longitude"].values,
                               centre_lat, centre_lon)
        p90 = round(float(np.percentile(distances, 90)), 2)
    else:
        centre_lat = np.nan
        centre_lon = np.nan
        p90 = np.nan

    if n_rows < MIN_ROWS:
        quality = "small"
    elif p90 > WIDE_KM:
        quality = "wide"
    else:
        quality = "ok"

    table_rows.append({
        "area": area_name,
        "area_parent": parent_of.get(area_name),
        "area_root": root_of[area_name],
        "area_level": level_of[area_name],
        "rows": n_rows,
        "rows_with_coords": len(points),
        "centre_lat": centre_lat,
        "centre_lon": centre_lon,
        "p90_km": p90,
        "area_quality": quality,
    })

table = pd.DataFrame(table_rows)
quality_by_area = dict(zip(table["area"], table["area_quality"]))
df["area_quality"] = df["area"].map(quality_by_area)
df.loc[df["area"].isna(), "area_quality"] = "no_location"

# ---------- 7. report ----------
n_loc = int(df["area"].notna().sum())
moved = int(df["area_rolled_up"].sum())
say("")
say("settings: MIN_ROWS " + str(MIN_ROWS) + ", WIDE_KM " + str(WIDE_KM))
say("rows with a place name: " + str(n_loc) + " | rows without: " + str(rows_in - n_loc))
say("areas: " + str(len(table)))
say("rows moved to a parent: " + str(moved) + " (" + str(round(100.0 * moved / n_loc, 1)) + " percent)")
say("")
say("area quality (areas | rows):")
for quality in ["ok", "small", "wide"]:
    part = table[table["area_quality"] == quality]
    say("  " + quality + ": " + str(len(part)) + " areas | " + str(int(part["rows"].sum())) + " rows")
say("")
say("area_level (1 = top of the tree), rows:")
say(df["area_level"].value_counts().sort_index().to_string())


def show(part, how_many):
    """Print area | rows | p90 for the first rows of a table."""
    for area_name, n_rows, p90 in zip(part["area"].head(how_many), part["rows"].head(how_many),
                                      part["p90_km"].head(how_many)):
        say("  " + str(area_name) + " | " + str(int(n_rows)) + " rows | p90 " + str(p90) + " km")


say("")
say("12 largest areas:")
show(table.sort_values("rows", ascending=False), 12)
say("")
say("wide areas (all):")
show(table[table["area_quality"] == "wide"].sort_values("p90_km", ascending=False), 50)
say("")
say("ok areas with the largest spread (to judge the 8 km limit):")
show(table[table["area_quality"] == "ok"].sort_values("p90_km", ascending=False), 8)

has_children = set(parent_of.values())
small_umbrella = table[(table["area_quality"] == "small") & (table["area"].isin(has_children))]
say("")
say("small areas that are parents of other places (left-over rows): " + str(len(small_umbrella))
    + " | rows " + str(int(small_umbrella["rows"].sum())))
show(small_umbrella.sort_values("rows", ascending=False), 10)

say("")
say("children with more than one parent (majority parent is used):")
for name, ranked in conflict_names.items():
    say("  " + name + " | " + " ; ".join(p + " (" + str(c) + ")" for p, c in ranked))
say("rows flagged area_parent_conflict: " + str(int(df["area_parent_conflict"].sum())))

# ---------- 8. self checks ----------
checks = []
checks.append(("same row count as the input", len(df) == rows_in))
n_leaf = sum(1 for n in leaf_names if n is not None)
checks.append(("every row with a place name has an area", n_loc == n_leaf))
checks.append(("area row counts equal the rolled up totals",
               all(n_rows == total[name] for name, n_rows in zip(table["area"], table["rows"]))))
checks.append(("ok and wide areas have at least MIN_ROWS rows",
               bool((table.loc[table["area_quality"] != "small", "rows"] >= MIN_ROWS).all())))
checks.append(("small areas are roots (no parent)",
               all(name not in parent_of for name in table.loc[table["area_quality"] == "small", "area"])))
checks.append(("every chain reaches a root", all(chain_cache[n][-1] not in parent_of for n in all_names)))

say("")
all_ok = True
for label, passed in checks:
    say(("PASS: " if passed else "FAIL: ") + label)
    if not passed:
        all_ok = False

# ---------- 9. save ----------
os.makedirs(".notes", exist_ok=True)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")

if not all_ok:
    print("A self check failed. Output files were NOT written.")
    raise SystemExit(1)

df.to_csv(OUT_FILE, index=False)
table.to_csv(CENTROID_FILE, index=False)
print("saved: " + OUT_FILE)
print("saved: " + CENTROID_FILE)
print("saved: " + REPORT_FILE)
