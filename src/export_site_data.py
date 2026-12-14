"""Build the data file for the public showcase page.

Input: the committed area tables only (area profiles and area pins).
Output: site/data/map_data.json

No listing rows, titles, links, descriptions or contacts are read or written.
Only the fields in ALLOWED_FIELDS can reach the page.

Run from any folder: python src/export_site_data.py
"""

import json
from pathlib import Path

import pandas as pd

DATA_DATE = "2026-12-08"
DATA_DATE_TEXT = "8 December 2026"
GROWTH_YEARS = "2018-19"
MIN_LISTINGS = 30

PURPOSE_ORDER = ["sale", "rent"]
TYPE_ORDER = ["flat", "house", "portion", "plot", "other"]

# A pin outside this box is reported (not removed) so a wrong pin is easy to spot.
KARACHI_LAT = (24.5, 25.5)
KARACHI_LON = (66.5, 67.9)

PROFILE_COLUMNS = [
    "purpose",
    "type_group",
    "area",
    "area_root",
    "listings",
    "median_price_per_sq_yd",
    "p25_price_per_sq_yd",
    "p75_price_per_sq_yd",
    "median_price_pkr",
    "median_area_sq_yd",
    "dist_centre_km",
    "gross_yield_percent",
    "yield_sale_listings",
    "yield_rent_listings",
    "yield_quality",
    "growth_place",
    "growth_scope",
    "growth_ratio",
    "growth_ci_low",
    "growth_ci_high",
    "growth_confidence",
]
PIN_COLUMNS = ["area", "latitude", "longitude"]

# Allow list: the only fields that may appear in the page data.
ALLOWED_FIELDS = [
    "area",
    "lat",
    "lon",
    "purpose",
    "type",
    "listings",
    "price_sq_yd",
    "low_sq_yd",
    "high_sq_yd",
    "price_pkr",
    "size_sq_yd",
    "centre_km",
    "rent_share_pct",
    "rent_share_quality",
    "rent_share_sale_n",
    "rent_share_rent_n",
    "growth_times",
    "growth_low",
    "growth_high",
    "growth_confidence",
    "growth_place",
    "growth_wider",
]

# Text that must never appear in the page data (links, mail, contact details).
BLOCKED_TEXT = ["http", "www.", "@", ".com", ".pk"]
MAX_TEXT_LENGTH = 100

# Words that stay in capital letters when a place name has to be rebuilt.
CAPITAL_WORDS = {"dha", "kda", "pechs", "kmc", "fb", "sb"}


def find_root():
    """Return the project folder (the first folder above this file with pytest.ini)."""
    folder = Path(__file__).resolve().parent
    for candidate in [folder, *folder.parents]:
        if (candidate / "pytest.ini").exists():
            return candidate
    raise FileNotFoundError("pytest.ini was not found above " + str(folder))


def check_columns(table, needed, table_name):
    """Stop with a clear message when a table does not have the columns we need."""
    missing = [name for name in needed if name not in table.columns]
    if missing:
        raise ValueError(table_name + " is missing columns: " + ", ".join(missing))


def to_float(value):
    """Return a float, or None when the value is empty."""
    if value is None or pd.isna(value):
        return None
    return float(value)


def to_int(value):
    """Return an int, or None when the value is empty."""
    if value is None or pd.isna(value):
        return None
    return int(value)


