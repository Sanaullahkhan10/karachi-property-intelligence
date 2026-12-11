"""Helpers for the 2023 Karachi file. Pure functions: no file access, easy to test."""
import pandas as pd

PRICE_UNITS = {"crore": 10_000_000, "lakh": 100_000}
# A month counts as 30 days and a year as 365 days, so listing ages are approximate.
DAYS_PER_UNIT = {"hour": 1 / 24, "day": 1, "week": 7, "month": 30, "year": 365}
# Place texts end with these two parts, for example "DHA Phase 6, DHA Defence, Karachi, Sindh".
CITY_PARTS = ["karachi", "sindh"]


def parse_price_text(texts):
    """Read texts like '3.5 Crore' or '75 Lakh'. Returns the price in PKR and the unit word."""
    cleaned = texts.str.strip().str.lower()
    found = cleaned.str.extract(r"^([\d,]+(?:\.\d+)?)\s*(crore|lakh)$")
    numbers = pd.to_numeric(found[0].str.replace(",", "", regex=False), errors="coerce")
    units = found[1]
    return numbers * units.map(PRICE_UNITS), units


def parse_area_sq_yd(texts):
    """Read texts like '222 Sq. Yd.'. Other units, zero or other text give missing."""
    cleaned = texts.str.strip().str.lower()
    found = cleaned.str.extract(r"^([\d,]+(?:\.\d+)?)\s*sq\.?\s*yd\.?$")
    numbers = pd.to_numeric(found[0].str.replace(",", "", regex=False), errors="coerce")
    return numbers.where(numbers > 0)


def parse_listing_age(texts):
    """Read texts like '3 weeks ago'. Returns the number, the unit and the age in days."""
    cleaned = texts.str.strip().str.lower()
    found = cleaned.str.extract(r"^(\d+)\s+(hour|day|week|month|year)s?\s+ago$")
    numbers = pd.to_numeric(found[0], errors="coerce")
    units = found[1]
    return numbers, units, numbers * units.map(DAYS_PER_UNIT)


def split_place(texts):
    """Split a text like 'DHA Phase 6, DHA Defence, Karachi, Sindh' into place levels.

    The city and province parts at the end are removed. The first part is the most
    specific place (leaf) and the last remaining part is the top place. Missing text
    gives missing levels and depth 0.
    """
    leaves = []
    parents = []
    tops = []
    depths = []
    for text in texts:
        parts = []
        if not pd.isna(text):
            parts = [part.strip() for part in str(text).split(",") if part.strip()]
        while parts and parts[-1].lower() in CITY_PARTS:
            parts.pop()
        leaves.append(parts[0] if parts else None)
        parents.append(parts[1] if len(parts) >= 2 else None)
        tops.append(parts[-1] if parts else None)
        depths.append(len(parts))
    columns = {"place_leaf": leaves, "place_parent": parents, "place_top": tops,
               "place_depth": depths}
    return pd.DataFrame(columns, index=texts.index)


def title_has_rent_word(titles):
    """True where a title has the word rent, rental or rented. Used only as a flag."""
    return titles.fillna("").str.contains(r"\brent(?:al|ed)?\b", case=False, regex=True)
