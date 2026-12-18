"""Read-only audit of society and phase_block names in the stage 2 file (step 2.8).

Goal: see how messy the society names are before we write a mapping.
Parts: spelling variants, size and coordinate spread of each society,
pairs of societies at the same place, and the phase_block structure.
Only place names, counts and coordinates are printed. No listing text.
"""

import os
import re

import pandas as pd

STAGE2_FILE = "data/interim/karachi_2026_stage2.csv"
REPORT_FILE = ".notes/audit_2026_society_output.txt"

BIG_SOCIETY_ROWS = 30       # societies with at least this many rows are listed one by one
PAIR_MIN_ROWS = 20          # a society needs this many rows to be used in the pair check
PAIR_MAX_KM = 0.5           # two centers closer than this are a candidate pair
KM_PER_DEGREE_LAT = 111.0
KM_PER_DEGREE_LON = 100.7   # at the latitude of Karachi (about 24.9 degrees north)
SMALL_LIST_SIZE = 40
MAX_PAIRS_PRINTED = 40

report_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    report_lines.append(str(text))


def simple_name(name):
    """Keep lower case letters and digits only, so spelling marks do not matter."""
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def name_words(name):
    """Return the set of words in a name."""
    return set(re.findall(r"[a-z0-9]+", str(name).lower()))


def distance_km(lat1, lon1, lat2, lon2):
    """Approximate distance in km between two points (good enough inside one city)."""
    d_lat = (lat1 - lat2) * KM_PER_DEGREE_LAT
    d_lon = (lon1 - lon2) * KM_PER_DEGREE_LON
    return (d_lat ** 2 + d_lon ** 2) ** 0.5


data = pd.read_csv(STAGE2_FILE)
data["latitude"] = pd.to_numeric(data["latitude"], errors="coerce")
data["longitude"] = pd.to_numeric(data["longitude"], errors="coerce")
say("rows: " + str(len(data)))

# ---------- PART 1: overview ----------
say("")
say("=== PART 1: overview ===")
say("society_raw missing: " + str(int(data["society_raw"].isna().sum()))
    + " | unique society_raw: " + str(data["society_raw"].nunique()))
say("phase_block_raw missing: " + str(int(data["phase_block_raw"].isna().sum()))
    + " | unique phase_block_raw: " + str(data["phase_block_raw"].nunique()))
say("rows without coordinates: " + str(int(data["latitude"].isna().sum())))

society_counts = data["society_raw"].value_counts()

# ---------- PART 2: spelling variants ----------
say("")
say("=== PART 2: names that differ only by case, spaces or marks ===")
groups = {}
for name in society_counts.index:
    key = simple_name(name)
    if key not in groups:
        groups[key] = []
    groups[key].append(name)
say("unique names: " + str(len(society_counts)) + " | after removing marks and case: " + str(len(groups)))
for names in groups.values():
    if len(names) > 1:
        say(" ; ".join(name + " (" + str(society_counts[name]) + ")" for name in names))

# ---------- PART 3: size and coordinate spread of every society ----------
society_rows = []
for name, group in data.groupby("society_raw"):
    coords = group.dropna(subset=["latitude", "longitude"])
    center_lat = float("nan")
    center_lon = float("nan")
    median_km = float("nan")
    p90_km = float("nan")
    if len(coords) > 0:
        center_lat = coords["latitude"].median()
        center_lon = coords["longitude"].median()
        distances = distance_km(coords["latitude"], coords["longitude"], center_lat, center_lon)
        median_km = distances.median()
        p90_km = distances.quantile(0.9)
    society_rows.append({
        "society": name,
        "rows": len(group),
        "sale": int((group["purpose"] == "sale").sum()),
        "rent": int((group["purpose"] == "rent").sum()),
        "phases": int(group["phase_block_raw"].nunique()),
        "center_lat": center_lat,
        "center_lon": center_lon,
        "median_km": median_km,
        "p90_km": p90_km,
    })
table = pd.DataFrame(society_rows).sort_values("rows", ascending=False)

