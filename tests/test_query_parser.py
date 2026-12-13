"""Tests for query_parser. All search texts are made up, so are most area names."""
import pytest

from query_parser import expand_place, normalise, parse_query
from recommender import DEFAULT_WEIGHTS

AREAS = {
    "Lakeview": "Lakeview",
    "Lakeview - Block 5": "Lakeview",
    "Gulshan-e-Nadia": "North District",
    "Gulshan-e-Sara": "North District",
    "Hill Town - Precinct 10-A": "Hill Town Karachi",
    "Hill Town Karachi": "Hill Town Karachi",
    "DHA Phase 6": "DHA Defence",
    "Sunrise Commercial Area": "DHA Defence",
    "Maple Cooperative Housing Society": "East District",
    "Orchid": "East District",
    "Orchid Block 2": "East District",
    "Rose Villas": "East District",
}


def parse(text):
    return parse_query(text, AREAS)


def has_warning(parsed, part):
    return any(part in warning for warning in parsed.warnings)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2 crore", 20_000_000),
        ("2.5cr", 25_000_000),
        (".5 crore", 5_000_000),
        ("80 lakh", 8_000_000),
        ("80 lacs", 8_000_000),
        ("60k", 60_000),
        ("1.5 arab", 1_500_000_000),
        ("2 million", 2_000_000),
        ("45,000", 45_000),
        ("PKR 1,50,000", 150_000),
        ("rs. 4500", 4_500),
        ("75000 rupees", 75_000),
        ("1 crore 50 lakh", 15_000_000),
        ("1 crore and 50 lakh", 15_000_000),
    ],
)
def test_money_is_read_as_pkr(text, expected):
    assert parse("budget " + text).budget_pkr == expected


def test_largest_amount_is_the_budget():
    for text in ["between 50 lakh and 1 crore", "80 lakh to 1 crore"]:
        parsed = parse(text)
        assert parsed.budget_pkr == 10_000_000
        assert has_warning(parsed, "largest")
    assert parse("1 to 2 crore").budget_pkr == 20_000_000
    assert parse("between 1 crore and 50 lakh").budget_pkr == 10_000_000


def test_number_without_unit_is_not_guessed():
    parsed = parse("flat under 2")
    assert parsed.budget_pkr is None
    assert has_warning(parsed, "with a unit")
    assert parse("call 03001234567").budget_pkr is None


@pytest.mark.parametrize(
    "text, expected",
    [
        ("120 sq yd", 120.0),
        ("120sqyd", 120.0),
        ("120 sq. yd.", 120.0),
        ("200 yards", 200.0),
        ("240 gaz", 240.0),
        ("500 square yards", 500.0),
        ("1,200 sq ft", 133.33),
        ("900 square feet", 100.0),
        ("120 sq yd or 1080 sq ft", 120.0),
    ],
)
def test_size_is_read_as_sq_yd(text, expected):
    parsed = parse("plot of " + text)
    assert parsed.size_sq_yd == expected
    assert parsed.budget_pkr is None


def test_size_is_not_guessed():
    assert parse("plot on 100 feet road").size_sq_yd is None
    two = parse("120 yards or 240 yards")
    assert two.size_sq_yd is None and has_warning(two, "several sizes")
    for text in ["5 marla house", "1 kanal plot"]:
        parsed = parse(text)
        assert parsed.size_sq_yd is None
        assert has_warning(parsed, "not converted")


def test_bedrooms_are_noted_and_not_read_as_money():
    parsed = parse("3 bed flat 2 crore")
    assert parsed.bedrooms == 3
    assert parsed.budget_pkr == 20_000_000
    assert has_warning(parsed, "bedrooms")


def test_purpose():
    assert parse("flat for rent").purpose == "rent"
    assert parse("60k per month").purpose == "rent"
    assert parse("buy a flat").purpose == "sale"
    assert parse("house for sale").purpose == "sale"
    assert parse("a flat").purpose is None
    both = parse("buy or rent a flat")
    assert both.purpose is None and has_warning(both, "both")


def test_rental_yield_means_a_buyer():
    parsed = parse("flat with good rental yield")
    assert parsed.purpose == "sale"
    assert parsed.needs == ["yield"]
    installments = parse("house on easy monthly installments")
    assert installments.purpose is None
    assert has_warning(installments, "installment")


