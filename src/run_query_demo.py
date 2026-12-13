"""Print what the query parser understands from a few made-up searches.

Reads only the area names in data/processed/area_profiles_2026.csv (aggregates, no
listing rows). Nothing is saved.
"""
import pandas as pd

from query_parser import parse_query

PROFILE_FILE = "data/processed/area_profiles_2026.csv"
QUERIES = [
    "3 bed flat for sale in Gulshan-e-Iqbal under 2.5 crore",
    "house for rent in DHA Phase 6, 500 yards, max 4 lakh per month",
    "I want to buy a 120 sq yd plot in Bahria Town, budget 80 lakh",
    "cheap apartment on rent near city center, 45,000",
    "flat in Clifton or PECHS with good rental yield, 1 crore 80 lakh",
    "1200 sq ft flat in johar for 1.2 cr to buy",
    "portion on rent in block F north nazimabad 60k",
    "5 marla house in gulshan under 3 crore",
    "shop in Tariq Road 2 crore",
    "flat for sale in cliftn under 2",
]

profiles = pd.read_csv(PROFILE_FILE)
area_roots = dict(zip(profiles["area"], profiles["area_root"]))

for number, query in enumerate(QUERIES, start=1):
    parsed = parse_query(query, area_roots)
    print(str(number) + ". " + query)
    print(
        "   purpose:", parsed.purpose,
        "| type:", parsed.type_group,
        "| budget:", parsed.budget_pkr,
        "| sq yd:", parsed.size_sq_yd,
        "| beds:", parsed.bedrooms,
    )
    print(
        "   places:", ", ".join(parsed.places) or "-",
        "| areas covered:", len(parsed.areas),
        "| needs:", ", ".join(parsed.needs) or "-",
    )
    for warning in parsed.warnings:
        print("   warning:", warning)
