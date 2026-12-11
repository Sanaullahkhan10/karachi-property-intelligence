"""Check the v_area_yield view against pandas.

Run src/build_database.py and src/run_sql_views.py first.
"""
import sys

import duckdb
import pandas as pd

DB_FILE = "data/interim/khi_atlas.duckdb"
STAGE4_FILE = "data/interim/karachi_2026_stage4.csv"
MIN_LISTINGS = 10
KEYS = ["area", "type_group"]

failed = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failed.append(name)


# 1. Read the view
con = duckdb.connect(DB_FILE, read_only=True)
sql_yield = con.execute(
    "SELECT area, type_group, sale_listings, rent_listings, "
    "median_sale_per_sq_yd, median_rent_per_sq_yd, gross_yield_percent "
    "FROM v_area_yield"
).df()
con.close()

# 2. Rebuild the same table in pandas from the stage 4 file
stage4 = pd.read_csv(STAGE4_FILE, low_memory=False)
usable = stage4[
    (stage4["model_ready"] == 1)
    & (stage4["area_quality"] != "wide")
    & (stage4["type_group"] != "plot")
]
stats = (
    usable.groupby(["area", "type_group", "purpose"])["price_per_sq_yd"]
    .agg(["size", "median"])
    .reset_index()
)
sale = stats[stats["purpose"] == "sale"].drop(columns="purpose")
rent = stats[stats["purpose"] == "rent"].drop(columns="purpose")
both = sale.merge(rent, on=KEYS, suffixes=("_sale", "_rent"))
both = both[(both["size_sale"] >= MIN_LISTINGS) & (both["size_rent"] >= MIN_LISTINGS)]
both["yield_percent"] = 100 * 12 * both["median_rent"] / both["median_sale"]

# 3. Compare
merged = both.merge(sql_yield, on=KEYS, how="outer", indicator=True)
check("same groups in SQL and pandas", bool((merged["_merge"] == "both").all()))
check("sale listings match pandas", bool((merged["size_sale"] == merged["sale_listings"]).all()))
check("rent listings match pandas", bool((merged["size_rent"] == merged["rent_listings"]).all()))
gap = (merged["yield_percent"] - merged["gross_yield_percent"]).abs().max()
check("gross yield matches pandas", bool(gap < 0.01))
check("no plot group", not (sql_yield["type_group"] == "plot").any())
check("every group has enough sale and rent listings",
      bool(((sql_yield["sale_listings"] >= MIN_LISTINGS)
            & (sql_yield["rent_listings"] >= MIN_LISTINGS)).all()))
check("yield is present and above zero", bool(sql_yield["gross_yield_percent"].gt(0).all()))
check("one row per area and type group", not sql_yield.duplicated(subset=KEYS).any())

# 4. Short summary
yields = sql_yield["gross_yield_percent"]
print()
print("groups by type_group")
print(sql_yield.groupby("type_group").size().to_string())
print("gross yield percent: median " + str(round(yields.median(), 2))
      + " | p10 " + str(round(yields.quantile(0.1), 2))
      + " | p90 " + str(round(yields.quantile(0.9), 2))
      + " | min " + str(round(yields.min(), 2))
      + " | max " + str(round(yields.max(), 2)))
print("earlier audit 2.12: median 4.27, p10 3.03, p90 5.55 (method may differ)")
ordered = sql_yield.sort_values("gross_yield_percent")
columns = ["area", "type_group", "sale_listings", "rent_listings", "gross_yield_percent"]
print()
print("3 lowest and 3 highest yields")
print(pd.concat([ordered.head(3), ordered.tail(3)])[columns].to_string(index=False))

if failed:
    sys.exit(1)
