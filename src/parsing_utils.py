"""Pure parsing functions for the stage 1 cleaning of the 2026 Karachi file.

They take pandas Series of raw text and return Series. They read no files and
print nothing, so they are easy to test. They are used by src/cleaning.py and
tested in tests/test_parsing_utils.py.

Rules:
  1. Price = number x unit word (thousand, lakh, crore, arab). Any other unit
     gives a missing price.
  2. Area is converted to sq yd only for the units sq yd and sq ft (1 sq yd = 9 sq ft).
     Marla, Kanal and every other unit give a missing area (never guessed).
  3. Location is "first part, last part". If the last part is only the city, the first
     part is the society. Otherwise the last part is the society and the first part
     is the phase or block.
  4. Furnished counts only when the exact tag Furnished is present.
  5. Parking spaces are read only from text like Parking Spaces : 2.
     Unknown stays missing, it is not turned into 0.
"""

import pandas as pd

PRICE_MULTIPLIERS = {"thousand": 1000, "lakh": 100000, "crore": 10000000, "arab": 1000000000}
SQ_FT_PER_SQ_YD = 9


def parse_price(price_text):
    """Return (price_unit, price_pkr) for a Series of price texts."""
    price_unit = price_text.str.findall(r"[A-Za-z]+").str[-1].str.lower()
    number_text = price_text.str.extract(r"([\d,]*\.?\d+)")[0].str.replace(",", "", regex=False)
    number = pd.to_numeric(number_text, errors="coerce")
    price_pkr = number * price_unit.map(PRICE_MULTIPLIERS)
    return price_unit, price_pkr


def parse_area(area_text):
    """Return (area_unit, area_sq_yd) for a Series of area texts."""
    area_unit = area_text.str.findall(r"[A-Za-z]+").str[-1].str.lower()
    number_text = area_text.str.extract(r"([\d,]+\.?\d*)")[0].str.replace(",", "", regex=False)
    number = pd.to_numeric(number_text, errors="coerce")
    is_sq_yd = area_unit == "yd"
    is_sq_ft = area_unit == "ft"
    area_sq_yd = number.where(is_sq_yd)
    area_sq_yd.loc[is_sq_ft] = number[is_sq_ft] / SQ_FT_PER_SQ_YD
    return area_unit, area_sq_yd


def split_location(location):
    """Return (society_raw, phase_block_raw) for a Series of texts like child, parent."""
    parts = location.str.split(",")
    first_part = parts.str[0].str.strip()
    last_part = parts.str[-1].str.strip()
    city_only = last_part.str.lower() == "karachi"
    society_raw = first_part.where(city_only, last_part)
    phase_block_raw = first_part.where(~city_only)
    return society_raw, phase_block_raw


def parse_furnished_tag(furnished, amenities):
    """Return 1 when the exact tag Furnished is in the furnished or the amenities text, else 0."""
    in_column = furnished.str.strip().str.lower() == "furnished"
    in_amenities = amenities.str.contains(
        r"(?:^|;)\s*Furnished\s*(?:;|$)", case=False, na=False, regex=True
    )
    return (in_column.fillna(False) | in_amenities).astype(int)


def parse_parking_spaces(parking):
    """Return the number of parking spaces, or missing when the text has no number."""
    number_text = parking.str.extract(r"Parking Spaces\s*:\s*(\d+)")[0]
    return pd.to_numeric(number_text, errors="coerce")