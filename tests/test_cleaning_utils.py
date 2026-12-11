"""Tests for the pure cleaning functions in src/cleaning_utils.py."""

import pandas as pd

from cleaning_utils import (
    find_first_number,
    make_type_group,
    parse_built_year,
    parse_floor,
)


def test_find_first_number():
    assert find_first_number("Floor : 12") == "12"
    assert find_first_number("Floor : 12 and 5") == "12"
    assert find_first_number("Built in year") is None
    assert find_first_number(None) is None
    assert find_first_number(float("nan")) is None


def test_parse_floor_ok_values():
    # (text, expected floor number); 0 and 60 are the edges of the valid range
    cases = [("Floor : 12", 12.0), ("Floor: 3", 3.0), ("Floor : 0", 0.0), ("Floor : 60", 60.0)]
    for text, expected in cases:
        number, status = parse_floor(text)
        assert number == expected
        assert status == "ok"


def test_parse_floor_bad_values():
    # Junk floors seen in the data must become missing, with a clear status
    cases = [
        ("Floor : 61", "out_of_range"),
        ("Floor : 0201", "out_of_range"),
        ("Floor : 123456789", "out_of_range"),
        ("Floor", "no_number"),
        (float("nan"), "no_text"),
        (None, "no_text"),
    ]
    for text, expected_status in cases:
        number, status = parse_floor(text)
        assert pd.isna(number)
        assert status == expected_status


def test_parse_built_year_ok():
    cases = [
        ("Built in year : 2019", 2019.0),
        ("Built in year: 2026", 2026.0),
        ("Built in year : 1950", 1950.0),
    ]
    for text, expected in cases:
        year, status = parse_built_year(text)
        assert year == expected
        assert status == "ok"


def test_parse_built_year_future():
    # 2027 to 2032 are kept as future_year (likely off-plan projects)
    for expected in [2027, 2030, 2032]:
        year, status = parse_built_year("Built in year : " + str(expected))
        assert year == float(expected)
        assert status == "future_year"


def test_parse_built_year_missing_cases():
    cases = [
        ("Built in year : 1949", "invalid_year"),
        ("Built in year : 0201", "invalid_year"),
        ("Built in year : 2033", "invalid_year"),
        ("Built in year : 2222", "invalid_year"),
        ("Built in year : 15", "not_a_year"),
        ("Built in year", "no_number"),
        (float("nan"), "no_text"),
    ]
    for text, expected_status in cases:
        year, status = parse_built_year(text)
        assert pd.isna(year)
        assert status == expected_status


def test_make_type_group_studio_rule():
    assert make_type_group("other", "Studio Apartment for Sale") == ("flat", "studio_title")
    assert make_type_group("other", "STUDIO flat") == ("flat", "studio_title")


def test_make_type_group_keeps_other_types():
    assert make_type_group("other", "Property for Sale") == ("other", "raw")
    assert make_type_group("other", None) == ("other", "raw")
    assert make_type_group("house", "Studio") == ("house", "raw")
    assert make_type_group("plot", "Studio plot") == ("plot", "raw")
    # the word must start with studio, so a longer word does not count
    assert make_type_group("other", "Rockstudio house") == ("other", "raw")