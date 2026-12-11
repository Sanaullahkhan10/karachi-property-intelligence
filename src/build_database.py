"""Build the local DuckDB database from the stage 4 file and run self checks.

Output: data/interim/khi_atlas.duckdb (git-ignored), table listings.
Run it again after any cleaning change.
"""
import sys

import pandas as pd

from database_utils import build_listings_table

INPUT_FILE = "data/interim/karachi_2026_stage4.csv"
DB_FILE = "data/interim/khi_atlas.duckdb"

failed = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failed.append(name)


stage4 = pd.read_csv(INPUT_FILE, low_memory=False)
con = build_listings_table(INPUT_FILE, DB_FILE)

# 1. Counts must match the stage 4 file
db_rows = con.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
check("row count matches the stage 4 file", db_rows == len(stage4))
db_ready = con.execute("SELECT COUNT(*) FROM listings WHERE model_ready = 1").fetchone()[0]
check("model_ready count matches", db_ready == int(stage4["model_ready"].sum()))
db_ids = con.execute("SELECT COUNT(DISTINCT row_id) FROM listings").fetchone()[0]
check("row_id is unique", db_ids == len(stage4))

# 2. The SQL median must equal the pandas median for one group
group = stage4[
    (stage4["purpose"] == "sale")
    & (stage4["type_group"] == "flat")
    & (stage4["model_ready"] == 1)
    & (stage4["area_quality"] != "wide")
]
sql_median = con.execute(
    "SELECT MEDIAN(price_per_sq_yd) FROM listings WHERE purpose = 'sale' "
    "AND type_group = 'flat' AND model_ready = 1 AND area_quality <> 'wide'"
).fetchone()[0]
check("SQL median equals pandas median (sale flat)",
      abs(sql_median - group["price_per_sq_yd"].median()) < 0.01)

# 3. Missing values must stay missing (NULL), never become 0
db_null_age = con.execute(
    "SELECT COUNT(*) FROM listings WHERE property_age IS NULL"
).fetchone()[0]
check("property_age missing stays NULL", db_null_age == int(stage4["property_age"].isna().sum()))

# Short summary
print()
print("rows in listings: " + str(db_rows) + " | model_ready: " + str(db_ready))
print("model_ready rows by purpose and type_group")
summary = con.execute(
    "SELECT purpose, type_group, COUNT(*) FROM listings WHERE model_ready = 1 "
    "GROUP BY 1, 2 ORDER BY 1, 2"
).fetchall()
for purpose, type_group, count in summary:
    print("  " + purpose + " | " + type_group + " | " + str(count))
con.close()

if failed:
    sys.exit(1)
