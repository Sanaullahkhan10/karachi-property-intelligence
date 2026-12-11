"""Checks for the yield table that is exported from the database."""
from export_utils import FORBIDDEN_WORDS

YIELD_TABLE_COLUMNS = [
    "area", "type_group", "sale_listings", "rent_listings",
    "median_sale_per_sq_yd", "median_rent_per_sq_yd", "gross_yield_percent",
]
YIELD_KEY_COLUMNS = ["area", "type_group"]
MIN_YIELD_LISTINGS = 10
# The medians in the table are rounded to 2 decimals, so allow a tiny gap.
YIELD_TOLERANCE = 0.05


def yield_table_problems(table, min_listings=MIN_YIELD_LISTINGS):
    """Return a list of problems found in the yield table (empty list = ok)."""
    if list(table.columns) != YIELD_TABLE_COLUMNS:
        return ["columns differ from the expected list"]
    problems = []
    for name in table.columns:
        if any(word in name.lower() for word in FORBIDDEN_WORDS):
            problems.append("column name looks like listing or contact data: " + name)
    if len(table) == 0:
        problems.append("table is empty")
    if table.isna().any().any():
        problems.append("table has missing values")
    small = (table["sale_listings"] < min_listings) | (table["rent_listings"] < min_listings)
    if small.any():
        problems.append("a group has fewer than " + str(min_listings) + " sale or rent listings")
    if table.duplicated(subset=YIELD_KEY_COLUMNS).any():
        problems.append("the same area and type group appears twice")
    if (table["type_group"] == "plot").any():
        problems.append("plot rows are not allowed")
    if (table["median_sale_per_sq_yd"] <= 0).any() or (table["median_rent_per_sq_yd"] <= 0).any():
        problems.append("a median price per sq yd is zero or negative")
    if (table["gross_yield_percent"] <= 0).any():
        problems.append("a gross yield is zero or negative")
    # Recompute the yield from the two medians and compare
    expected = 100 * 12 * table["median_rent_per_sq_yd"] / table["median_sale_per_sq_yd"]
    gap = (table["gross_yield_percent"] - expected).abs()
    if (gap > YIELD_TOLERANCE).any():
        problems.append("gross yield does not match the medians")
    return problems
