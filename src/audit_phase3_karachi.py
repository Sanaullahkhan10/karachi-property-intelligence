"""Read-only audit (phase 3, step 3.2).

Part A: Karachi rows of the 2018-19 file, a data test for the Marla and Kanal factors,
        and how many place names match the 2026 areas.
Part B: price text, rent words and sizes of the 2023 file.
Private columns (page_url, agency, agent, url, description) are never loaded.
The 2023 title is read only to count words and duplicates and is never printed.
Nothing is changed. Only the report file is written.
"""
import numpy as np
import pandas as pd

FILE_2019 = "data/raw/zameen_2018_2019.csv"
FILE_2023 = "data/raw/karachi_2023.csv"
FILE_2026 = "data/interim/karachi_2026_stage3.csv"
OUTPUT_FILE = ".notes/phase3_karachi_checks.txt"
KARACHI_LAT = (24.7, 25.6)   # rough box around Karachi, only used for counting
KARACHI_LON = (66.6, 67.6)
HOUSE_TYPES = ["House", "Upper Portion", "Lower Portion"]  # type names in the 2018-19 file
TOP_TARGETS = 12      # how many common 2026 sizes (sq yd) are used as targets
TOLERANCE = 0.015     # a converted size matches a target if it is within 1.5 percent
MARLA_FACTORS = np.arange(15.0, 45.0001, 0.05)   # candidate sq yd in one Marla
KANAL_FACTORS = np.arange(300.0, 800.0001, 1.0)  # candidate sq yd in one Kanal

lines = []  # every printed line is also kept here for the report file


def say(text=""):
    """Print one line and keep it for the report file."""
    print(text)
    lines.append(str(text))


def full(text=""):
    """Keep one line for the report file only."""
    lines.append(str(text))


def top_counts(series, how_many):
    """Most common values as one short line."""
    counts = series.value_counts(dropna=False).head(how_many)
    parts = []
    for key, count in counts.items():
        parts.append(str(key)[:30] + " " + str(count))
    return ", ".join(parts)


def flag_is_true(series):
    """Turn a True/False column (maybe read as text) into real booleans."""
    return series.astype(str).str.lower().isin(["true", "1"])


def score_factor(pairs, targets, factor):
    """Share of listings whose size times the factor is close to one of the target sizes."""
    matched_weight = 0
    total_weight = 0
    for size, weight in pairs:
        total_weight += weight
        converted = size * factor
        for target in targets:
            if abs(converted - target) / target <= TOLERANCE:
                matched_weight += weight
                break
    return matched_weight / total_weight


def factor_test(unit_name, pairs, targets, factors, min_gap, anchors):
    """Print which factor makes the 2018-19 sizes match the common 2026 sizes best."""
    if len(pairs) == 0:
        say("factor test " + unit_name + ": no rows")
        return
    score_list = []
    for factor in factors:
        score_list.append(score_factor(pairs, targets, factor))
    scores = np.array(score_list)
    # pick the 3 best factors that are not next to each other
    order = np.argsort(-scores)
    picked = []
    for index in order:
        factor = float(factors[index])
        far_enough = True
        for other_factor, _other_score in picked:
            if abs(factor - other_factor) < min_gap:
                far_enough = False
        if far_enough:
            picked.append((factor, float(scores[index])))
        if len(picked) == 3:
            break
    best_parts = []
    for factor, score in picked:
        best_parts.append(format(factor, ".2f") + " scores " + format(score * 100, ".0f") + " percent")
    anchor_parts = []
    for anchor in anchors:
        anchor_score = score_factor(pairs, targets, anchor)
        anchor_parts.append(str(anchor) + " scores " + format(anchor_score * 100, ".0f") + " percent")
    say(
        "factor test " + unit_name + " | distinct sizes " + str(len(pairs))
        + " | median score over all factors " + format(float(np.median(scores)) * 100, ".0f") + " percent"
    )
    say("  best factors: " + "; ".join(best_parts))
    say("  reference factors: " + "; ".join(anchor_parts))


