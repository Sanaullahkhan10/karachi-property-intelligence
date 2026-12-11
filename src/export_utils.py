"""Checks for the aggregate tables that are exported from the database."""

AREA_TABLE_COLUMNS = [
    "purpose", "type_group", "area", "listings",
    "median_price_per_sq_yd", "p25_price_per_sq_yd", "p75_price_per_sq_yd",
    "median_price_pkr", "median_area_sq_yd",
]
KEY_COLUMNS = ["purpose", "type_group", "area"]
# Column names that would point to listing level or contact data
FORBIDDEN_WORDS = ["title", "url", "link", "description", "phone", "contact", "agent"]
MIN_LISTINGS = 30


def area_table_problems(table, min_listings=MIN_LISTINGS):
    """Return a list of problems found in the area price table (empty list = ok)."""
    if list(table.columns) != AREA_TABLE_COLUMNS:
        return ["columns differ from the expected list"]
    problems = []
    for name in table.columns:
        if any(word in name.lower() for word in FORBIDDEN_WORDS):
            problems.append("column name looks like listing or contact data: " + name)
    if len(table) == 0:
        problems.append("table is empty")
    if table.isna().any().any():
        problems.append("table has missing values")
    if (table["listings"] < min_listings).any():
        problems.append("a group has fewer than " + str(min_listings) + " listings")
    if table.duplicated(subset=KEY_COLUMNS).any():
        problems.append("the same purpose, type group and area appears twice")
    if not set(table["purpose"]) <= {"sale", "rent"}:
        problems.append("purpose has a value other than sale or rent")
    if (table["median_price_per_sq_yd"] <= 0).any():
        problems.append("a median price per sq yd is zero or negative")
    in_order = (
        (table["p25_price_per_sq_yd"] <= table["median_price_per_sq_yd"])
        & (table["median_price_per_sq_yd"] <= table["p75_price_per_sq_yd"])
    )
    if not in_order.all():
        problems.append("p25, median and p75 are not in order")
    return problems
