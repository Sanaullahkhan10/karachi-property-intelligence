"""Export the area yield table to data/processed/area_yield_2026.csv.

Run src/build_database.py and src/run_sql_views.py first.
The file holds aggregates only: no listing rows and no listing text.
"""
import sys

import duckdb
import pandas as pd

from export_yield_utils import (
    YIELD_KEY_COLUMNS,
    YIELD_TABLE_COLUMNS,
    yield_table_problems,
)

DB_FILE = "data/interim/khi_atlas.duckdb"
OUTPUT_FILE = "data/processed/area_yield_2026.csv"

# 1. Read the view
con = duckdb.connect(DB_FILE, read_only=True)
table = con.execute(
    "SELECT " + ", ".join(YIELD_TABLE_COLUMNS)
    + " FROM v_area_yield ORDER BY type_group, area"
).df()
con.close()

# 2. Check the table before it is saved
problems = yield_table_problems(table)
if problems:
    for problem in problems:
        print("FAIL " + problem)
    sys.exit(1)
print("PASS table checks")

# 3. Save it, read it back and compare with the view
table.to_csv(OUTPUT_FILE, index=False)
saved = pd.read_csv(OUTPUT_FILE, keep_default_na=False)
failed = []
if len(saved) != len(table) or not saved[YIELD_KEY_COLUMNS].equals(table[YIELD_KEY_COLUMNS]):
    failed.append("saved keys differ from the view")
for name in YIELD_TABLE_COLUMNS[2:]:
    if (saved[name] - table[name]).abs().max() >= 0.01:
        failed.append("saved numbers differ in " + name)
for problem in failed:
    print("FAIL " + problem)
if failed:
    sys.exit(1)
print("PASS saved file matches the view")

# 4. Short summary
yields = saved["gross_yield_percent"]
noisy = (saved["sale_listings"] < 20) | (saved["rent_listings"] < 20)
print()
print("rows: " + str(len(saved)))
print(saved.groupby("type_group").size().to_string())
print("gross yield percent: median " + str(round(yields.median(), 2))
      + " | p10 " + str(round(yields.quantile(0.1), 2))
      + " | p90 " + str(round(yields.quantile(0.9), 2)))
print("groups with 10 to 19 sale or rent listings: " + str(int(noisy.sum())))
