"""Tests for src/parsing_utils.py. The texts are made up, they are not real listings."""

import pandas as pd
import pytest

from parsing_utils import (
    parse_area,
    parse_furnished_tag,
    parse_parking_spaces,
    parse_price,
    split_location,
)


def test_parse_price_units():
    texts = pd.Series(["PKR 2.85 Crore", "PKR 50 Lakh", "1,500 Thousand", "PKR 1.2 Arab"])
    unit, price = parse_price(texts)
    assert list(unit) == ["crore", "lakh", "thousand", "arab"]
    assert list(price) == pytest.approx([28500000, 5000000, 1500000, 1200000000])


def test_parse_price_unreadable_gives_missing():
    # no unit word, no number, empty text and an unknown unit must never become a price
    texts = pd.Series(["PKR 5,000", "Call for price", None, "PKR 10 Million"])
    _unit, price = parse_price(texts)
    assert price.isna().all()


def test_parse_price_keeps_the_index():
    texts = pd.Series(["1 Lakh", "2 Lakh"], index=[7, 9])
    unit, price = parse_price(texts)
    assert list(price.index) == [7, 9]
    assert list(unit.index) == [7, 9]


def test_parse_area_units():
    texts = pd.Series(["120 Sq. Yd.", "1,800 Sq. Ft.", "2,420.5 Sq. Yd."])
    unit, area = parse_area(texts)
    assert list(unit) == ["yd", "ft", "yd"]
    # 1,800 sq ft is 200 sq yd
    assert list(area) == pytest.approx([120.0, 200.0, 2420.5])


def test_parse_area_never_guesses_other_units():
    texts = pd.Series(["4 Marla", "1 Kanal", "300 Sq. M.", "Sq. Yd.", None])
    _unit, area = parse_area(texts)
    assert area.isna().all()


def test_split_location():
    texts = pd.Series([
        "DHA Phase 8, DHA Defence",
        "Clifton, Karachi",
        "  Gulshan-e-Iqbal ,  karachi ",
        None,
    ])
    society, phase_block = split_location(texts)
    # child and parent: the parent is the society, the child is the phase or block
    assert society.iloc[0] == "DHA Defence"
    assert phase_block.iloc[0] == "DHA Phase 8"
    # place and city: the place is the society and there is no phase or block
    assert society.iloc[1] == "Clifton"
    assert pd.isna(phase_block.iloc[1])
    # spaces and capital letters of the city do not matter
    assert society.iloc[2] == "Gulshan-e-Iqbal"
    assert pd.isna(phase_block.iloc[2])
    # no location gives missing values
    assert pd.isna(society.iloc[3])
    assert pd.isna(phase_block.iloc[3])


def test_parse_furnished_tag():
    furnished = pd.Series(["Furnished", " furnished ", "Unfurnished", None, None, None])
    amenities = pd.Series([
        None,
        None,
        None,
        "Parking Spaces : 2;Furnished;Lawn",
        "Semi-Furnished",
        "Furnished Kitchen",
    ])
    result = parse_furnished_tag(furnished, amenities)
    # only the exact tag counts, similar words do not
    assert list(result) == [1, 1, 0, 1, 0, 0]


def test_parse_parking_spaces():
    parking = pd.Series(["Parking Spaces : 2", "Parking Spaces: 10", "Parking Spaces", None])
    result = parse_parking_spaces(parking)
    assert list(result.iloc[:2]) == [2.0, 10.0]
    # a bare label or no text stays missing, it is not turned into 0
    assert result.iloc[2:].isna().all()