def to_text(value):
    """Return clean text, or None when the value is empty."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    if text == "":
        return None
    return text


def make_name_lookup(profiles):
    """Map a lower case place name to its best looking spelling in the tables."""
    lookup = {}
    for column in ["area", "area_root"]:
        for value in profiles[column].dropna():
            name = str(value).strip()
            key = name.lower()
            if key not in lookup:
                lookup[key] = name
            elif lookup[key] == key and name != key:
                # Prefer a spelling with capital letters over an all lower case one.
                lookup[key] = name
    return lookup


def title_place(text):
    """Rebuild a readable name from lower case text (used only as a fallback)."""
    words = []
    for word in text.strip().split(" "):
        if word.lower() in CAPITAL_WORDS:
            words.append(word.upper())
        else:
            words.append(word.title())
    return " ".join(words)


def display_place(place, lookup):
    """Return (name for the page, True if the name came from the tables)."""
    text = str(place).strip()
    key = text.lower()
    if key in lookup and lookup[key] != key:
        return lookup[key], True
    return title_place(text), False


def make_pin_lookup(pins):
    """Return {area: (latitude, longitude)}; one pin per area is required."""
    pin_lookup = {}
    for _, row in pins.iterrows():
        area = str(row["area"]).strip()
        if area in pin_lookup:
            raise ValueError("Two pins for the same area: " + area)
        latitude = to_float(row["latitude"])
        longitude = to_float(row["longitude"])
        if latitude is None or longitude is None:
            continue
        pin_lookup[area] = (latitude, longitude)
    return pin_lookup


def build_groups(profiles, pins):
    """Turn the profile rows into page groups. Returns (groups, notes)."""
    check_columns(profiles, PROFILE_COLUMNS, "Area profiles")
    check_columns(pins, PIN_COLUMNS, "Area pins")

    pin_lookup = make_pin_lookup(pins)
    name_lookup = make_name_lookup(profiles)
    notes = {
        "rows_in": len(profiles),
        "too_few_listings": 0,
        "no_pin": [],
        "outside_karachi": [],
        "bad_price_order": [],
        "rent_share_mismatch": [],
        "place_name_rebuilt": [],
        "longest_text": 0,
    }

    groups = []
    for _, row in profiles.iterrows():
        listings = to_int(row["listings"])
        if listings is None or listings < MIN_LISTINGS:
            notes["too_few_listings"] += 1
            continue

        area = str(row["area"]).strip()
        if area not in pin_lookup:
            notes["no_pin"].append(area)
            continue
        latitude, longitude = pin_lookup[area]
        if not (
            KARACHI_LAT[0] <= latitude <= KARACHI_LAT[1]
            and KARACHI_LON[0] <= longitude <= KARACHI_LON[1]
        ):
            notes["outside_karachi"].append(area)

        purpose = str(row["purpose"]).strip()
        type_group = str(row["type_group"]).strip()
        if purpose not in PURPOSE_ORDER:
            raise ValueError("Unknown purpose: " + purpose)
        if type_group not in TYPE_ORDER:
            raise ValueError("Unknown type group: " + type_group)

        # Yearly rent as a share of the price (only where the table has it).
        rent_share = to_float(row["gross_yield_percent"])
        rent_quality = to_text(row["yield_quality"])
        if rent_quality not in (None, "ok", "noisy"):
            raise ValueError("Unknown yield quality: " + str(rent_quality))
        if (rent_share is None) != (rent_quality is None):
            notes["rent_share_mismatch"].append(area)
        if rent_share is None or rent_quality is None:
            rent_share = None
            rent_quality = None

        # Growth since 2018-19 (only where the growth table has the place).
        growth_times = to_float(row["growth_ratio"])
        growth_low = None
        growth_high = None
        growth_confidence = None
        growth_place = None
        growth_wider = None
        if growth_times is not None:
            growth_low = to_float(row["growth_ci_low"])
            growth_high = to_float(row["growth_ci_high"])
            growth_confidence = to_text(row["growth_confidence"])
            growth_wider = to_text(row["growth_scope"]) == "parent area"
            place_text = to_text(row["growth_place"])
            if place_text is not None:
                growth_place, found = display_place(place_text, name_lookup)
                if not found:
                    notes["place_name_rebuilt"].append(growth_place)

        group = {
            "area": area,
            "lat": latitude,
            "lon": longitude,
            "purpose": purpose,
            "type": type_group,
            "listings": listings,
            "price_sq_yd": to_float(row["median_price_per_sq_yd"]),
            "low_sq_yd": to_float(row["p25_price_per_sq_yd"]),
            "high_sq_yd": to_float(row["p75_price_per_sq_yd"]),
            "price_pkr": to_float(row["median_price_pkr"]),
            "size_sq_yd": to_float(row["median_area_sq_yd"]),
            "centre_km": to_float(row["dist_centre_km"]),
            "rent_share_pct": rent_share,
            "rent_share_quality": rent_quality,
            "rent_share_sale_n": to_int(row["yield_sale_listings"]),
            "rent_share_rent_n": to_int(row["yield_rent_listings"]),
            "growth_times": growth_times,
            "growth_low": growth_low,
            "growth_high": growth_high,
            "growth_confidence": growth_confidence,
            "growth_place": growth_place,
            "growth_wider": growth_wider,
        }

        low = group["low_sq_yd"]
        middle = group["price_sq_yd"]
        high = group["high_sq_yd"]
        if None in (low, middle, high) or not (low <= middle <= high):
            notes["bad_price_order"].append(area)
        notes["longest_text"] = max(notes["longest_text"], len(area))
        groups.append(group)

    groups.sort(
        key=lambda item: (
            PURPOSE_ORDER.index(item["purpose"]),
            TYPE_ORDER.index(item["type"]),
            item["area"].lower(),
        )
    )
    return groups, notes


def build_payload(groups):
    """Wrap the groups with the facts the page shows about the data."""
    areas = {group["area"] for group in groups}
    meta = {
        "data_date": DATA_DATE,
        "data_date_text": DATA_DATE_TEXT,
        "growth_years": GROWTH_YEARS,
        "min_listings": MIN_LISTINGS,
        "area_count": len(areas),
        "group_count": len(groups),
    }
    return {"meta": meta, "groups": groups}


def check_payload(payload):
    """Stop if a group has a field that is not allowed or text that looks private."""
    allowed = set(ALLOWED_FIELDS)
    for group in payload["groups"]:
        extra = [key for key in group if key not in allowed]
        if extra:
            raise ValueError("Fields not allowed on the page: " + ", ".join(extra))
        for key, value in group.items():
            if not isinstance(value, str):
                continue
            if len(value) > MAX_TEXT_LENGTH:
                raise ValueError("Text too long in field " + key + ": " + value[:30])
            lowered = value.lower()
            for blocked in BLOCKED_TEXT:
                if blocked in lowered:
                    raise ValueError("Blocked text in field " + key + ": " + value)


def to_json_text(value):
    """Compact JSON text. NaN is refused, so the page never gets an invalid file."""
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def write_json(payload, path):
    """Write the data file: one group per line, so a Git diff is easy to read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ['{"meta":' + to_json_text(payload["meta"]) + ',"groups":[']
    last = len(payload["groups"]) - 1
    for position, group in enumerate(payload["groups"]):
        comma = "," if position < last else ""
        lines.append(to_json_text(group) + comma)
    lines.append("]}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def summary_lines(payload, notes):
    """Return a short summary (well under 60 lines) for the screen."""
    groups = payload["groups"]
    lines = [
        "Rows in the profile table: " + str(notes["rows_in"]),
        "Groups written: " + str(len(groups)),
        "Areas: " + str(payload["meta"]["area_count"]),
        "Left out, fewer than " + str(MIN_LISTINGS) + " listings: "
        + str(notes["too_few_listings"]),
        "Left out, no pin: " + str(len(notes["no_pin"])),
        "Pins outside the Karachi box: " + str(len(notes["outside_karachi"])),
        "Price order problems (low, typical, high): "
        + str(len(notes["bad_price_order"])),
        "Rent share filled on one side only: " + str(len(notes["rent_share_mismatch"])),
        "Growth place names rebuilt from lower case: "
        + str(len(notes["place_name_rebuilt"])),
        "Longest text in the data: " + str(notes["longest_text"]) + " characters",
    ]
    for purpose in PURPOSE_ORDER:
        for type_group in TYPE_ORDER:
            count = 0
            for group in groups:
                if group["purpose"] == purpose and group["type"] == type_group:
                    count += 1
            if count > 0:
                lines.append("  " + purpose + " " + type_group + ": " + str(count))
    with_growth = sum(1 for group in groups if group["growth_times"] is not None)
    with_share = sum(1 for group in groups if group["rent_share_pct"] is not None)
    lines.append("Groups with a 2018-19 comparison: " + str(with_growth))
    lines.append("Groups with a rent share: " + str(with_share))
    for key in ["no_pin", "outside_karachi", "bad_price_order", "place_name_rebuilt"]:
        if notes[key]:
            lines.append(key + " (first 5): " + "; ".join(notes[key][:5]))
    return lines


def main():
    root = find_root()
    profiles = pd.read_csv(root / "data" / "processed" / "area_profiles_2026.csv")
    pins = pd.read_csv(root / "data" / "processed" / "area_pins_2026.csv")
    groups, notes = build_groups(profiles, pins)
    payload = build_payload(groups)
    check_payload(payload)
    output_path = root / "site" / "data" / "map_data.json"
    write_json(payload, output_path)
    for line in summary_lines(payload, notes):
        print(line)
    print("Saved", output_path.relative_to(root).as_posix())


if __name__ == "__main__":
    main()
