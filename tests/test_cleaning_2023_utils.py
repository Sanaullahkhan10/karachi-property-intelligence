"""Tests for the 2023 helpers. All texts and numbers are made up."""
import pandas as pd
import pytest

from cleaning_2023_utils import (
    parse_area_sq_yd,
    parse_listing_age,
    parse_price_text,
    split_place,
    title_has_rent_word,
)


def test_parse_price_text_reads_crore_and_lakh():
    prices, units = parse_price_text(pd.Series(["3.5 Crore", "75 Lakh", "1,200 Lakh"]))
    assert prices.tolist() == [35_000_000.0, 7_500_000.0, 120_000_000.0]
    assert units.tolist() == ["crore", "lakh", "lakh"]


def test_parse_price_text_gives_missing_for_other_text():
    prices, units = parse_price_text(pd.Series(["Call for price", "5 Arab", None, "2 Crore"]))
    assert prices.isna().tolist() == [True, True, True, False]
    assert units.isna().tolist() == [True, True, True, False]


def test_parse_area_sq_yd_reads_only_square_yards():
    sizes = parse_area_sq_yd(pd.Series(["222 Sq. Yd.", "1,000 Sq. Yd.", "5 Marla", "0 Sq. Yd.", None]))
    assert sizes.iloc[:2].tolist() == [222.0, 1000.0]
    assert sizes.iloc[2:].isna().all()


def test_parse_listing_age_reads_number_unit_and_days():
    texts = pd.Series(["3 weeks ago", "1 week ago", "5 hours ago", "2 months ago", "soon", None])
    values, units, days = parse_listing_age(texts)
    assert values.iloc[:4].tolist() == [3, 1, 5, 2]
    assert units.iloc[:4].tolist() == ["week", "week", "hour", "month"]
    assert days.iloc[:2].tolist() == [21, 7]
    assert days.iloc[2] == pytest.approx(5 / 24)
    assert days.iloc[3] == 60
    assert days.iloc[4:].isna().all()


def test_split_place_reads_levels():
    texts = pd.Series([
        "DHA Phase 6, DHA Defence, Karachi, Sindh",
        "Bahria Town Karachi, Karachi, Sindh",
        "Precinct 11-A, Precinct 11, Bahria Town Karachi, Karachi, Sindh",
        None,
    ])
    result = split_place(texts)
    assert result["place_leaf"].iloc[:3].tolist() == [
        "DHA Phase 6", "Bahria Town Karachi", "Precinct 11-A"]
    assert result["place_top"].iloc[:3].tolist() == [
        "DHA Defence", "Bahria Town Karachi", "Bahria Town Karachi"]
    assert result["place_parent"].iloc[0] == "DHA Defence"
    assert pd.isna(result["place_parent"].iloc[1])
    assert result["place_parent"].iloc[2] == "Precinct 11"
    assert result["place_depth"].tolist() == [2, 1, 3, 0]
    assert pd.isna(result["place_leaf"].iloc[3])


def test_title_has_rent_word():
    titles = pd.Series(["House for rent", "Rented flat", "Flat for sale", "Parent company", None])
    assert title_has_rent_word(titles).tolist() == [True, True, False, False, False]
