"""Run example search texts through the parser and the recommender.

Reads only data/processed/area_profiles_2026.csv (aggregates, no listing rows).
Run: python src/run_search_demo.py
"""

import pandas as pd

from area_search import search_areas

PROFILE_FILE = "data/processed/area_profiles_2026.csv"
TOP_SHOWN = 2
SHOW_COLUMNS = ["rank", "area", "price_mid_pkr", "near_budget_estimate", "score"]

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


def main():
    profiles = pd.read_csv(PROFILE_FILE)
    for number, query in enumerate(QUERIES, start=1):
        result = search_areas(query, profiles, top_n=TOP_SHOWN)
        print(str(number) + ". " + query)
        print("   " + result.status + " | " + result.message)
        for note in result.notes:
            print("   note: " + note)
        if result.results.empty:
            continue
        columns = [name for name in SHOW_COLUMNS if name in result.results.columns]
        for row in result.results[columns].itertuples(index=False):
            print("   " + " | ".join(str(value) for value in row))


if __name__ == "__main__":
    main()
