"""Export the area price statistics to data/processed/area_price_stats_2026.csv.

Run src/build_database.py and src/run_sql_views.py first.
The file holds aggregates only: no listing rows and no listing text.
"""
import sys

import duckdb
import pandas as pd

from export_utils import AREA_TABLE_COLUMNS, KEY_COLUMNS, area_table_problems

DB_FILE = "data/interim/khi_atlas.duckdb"
OUTPUT_FILE = "data/processed/area_price_stats_2026.csv"

# 1. Read the view
con = duckdb.connect(DB_FILE, read_only=True)
table = con.execute(
    "SELECT " + ", ".join(AREA_TABLE_COLUMNS)
    + " FROM v_area_price_stats ORDER BY purpose, type_group, area"
).df()
con.close()

# 2. Check the table before it is saved
problems = area_table_problems(table)
if problems:
    for problem in problems:
        print("FAIL " + problem)
    sys.exit(1)
print("PASS table checks")

# 3. Save it, read it back and compare with the view
table.to_csv(OUTPUT_FILE, index=False)
saved = pd.read_csv(OUTPUT_FILE, keep_default_na=False)
failed = []
if len(saved) != len(table) or not saved[KEY_COLUMNS].equals(table[KEY_COLUMNS]):
    failed.append("saved keys differ from the view")
for name in AREA_TABLE_COLUMNS[3:]:
    if (saved[name] - table[name]).abs().max() >= 0.01:
        failed.append("saved numbers differ in " + name)
for problem in failed:
    print("FAIL " + problem)
if failed:
    sys.exit(1)
print("PASS saved file matches the view")

# 4. Short summary
print()
print("rows: " + str(len(saved)) + " | listings covered: " + str(int(saved["listings"].sum())))
print(saved.groupby(["purpose", "type_group"]).size().to_string())
sale_flats = saved[(saved["purpose"] == "sale") & (saved["type_group"] == "flat")]
sale_flats = sale_flats.sort_values("median_price_per_sq_yd")
columns = ["area", "listings", "median_price_per_sq_yd"]
print()
print("sale flats: 3 lowest and 3 highest median price per sq yd")
print(pd.concat([sale_flats.head(3), sale_flats.tail(3)])[columns].to_string(index=False))
