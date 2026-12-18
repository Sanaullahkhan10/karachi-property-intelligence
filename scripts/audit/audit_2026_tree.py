"""Read-only audit of the place hierarchy in the stage 2 file (step 2.10).

From step 2.9 we know that the location text has two parts:
  child, parent   (example: Emaar Crescent Bay, DHA Phase 8)
  place, Karachi  (only one level)
In the stage 2 columns: phase_block_raw is the child and society_raw is the parent.
For rows with only one level, the place is in society_raw and phase_block_raw is empty.
So: leaf = phase_block_raw if it exists, else society_raw. parent = society_raw if phase_block_raw exists.

Parts:
  1. Is the hierarchy a clean tree? (one parent per name, no loops)
  2. How deep is it? Which names are the roots?
  3. Is it geographic? (the child centre should lie inside the parent area)
  4. Roll-up test: use the most specific name that has enough rows, else its parent.
Only place names, counts and distances are printed. No listing text.
"""

import os

import numpy as np
import pandas as pd

STAGE2_FILE = "data/interim/karachi_2026_stage2.csv"
REPORT_FILE = ".notes/audit_2026_tree_output.txt"

MAX_STEPS = 6                       # a chain longer than this is reported as too deep
NEST_MIN_ROWS = 30                  # names with fewer rows are skipped in the geography test
ROLL_UP_TESTS = [20, 30, 50, 100]   # minimum rows per area in the roll-up test
MAIN_MIN_ROWS = 30                  # the roll-up setting we look at more closely
WIDE_KM = 8.0                       # an area with a p90 distance above this is called wide
TOP_N = 12
KM_PER_DEGREE_LAT = 111.0
KM_PER_DEGREE_LON = 100.7           # at the latitude of Karachi (about 24.9 degrees north)

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def distance_km(lat1, lon1, lat2, lon2):
    """Approximate distance in km between points (good enough inside one city)."""
    d_lat = (lat1 - lat2) * KM_PER_DEGREE_LAT
    d_lon = (lon1 - lon2) * KM_PER_DEGREE_LON
    return (d_lat ** 2 + d_lon ** 2) ** 0.5


def get_chain(name, parent_of):
    """Walk from a name up to its root. Return (list of names, status)."""
    chain = [name]
    status = "ok"
    while True:
        up = parent_of.get(chain[-1])
        if up is None:
            break
        if up in chain:
            status = "loop"
            break
        if len(chain) >= MAX_STEPS:
            status = "too_deep"
            break
        chain.append(up)
    return chain, status


# ---------- Load stage 2 and define leaf and parent ----------
data = pd.read_csv(
    STAGE2_FILE,
    usecols=["row_id", "purpose", "society_raw", "phase_block_raw", "latitude", "longitude"],
)
data["latitude"] = pd.to_numeric(data["latitude"], errors="coerce")
data["longitude"] = pd.to_numeric(data["longitude"], errors="coerce")
has_parent = data["phase_block_raw"].notna()
data["leaf"] = data["phase_block_raw"].where(has_parent, data["society_raw"])
data["parent"] = data["society_raw"].where(has_parent)
lat = data["latitude"].to_numpy()
lon = data["longitude"].to_numpy()

say("rows: " + str(len(data)) + " | rows with a parent: " + str(int(has_parent.sum()))
    + " | rows with one level only: " + str(int((~has_parent).sum())))

# ---------- PART 1: is the hierarchy a clean tree? ----------
edges = data[has_parent].groupby(["leaf", "parent"]).size().reset_index(name="rows")
say("")
say("=== PART 1: is the hierarchy a clean tree? ===")
say("distinct child-parent pairs: " + str(len(edges))
    + " | distinct children: " + str(edges["leaf"].nunique())
    + " | distinct parents: " + str(edges["parent"].nunique()))
say("pairs where child equals parent: " + str(int((edges["leaf"] == edges["parent"]).sum())))