big = table[table["rows"] >= BIG_SOCIETY_ROWS]
small = table[table["rows"] < BIG_SOCIETY_ROWS]

say("")
say("=== PART 3: societies with at least " + str(BIG_SOCIETY_ROWS) + " rows (" + str(len(big)) + ") ===")
say("columns: society | rows | sale | rent | phases | center lat, lon | median km | p90 km (distance to center)")
for row in big.itertuples():
    say(
        str(row.society) + " | " + str(row.rows) + " | " + str(row.sale) + " | " + str(row.rent)
        + " | " + str(row.phases)
        + " | " + str(round(row.center_lat, 3)) + ", " + str(round(row.center_lon, 3))
        + " | " + str(round(row.median_km, 1)) + " | " + str(round(row.p90_km, 1))
    )

say("")
say("=== small societies (under " + str(BIG_SOCIETY_ROWS) + " rows) ===")
say("count: " + str(len(small)) + " | rows covered: " + str(int(small["rows"].sum()))
    + " (" + str(round(small["rows"].sum() / len(data) * 100, 1)) + " percent of all rows)")
say("the " + str(SMALL_LIST_SIZE) + " largest of them (name | rows):")
for row in small.head(SMALL_LIST_SIZE).itertuples():
    say(str(row.society) + " | " + str(row.rows))

# ---------- PART 4: pairs of societies at the same place ----------
say("")
say("=== PART 4: pairs of societies with centers within " + str(PAIR_MAX_KM) + " km ===")
candidates = table[(table["rows"] >= PAIR_MIN_ROWS) & table["center_lat"].notna()].to_dict("records")
pairs_shared = []   # pairs whose names share a word (likely the same area)
pairs_other = []    # pairs with no shared word (different areas that share a pin)
for i in range(len(candidates)):
    for j in range(i + 1, len(candidates)):
        a = candidates[i]
        b = candidates[j]
        km = distance_km(a["center_lat"], a["center_lon"], b["center_lat"], b["center_lon"])
        if km > PAIR_MAX_KM:
            continue
        shared = name_words(a["society"]) & name_words(b["society"])
        line = (round(km, 2), str(a["society"]), a["rows"], str(b["society"]), b["rows"])
        if len(shared) > 0:
            pairs_shared.append(line)
        else:
            pairs_other.append(line)
pairs_shared.sort()
pairs_other.sort()
say("pairs with a shared word in the name: " + str(len(pairs_shared)))
say("pairs without a shared word: " + str(len(pairs_other)))
say("")
say("shared word pairs (km | society A | rows | society B | rows):")
for km, name_a, rows_a, name_b, rows_b in pairs_shared[:MAX_PAIRS_PRINTED]:
    say(str(km) + " | " + name_a + " | " + str(rows_a) + " | " + name_b + " | " + str(rows_b))
say("")
say("pairs without a shared word, first 15:")
for km, name_a, rows_a, name_b, rows_b in pairs_other[:15]:
    say(str(km) + " | " + name_a + " | " + str(rows_a) + " | " + name_b + " | " + str(rows_b))

# ---------- PART 5: phase_block structure inside the 6 largest societies ----------
say("")
say("=== PART 5: phase_block_raw inside the 6 largest societies (top 8, includes missing) ===")
for name in table["society"].head(6):
    say("--- " + str(name) + " ---")
    part = data[data["society_raw"] == name]
    say(part["phase_block_raw"].value_counts(dropna=False).head(8).to_string())

# ---------- PART 6: most common words in society names ----------
say("")
say("=== PART 6: words used in the most different society names (top 20) ===")
word_counts = {}
for name in society_counts.index:
    for word in name_words(name):
        word_counts[word] = word_counts.get(word, 0) + 1
top_words = sorted(word_counts.items(), key=lambda item: item[1], reverse=True)[:20]
say(" | ".join(word + " " + str(count) for word, count in top_words))

# Save the report (utf-8)
os.makedirs(".notes", exist_ok=True)
say("")
say("saved: " + REPORT_FILE)
with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(report_lines) + "\n")