def part_a():
    """Karachi rows of the 2018-19 file."""
    use_columns = [
        "property_type", "price", "location", "city", "latitude", "longitude",
        "baths", "area", "purpose", "bedrooms", "date_added", "Area Type", "Area Size",
    ]
    everything = pd.read_csv(FILE_2019, encoding="utf-8-sig", usecols=use_columns)
    karachi = everything[everything["city"] == "Karachi"].copy()
    say("=" * 50)
    say("PART A: 2018-19 file, city Karachi only")
    say("rows: " + str(len(karachi)) + " of " + str(len(everything)) + " | purpose: " + top_counts(karachi["purpose"], 5))
    say("property type by purpose (rows):")
    say(pd.crosstab(karachi["property_type"], karachi["purpose"]).to_string())
    dates = pd.to_datetime(karachi["date_added"], errors="coerce")
    say("date_added: earliest " + str(dates.min().date()) + " | latest " + str(dates.max().date()))

    # prices
    say("price 0 or below: " + str(int((karachi["price"] <= 0).sum())))
    positive = karachi[karachi["price"] > 0]
    for purpose_name, part in positive.groupby("purpose"):
        say(
            "price " + str(purpose_name) + " | rows " + str(len(part))
            + " | p1 " + format(part["price"].quantile(0.01), ",.0f")
            + " | p50 " + format(part["price"].quantile(0.5), ",.0f")
            + " | p99 " + format(part["price"].quantile(0.99), ",.0f")
        )
    say(
        "bedrooms above 10: " + str(int((karachi["bedrooms"] > 10).sum()))
        + " | baths above 10: " + str(int((karachi["baths"] > 10).sum()))
        + " | bedrooms 0: " + str(int((karachi["bedrooms"] == 0).sum()))
    )

    # coordinates
    inside = karachi["latitude"].between(*KARACHI_LAT) & karachi["longitude"].between(*KARACHI_LON)
    swapped = karachi["latitude"].between(*KARACHI_LON) & karachi["longitude"].between(*KARACHI_LAT)
    say(
        "coordinates inside the Karachi box: " + str(int(inside.sum()))
        + " | outside: " + str(int((~inside).sum()))
        + " | outside but lat and lon exchanged: " + str(int((~inside & swapped).sum()))
        + " | distinct pairs: " + str(len(karachi[["latitude", "longitude"]].drop_duplicates()))
    )

    # area text and sizes
    say("area type: " + top_counts(karachi["Area Type"], 3) + " | Area Size 0 or below: " + str(int((karachi["Area Size"] <= 0).sum())))
    say("area text, most common: " + top_counts(karachi["area"], 8))
    text_number = pd.to_numeric(karachi["area"].astype(str).str.extract(r"([\d.]+)")[0], errors="coerce")
    same = (text_number - karachi["Area Size"]).abs() < 0.01
    has_decimals = (karachi["Area Size"] % 1) != 0
    say(
        "number inside the area text equals Area Size: " + format(same.mean() * 100, ".1f")
        + " percent | Area Size with decimals: " + format(has_decimals.mean() * 100, ".1f") + " percent"
    )
    for unit_name in ["Marla", "Kanal"]:
        part = karachi[(karachi["Area Type"] == unit_name) & (karachi["Area Size"] > 0)]
        say("top sizes in " + unit_name + " (" + str(len(part)) + " rows): " + top_counts(part["Area Size"], 12))

    # 2026 file: common sizes of houses and portions (sq yd) and place names
    columns_2026 = ["area", "area_parent", "area_root", "type_group", "area_sq_yd", "area_under_30", "area_over_5000"]
    data_2026 = pd.read_csv(FILE_2026, usecols=columns_2026, low_memory=False)
    area_ok = ~flag_is_true(data_2026["area_under_30"]) & ~flag_is_true(data_2026["area_over_5000"])
    home_rows = data_2026[data_2026["type_group"].isin(["house", "portion"]) & area_ok]
    common_sizes = home_rows["area_sq_yd"].dropna().round(0)
    say("2026 most common sizes of houses and portions (sq yd): " + top_counts(common_sizes, TOP_TARGETS))
    targets = []
    for value in common_sizes.value_counts().head(TOP_TARGETS).index:
        targets.append(float(value))

    # factor test: houses and portions of 2018-19 only
    home_2019 = karachi[karachi["property_type"].isin(HOUSE_TYPES) & (karachi["Area Size"] > 0)]
    tests = [
        ("Marla", MARLA_FACTORS, 1.0, [25.0, 27.78, 30.25]),
        ("Kanal", KANAL_FACTORS, 20.0, [500.0, 555.56, 605.0]),
    ]
    for unit_name, factors, min_gap, anchors in tests:
        part = home_2019[home_2019["Area Type"] == unit_name]
        pairs = list(part["Area Size"].value_counts().items())
        factor_test(unit_name, pairs, targets, factors, min_gap, anchors)

    # place names
    location_counts = karachi["location"].value_counts()
    big = location_counts[location_counts >= 30]
    say(
        "locations: unique " + str(len(location_counts)) + " | top: " + top_counts(karachi["location"], 10)
        + " | with at least 30 rows: " + str(len(big)) + " (" + str(int(big.sum())) + " rows)"
    )
    full("top 40 locations: " + top_counts(karachi["location"], 40))
    place = karachi["location"].astype(str).str.lower().str.strip()
    any_match = pd.Series(False, index=karachi.index)
    for column in ["area", "area_parent", "area_root"]:
        names = set(data_2026[column].dropna().astype(str).str.lower().str.strip())
        found = place.isin(names)
        any_match = any_match | found
        say("rows whose location equals a 2026 name in column " + column + ": " + str(int(found.sum())) + " (" + format(found.mean() * 100, ".1f") + " percent)")
    say("rows matching any of the three: " + str(int(any_match.sum())) + " (" + format(any_match.mean() * 100, ".1f") + " percent)")
    say("top unmatched 2018-19 locations: " + top_counts(karachi.loc[~any_match, "location"], 10))