def test_property_type():
    assert parse("2 apartments").type_group == "flat"
    assert parse("small bungalow").type_group == "house"
    assert parse("upper portion of a house").type_group == "portion"
    assert parse("residential plot").type_group == "plot"
    assert parse("flat near my office").type_group == "flat"
    two = parse("house or flat")
    assert two.type_group is None and has_warning(two, "more than one")


@pytest.mark.parametrize("text", ["shop", "farm house", "penthouse", "commercial plot"])
def test_property_that_is_not_covered(text):
    parsed = parse(text + " for sale")
    assert parsed.type_group is None
    assert has_warning(parsed, "not covered")


def test_room_for_rent_is_not_covered():
    parsed = parse("room for rent")
    assert parsed.purpose == "rent"
    assert has_warning(parsed, "not covered: room")


@pytest.mark.parametrize(
    "text, place",
    [
        ("flat in Lakeview Block 5", "Lakeview - Block 5"),
        ("block 5 lakeview", "Lakeview - Block 5"),
        ("block5, lakeview", "Lakeview - Block 5"),
        ("gulshan nadia", "Gulshan-e-Nadia"),
        ("precinct 10a", "Hill Town - Precinct 10-A"),
        ("in hill town", "Hill Town Karachi"),
        ("phase 6 defence", "DHA Phase 6"),
        ("dha ph6", "DHA Phase 6"),
        ("maple society", "Maple Cooperative Housing Society"),
        ("sunrise commercial", "Sunrise Commercial Area"),
        ("block 2 orchid", "Orchid Block 2"),
        ("east district", "East District"),
    ],
)
def test_area_names_in_different_forms(text, place):
    assert parse(text).places == [place]


def test_place_covers_its_blocks_and_parent_covers_its_areas():
    assert parse("lakeview").areas == ["Lakeview", "Lakeview - Block 5"]
    assert parse("hill town").areas == ["Hill Town - Precinct 10-A", "Hill Town Karachi"]
    assert parse("in dha").areas == ["DHA Phase 6", "Sunrise Commercial Area"]
    assert expand_place("Orchid", AREAS) == ["Orchid", "Orchid Block 2"]


def test_words_inside_a_name_are_not_read_twice():
    parsed = parse("flat in rose villas")
    assert parsed.places == ["Rose Villas"]
    assert parsed.type_group == "flat"
    numbers = parse("lakeview block 5 2 crore")
    assert numbers.budget_pkr == 20_000_000


def test_two_places_and_leaving_one_out():
    assert parse("lakeview or orchid").places == ["Lakeview", "Orchid"]
    parsed = parse("flat not in lakeview")
    assert parsed.places == [] and parsed.areas == []
    assert has_warning(parsed, "not supported")


def test_name_hints_do_not_guess_an_area():
    short = parse("flat in gulshan")
    assert short.places == [] and has_warning(short, "did you mean Gulshan-e-Sara")
    typo = parse("flat in lakevew")
    assert typo.places == [] and has_warning(typo, "did you mean Lakeview")
    unknown = parse("flat in zebrapur")
    assert has_warning(unknown, "no area stats found for: zebrapur")
    block = parse("lakeview block 9")
    assert block.places == ["Lakeview"] and has_warning(block, "block 9")


def test_ordinary_words_give_no_warning():
    text = (
        "looking to buy a modern flat with parking near school and market, "
        "good family area, drawing room, lift and balcony, 2 crore"
    )
    assert parse(text).warnings == []


def test_needs_missing_fields_and_weights():
    parsed = parse("cheap flat near city centre, investment")
    assert parsed.needs == ["low_price", "growth", "central"]
    assert set(parsed.weights()) <= set(DEFAULT_WEIGHTS)
    assert parsed.missing_fields() == ["budget_pkr"]
    empty = parse("")
    assert empty.missing_fields() == ["purpose", "type_group", "budget_pkr"]
    assert empty.warnings == [] and empty.places == []


def test_normalise_keeps_numbers_whole():
    assert normalise("Block 13-D2, 45,000") == "block 13d2 45000"
    assert normalise("Gulshan-e-Iqbal") == "gulshan iqbal"
    assert normalise("block 13 d2") == "block 13d2"
