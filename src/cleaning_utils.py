"""Pure helper functions for cleaning the 2026 Karachi file.

These functions read no files and print nothing, so they are easy to test.
They are used by src/cleaning_stage2.py and tested in tests/test_cleaning_utils.py.

Rules (version 1, written from the audits of steps 2.5 and 2.6):
  1. type_group is property_type, except: a row with type other and the word studio
     in the title becomes flat. All other rows with type other stay other.
  2. floor_num is a number from 0 to 60. Any other number becomes missing.
  3. built year: a 4 digit year from 1950 to 2026 is ok (property_age = 2026 - year).
     2027 to 2032 is future_year (year kept, no age). Other 4 digit years are invalid_year.
     A number that is not 4 digits is not_a_year. Both become missing.
"""

import re

REFERENCE_YEAR = 2026    # year of the scrape (one scrape date: 2026-12-08)
FLOOR_MIN = 0
FLOOR_MAX = 60           # real floors in the data stop at 43, the next value is 201
YEAR_MIN = 1950
YEAR_FUTURE_MAX = 2032   # the data has years up to 2032, then jumps to 2050 and 2222


def find_first_number(text):
    """Return the first group of digits in the text (as text), or None."""
    if not isinstance(text, str):
        return None
    found = re.findall(r"\d+", text)
    if len(found) == 0:
        return None
    return found[0]


def parse_floor(text):
    """Return (floor number, status) for a text like Floor : 12."""
    if not isinstance(text, str):
        return float("nan"), "no_text"
    digits = find_first_number(text)
    if digits is None:
        return float("nan"), "no_number"
    number = int(digits)
    if number < FLOOR_MIN or number > FLOOR_MAX:
        return float("nan"), "out_of_range"
    return float(number), "ok"


def parse_built_year(text):
    """Return (year, status) for a text like Built in year : 2019."""
    if not isinstance(text, str):
        return float("nan"), "no_text"
    digits = find_first_number(text)
    if digits is None:
        return float("nan"), "no_number"
    if len(digits) != 4:
        return float("nan"), "not_a_year"
    year = int(digits)
    if year < YEAR_MIN:
        return float("nan"), "invalid_year"
    if year <= REFERENCE_YEAR:
        return float(year), "ok"
    if year <= YEAR_FUTURE_MAX:
        return float(year), "future_year"
    return float("nan"), "invalid_year"


def make_type_group(property_type, title):
    """Return (type_group, rule). Only other rows with the word studio become flat."""
    is_other = property_type == "other" and isinstance(title, str)
    if is_other and re.search(r"\bstudio", title.lower()):
        return "flat", "studio_title"
    return property_type, "raw"