def part_b():
    """Price text, rent words and sizes of the 2023 file."""
    use_columns = ["title", "price", "date added", "type", "area", "location", "complete location"]
    homes = pd.read_csv(FILE_2023, encoding="utf-8-sig", usecols=use_columns)
    say("=" * 50)
    say("PART B: 2023 file")

    # price text to numbers (Crore and Lakh)
    price_text = homes["price"].astype(str).str.lower().str.replace(",", "", regex=False)
    parts = price_text.str.extract(r"([\d.]+)\s*(crore|lakh)")
    number = pd.to_numeric(parts[0], errors="coerce")
    unit = parts[1]
    say("price text read: " + str(int(number.notna().sum())) + " of " + str(len(homes)) + " | units: " + top_counts(unit, 4))
    for unit_name in ["crore", "lakh"]:
        values = number[unit == unit_name]
        say(
            "price in " + unit_name + ": rows " + str(len(values))
            + " | p1 " + format(values.quantile(0.01), ".2f")
            + " | p50 " + format(values.quantile(0.5), ".2f")
            + " | p99 " + format(values.quantile(0.99), ".2f")
        )
    lakh_values = number[unit == "lakh"]
    bins = pd.cut(lakh_values, bins=[0, 5, 10, 25, 50, 100, 1000], right=False)
    say("lakh rows by the number (0-5, 5-10, 10-25, 25-50, 50-100, 100+): " + str(bins.value_counts(sort=False).tolist()))

    # does the title say rent or sale? (only counts are printed)
    title_text = homes["title"].fillna("").astype(str).str.lower()
    rent_word = title_text.str.contains(r"\brent\b|\bto let\b|\brental\b", regex=True)
    sale_word = title_text.str.contains(r"\bsale\b", regex=True)
    say(
        "title has a rent word: " + str(int(rent_word.sum()))
        + " (lakh rows " + str(int(rent_word[unit == "lakh"].sum()))
        + ", crore rows " + str(int(rent_word[unit == "crore"].sum())) + ")"
        + " | title has the word sale: " + str(int(sale_word.sum()))
        + " (lakh rows " + str(int(sale_word[unit == "lakh"].sum())) + ")"
    )
    say("date added (digits replaced): " + top_counts(homes["date added"].astype(str).str.replace(r"\d+", "#", regex=True), 6))
    repeated = homes.duplicated(subset=["title", "price", "area"], keep="first")
    say("rows repeating an earlier title, price and area: " + str(int(repeated.sum())))
    full("top 40 complete locations: " + top_counts(homes["complete location"], 40))

    # places and sizes
    place = homes["location"].fillna("missing").str.split(",").str[0]
    say("place by type (rows):")
    say(pd.crosstab(place, homes["type"].fillna("missing")).to_string())
    area_text = homes["area"].astype(str).str.replace(",", "", regex=False)
    area_number = pd.to_numeric(area_text.str.extract(r"([\d.]+)")[0], errors="coerce")
    table = pd.DataFrame({"place": place, "type": homes["type"], "area": area_number})
    say("area (sq yd) by place and type:")
    for (place_name, type_name), part in table.groupby(["place", "type"]):
        if type_name in ("House", "Flat"):
            say(
                "  " + str(place_name) + " | " + str(type_name)
                + " | rows with area " + str(int(part["area"].notna().sum()))
                + " | median " + format(part["area"].median(), ",.0f")
            )


def main():
    """Run both parts and save the report."""
    part_a()
    part_b()
    with open(OUTPUT_FILE, "w", encoding="utf-8") as report_file:
        report_file.write("\n".join(lines) + "\n")
    print("full report: " + OUTPUT_FILE)


if __name__ == "__main__":
    main()