parent_count = edges.groupby("leaf")["parent"].nunique()
multi_names = parent_count[parent_count > 1].index
multi_edges = edges[edges["leaf"].isin(multi_names)]
say("children with more than one parent: " + str(len(multi_names))
    + " (rows involved: " + str(int(multi_edges["rows"].sum())) + ")")
multi_rows = multi_edges.groupby("leaf")["rows"].sum().sort_values(ascending=False)
for name in multi_rows.head(TOP_N).index:
    options = multi_edges[multi_edges["leaf"] == name].sort_values("rows", ascending=False)
    text = " ; ".join(str(p) + " (" + str(r) + ")" for p, r in zip(options["parent"], options["rows"]))
    say(str(name) + " | parents: " + text)

# For each child we keep its most common parent (ties: alphabetical)
best_edges = edges.sort_values(["leaf", "rows", "parent"], ascending=[True, False, True])
best_edges = best_edges.drop_duplicates("leaf")
parent_of = dict(zip(best_edges["leaf"], best_edges["parent"]))

# ---------- Chains, depth, roots, members of every name ----------
chain_info = {}
for name in data["leaf"].unique():
    chain_info[name] = get_chain(name, parent_of)

data["depth"] = data["leaf"].map(lambda name: len(chain_info[name][0]))
data["chain_status"] = data["leaf"].map(lambda name: chain_info[name][1])
data["root"] = data["leaf"].map(lambda name: chain_info[name][0][-1])

# members[name] = row positions of all rows that belong to this name or to anything below it
members = {}
for position, name in enumerate(data["leaf"]):
    for step_name in chain_info[name][0]:
        if step_name not in members:
            members[step_name] = []
        members[step_name].append(position)
subtree_rows = {name: len(positions) for name, positions in members.items()}


def centre_of(positions):
    """Return (center lat, center lon, p90 distance in km) for these row positions, or None."""
    lat_values = lat[positions]
    lon_values = lon[positions]
    ok = ~np.isnan(lat_values) & ~np.isnan(lon_values)
    if ok.sum() == 0:
        return None
    center_lat = float(np.median(lat_values[ok]))
    center_lon = float(np.median(lon_values[ok]))
    distances = distance_km(lat_values[ok], lon_values[ok], center_lat, center_lon)
    return center_lat, center_lon, float(np.percentile(distances, 90))


centre_cache = {}


def get_centre(name):
    """Centre of all rows under a name (cached)."""
    if name not in centre_cache:
        centre_cache[name] = centre_of(np.array(members[name]))
    return centre_cache[name]


# ---------- PART 2: depth and roots ----------
say("")
say("=== PART 2: depth and roots ===")
say("levels per row (1 = no parent):")
say(data["depth"].value_counts().sort_index().to_string())
say("chain status (rows):")
say(data["chain_status"].value_counts().to_string())

parent_names = set(edges["parent"])
mid_names = [name for name in parent_names if name in parent_of and parent_of[name] != name]
mid_names.sort(key=lambda name: subtree_rows.get(name, 0), reverse=True)
say("")
say("names that are a parent and also have a parent (mid level): " + str(len(mid_names)))
say("largest of them (name | rows under it | its parent | children):")
for name in mid_names[:TOP_N]:
    children = edges[edges["parent"] == name]["leaf"].nunique()
    say(str(name) + " | " + str(subtree_rows.get(name, 0)) + " | " + str(parent_of[name]) + " | " + str(children))

root_rows = data.groupby("root").size().sort_values(ascending=False)
root_names = data.groupby("root")["leaf"].nunique()
small_roots = root_rows[root_rows < NEST_MIN_ROWS]
say("")
say("distinct roots: " + str(len(root_rows)) + " | roots with under " + str(NEST_MIN_ROWS)
    + " rows: " + str(len(small_roots)) + " (rows: " + str(int(small_roots.sum())) + ")")
say("largest roots (root | rows | distinct names under it):")
for name in root_rows.head(TOP_N).index:
    say(str(name) + " | " + str(int(root_rows[name])) + " | " + str(int(root_names[name])))

