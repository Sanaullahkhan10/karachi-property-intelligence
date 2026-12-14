"""Build the data file for the rent or buy page.

Input: the committed area tables only (area_yield_2026.csv and area_profiles_2026.csv).
Output: site/data/rent_buy_data.json

No listing rows, titles, links, descriptions or contacts are read or written.
Only the fields in ALLOWED_FIELDS can reach the page.

Run from any folder: python src/export_site_rent_buy.py
"""

import json
import math
from pathlib import Path

import pandas as pd

from format_utils import round_half_up

DATA_DATE_TEXT = "8 December 2026"
# A group needs this many listings on both sides (sale and rent) to be shown at all.
MIN_PER_SIDE = 10
# Under this many listings on one side the page marks the group as few (a rough number).
FEW_BELOW = 20
TYPE_ORDER = ["flat", "house", "portion", "other"]

YIELD_COLUMNS = [
    "area",
    "type_group",
    "sale_listings",
    "rent_listings",
    "median_sale_per_sq_yd",
    "median_rent_per_sq_yd",
]
PROFILE_COLUMNS = ["purpose", "type_group", "area", "median_area_sq_yd"]

# Allow list: the only fields that may appear in the page data.
ALLOWED_FIELDS = [
    "area",
    "type",
    "sale_listings",
    "rent_listings",
    "sale_per_sq_yd",
    "rent_per_sq_yd",
    "size_sq_yd",
]
BLOCKED_TEXT = ["http", "www.", "@", ".com", ".pk"]
MAX_TEXT_LENGTH = 100


def find_root():
    """Find the project folder (the one that holds pytest.ini)."""
    folder = Path(__file__).resolve().parent
    while not (folder / "pytest.ini").exists():
        if folder.parent == folder:
            raise FileNotFoundError("pytest.ini was not found above this file")
        folder = folder.parent
    return folder


def check_columns(table, needed, table_name):
    """Stop with a clear message when a table does not have the columns we read."""
    missing = [name for name in needed if name not in table.columns]
    if missing:
        raise ValueError(table_name + " is missing columns: " + ", ".join(missing))


def to_number(value):
    """Return a plain float, or None for an empty or not finite value."""
    if value is None or pd.isna(value):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def type_rank(type_group):
    """Position of a type in the page order (unknown types go last)."""
    if type_group in TYPE_ORDER:
        return TYPE_ORDER.index(type_group)
    return len(TYPE_ORDER)


def build_groups(yields, profiles):
    """Return (groups, skipped): one group for each area and type with sale and rent."""
    check_columns(yields, YIELD_COLUMNS, "area_yield_2026")
    check_columns(profiles, PROFILE_COLUMNS, "area_profiles_2026")

    # The typical size of an area and type: the median size of its listings for sale
    sizes = {}
    for row in profiles[profiles["purpose"] == "sale"].itertuples():
        size = to_number(row.median_area_sq_yd)
        if size is not None and size > 0:
            sizes[(row.type_group, row.area)] = size

    groups = []
    skipped = []
    for row in yields.itertuples():
        name = str(row.area) + " (" + str(row.type_group) + ")"
        if row.type_group == "plot":
            skipped.append(name + ": plots have no rent page")
            continue
        sale = to_number(row.median_sale_per_sq_yd)
        rent = to_number(row.median_rent_per_sq_yd)
        sale_count = to_number(row.sale_listings)
        rent_count = to_number(row.rent_listings)
        if sale is None or rent is None or sale_count is None or rent_count is None:
            skipped.append(name + ": a number is missing")
            continue
        if sale <= 0 or rent <= 0:
            skipped.append(name + ": price or rent is not above 0")
            continue
        if sale_count < MIN_PER_SIDE or rent_count < MIN_PER_SIDE:
            skipped.append(name + ": under " + str(MIN_PER_SIDE) + " listings on one side")
            continue
        size = sizes.get((row.type_group, row.area))
        groups.append(
            {
                "area": str(row.area),
                "type": str(row.type_group),
                "sale_listings": int(sale_count),
                "rent_listings": int(rent_count),
                "sale_per_sq_yd": round_half_up(sale, 2),
                "rent_per_sq_yd": round_half_up(rent, 2),
                "size_sq_yd": None if size is None else round_half_up(size, 1),
            }
        )
    groups.sort(key=lambda group: (type_rank(group["type"]), group["area"]))
    return groups, skipped


def check_payload(payload):
    """Stop when a group has a field that is not allowed or text that looks like a link."""
    problems = []
    if not payload["groups"]:
        problems.append("there are no groups")
    for group in payload["groups"]:
        if sorted(group) != sorted(ALLOWED_FIELDS):
            problems.append("fields are not the allowed fields: " + str(group.get("area")))
        for key in ["area", "type"]:
            text = str(group.get(key))
            if len(text) > MAX_TEXT_LENGTH:
                problems.append("text is too long: " + text[:30])
            for blocked in BLOCKED_TEXT:
                if blocked in text.lower():
                    problems.append("text has " + blocked + ": " + text[:30])
    if problems:
        raise ValueError("; ".join(problems[:5]))


def to_json_text(payload):
    """Write the payload with one group on each line (small, readable git changes)."""
    meta_text = json.dumps(payload["meta"], separators=(",", ":"))
    rows = [json.dumps(group, separators=(",", ":")) for group in payload["groups"]]
    return '{"meta":' + meta_text + ',"groups":[\n' + ",\n".join(rows) + "\n]}\n"


def summary_lines(payload, skipped):
    """A short summary for the terminal."""
    groups = payload["groups"]
    lines = ["Groups: " + str(len(groups))]
    for type_group in TYPE_ORDER:
        count = sum(1 for group in groups if group["type"] == type_group)
        if count > 0:
            lines.append("  " + type_group + ": " + str(count))
    few = sum(
        1
        for group in groups
        if min(group["sale_listings"], group["rent_listings"]) < FEW_BELOW
    )
    no_size = sum(1 for group in groups if group["size_sq_yd"] is None)
    lines.append("With few listings (under " + str(FEW_BELOW) + " on one side): " + str(few))
    lines.append("Without a typical size: " + str(no_size))
    lines.append("Skipped: " + str(len(skipped)))
    return lines


def main():
    root = find_root()
    yields = pd.read_csv(root / "data" / "processed" / "area_yield_2026.csv")
    profiles = pd.read_csv(root / "data" / "processed" / "area_profiles_2026.csv")
    groups, skipped = build_groups(yields, profiles)
    payload = {
        "meta": {
            "data_date_text": DATA_DATE_TEXT,
            "min_per_side": MIN_PER_SIDE,
            "few_below": FEW_BELOW,
            "group_count": len(groups),
        },
        "groups": groups,
    }
    check_payload(payload)
    output_path = root / "site" / "data" / "rent_buy_data.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(to_json_text(payload), encoding="utf-8")
    for line in summary_lines(payload, skipped):
        print(line)
    print("Saved", output_path.relative_to(root).as_posix())


if __name__ == "__main__":
    main()
