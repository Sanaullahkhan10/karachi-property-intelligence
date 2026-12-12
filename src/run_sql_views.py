"""Create the SQL views in data/interim/khi_atlas.duckdb and run self checks.

Run src/build_database.py first.
Every .sql file in the sql folder runs in name order.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

from database_utils import run_sql_file

DB_FILE = "data/interim/khi_atlas.duckdb"
STAGE4_FILE = "data/interim/karachi_2026_stage4.csv"
SQL_FOLDER = Path("sql")
MIN_LISTINGS = 30
KEYS = ["purpose", "type_group", "area"]

failed = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failed.append(name)


con = duckdb.connect(DB_FILE)

# 1. Create the views from every SQL file
for sql_file in sorted(SQL_FOLDER.glob("*.sql")):
    count = run_sql_file(con, sql_file)
    print("ran " + sql_file.name + ": " + str(count) + " statements")

# 2. Rebuild the expected rows in pandas from the stage 4 file
stage4 = pd.read_csv(STAGE4_FILE, low_memory=False)
usable = stage4[(stage4["model_ready"] == 1) & (stage4["area_quality"] != "wide")]
# Commercial plots are not in the view (step 3.31), so they are not expected here
is_commercial_flag = usable["is_commercial"].fillna(False).astype(bool)
usable = usable[~((usable["type_group"] == "plot") & is_commercial_flag)]

# 3. Row checks on v_price_listings
view_rows = con.execute("SELECT COUNT(*) FROM v_price_listings").fetchone()[0]
check("v_price_listings has the same rows as pandas", view_rows == len(usable))
wide_rows = con.execute(
    "SELECT COUNT(*) FROM v_price_listings WHERE area_quality = 'wide'"
).fetchone()[0]
check("no wide area rows in v_price_listings", wide_rows == 0)
missing_rows = con.execute(
    "SELECT COUNT(*) FROM v_price_listings "
    "WHERE area IS NULL OR price_per_sq_yd IS NULL"
).fetchone()[0]
check("no missing area or price per sq yd in v_price_listings", missing_rows == 0)

# 4. Compare every group of v_area_price_stats with pandas
sql_stats = con.execute(
    "SELECT purpose, type_group, area, listings, median_price_per_sq_yd, "
    "p25_price_per_sq_yd, p75_price_per_sq_yd FROM v_area_price_stats"
).df()
pandas_stats = (
    usable.groupby(KEYS)["price_per_sq_yd"].agg(["size", "median"]).reset_index()
)
pandas_stats = pandas_stats[pandas_stats["size"] >= MIN_LISTINGS]
merged = pandas_stats.merge(sql_stats, on=KEYS, how="outer", indicator=True)
check("same groups in SQL and pandas", bool((merged["_merge"] == "both").all()))
check("listings per group match pandas",
      bool((merged["size"] == merged["listings"]).all()))
gap = (merged["median"] - merged["median_price_per_sq_yd"]).abs().max()
check("group medians match pandas", bool(gap < 0.01))
check("every group has 30 or more listings",
      bool((sql_stats["listings"] >= MIN_LISTINGS).all()))
in_order = (
    (sql_stats["p25_price_per_sq_yd"] <= sql_stats["median_price_per_sq_yd"])
    & (sql_stats["median_price_per_sq_yd"] <= sql_stats["p75_price_per_sq_yd"])
)
check("p25 <= median <= p75 in every group", bool(in_order.all()))

# 5. Short summary: how much of the usable data the area table covers
print()
print("usable rows by purpose and type_group, stats groups, listings covered")
usable_counts = usable.groupby(["purpose", "type_group"]).size()
covered = sql_stats.groupby(["purpose", "type_group"]).agg(
    groups=("area", "size"), listings=("listings", "sum")
)
for (purpose, type_group), usable_n in usable_counts.items():
    groups = 0
    listings = 0
    if (purpose, type_group) in covered.index:
        groups = int(covered.loc[(purpose, type_group), "groups"])
        listings = int(covered.loc[(purpose, type_group), "listings"])
    percent = round(100 * listings / usable_n)
    print(f"  {purpose} | {type_group} | usable {usable_n} | {groups} groups"
          f" | covered {listings} ({percent} percent)")
con.close()

if failed:
    sys.exit(1)