# ---------- PART 3: does the hierarchy follow geography? ----------
say("")
say("=== PART 3: child centre versus parent centre (names with at least "
    + str(NEST_MIN_ROWS) + " rows) ===")
tested = []
for name, parent in parent_of.items():
    if name == parent:
        continue
    if subtree_rows.get(name, 0) < NEST_MIN_ROWS or subtree_rows.get(parent, 0) < NEST_MIN_ROWS:
        continue
    child_centre = get_centre(name)
    parent_centre = get_centre(parent)
    if child_centre is None or parent_centre is None:
        continue
    km = distance_km(child_centre[0], child_centre[1], parent_centre[0], parent_centre[1])
    tested.append((km, str(name), subtree_rows[name], str(parent), subtree_rows[parent], parent_centre[2]))
tested.sort(reverse=True)
say("pairs tested: " + str(len(tested)))
if len(tested) > 0:
    km_values = np.array([item[0] for item in tested])
    inside = sum(1 for item in tested if item[0] <= item[5])
    say("distance child centre to parent centre (km): median " + str(round(float(np.median(km_values)), 2))
        + " | p90 " + str(round(float(np.percentile(km_values, 90)), 2))
        + " | max " + str(round(float(km_values.max()), 2)))
    say("child centre inside the parent area (distance not above the parent p90 radius): "
        + str(inside) + " of " + str(len(tested)))
    say("largest distances (km | child | child rows | parent | parent rows | parent p90 radius km):")
    for km, child, child_rows, parent, parent_rows, radius in tested[:TOP_N]:
        say(str(round(km, 2)) + " | " + child + " | " + str(child_rows) + " | " + parent
            + " | " + str(parent_rows) + " | " + str(round(radius, 2)))

# ---------- PART 4: roll-up test ----------
say("")
say("=== PART 4: roll-up test (area = most specific name with enough rows under it) ===")
main_areas = None
for min_rows in ROLL_UP_TESTS:
    area_of_leaf = {}
    for name, info in chain_info.items():
        chain = info[0]
        chosen = chain[-1]       # if no name is big enough we stay at the root
        for step_name in chain:
            if subtree_rows[step_name] >= min_rows:
                chosen = step_name
                break
        area_of_leaf[name] = chosen
    areas = data["leaf"].map(area_of_leaf)
    counts = areas.value_counts()
    rolled_share = round((areas != data["leaf"]).mean() * 100, 1)
    under = counts[counts < min_rows]
    say("min rows " + str(min_rows)
        + " | areas " + str(len(counts))
        + " | rows moved to a parent " + str(rolled_share) + " percent"
        + " | areas still under the minimum " + str(len(under))
        + " (rows " + str(int(under.sum())) + ")"
        + " | largest area " + str(counts.index[0]) + " with " + str(int(counts.iloc[0])) + " rows")
    if min_rows == MAIN_MIN_ROWS:
        main_areas = areas

# Look closer at the main setting
main_counts = main_areas.value_counts()
say("")
say("--- min rows " + str(MAIN_MIN_ROWS) + ": the " + str(TOP_N) + " largest areas (area | rows) ---")
for name in main_counts.head(TOP_N).index:
    say(str(name) + " | " + str(int(main_counts[name])))

wide = []
for name in main_counts.index:
    info = centre_of(np.flatnonzero((main_areas == name).to_numpy()))
    if info is not None and info[2] > WIDE_KM:
        wide.append((info[2], str(name), int(main_counts[name])))
wide.sort(reverse=True)
say("")
say("--- min rows " + str(MAIN_MIN_ROWS) + ": wide areas, p90 distance above " + str(WIDE_KM)
    + " km (" + str(len(wide)) + " areas, rows " + str(sum(item[2] for item in wide)) + ") ---")
for radius, name, rows in wide:
    say(name + " | " + str(rows) + " rows | p90 " + str(round(radius, 1)) + " km")

# Save the report (utf-8)
os.makedirs(".notes", exist_ok=True)
say("")
say("saved: " + REPORT_FILE)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")
