"""Tests for the search that joins the query parser and the recommender (made-up data)."""

import pandas as pd

from area_search import search_areas
from query_parser import parse_query

AREA_ROOTS = {"Zorbia": "Zorbia", "Kelmora": "Kelmora"}


def make_profiles():
    """Two made-up areas with flat sale prices. Yield and growth are empty."""
    rows = []
    for name, median, centre in [("Zorbia", 200000, 5.0), ("Kelmora", 120000, 10.0)]:
        rows.append(
            {
                "purpose": "sale",
                "type_group": "flat",
                "area": name,
                "area_root": name,
                "listings": 100,
                "median_price_per_sq_yd": median,
                "p25_price_per_sq_yd": median * 0.75,
                "p75_price_per_sq_yd": median * 1.25,
                "median_price_pkr": median * 100,
                "median_area_sq_yd": 100.0,
                "dist_centre_km": centre,
                "gross_yield_percent": float("nan"),
                "yield_sale_listings": float("nan"),
                "yield_rent_listings": float("nan"),
                "yield_quality": None,
                "growth_place": None,
                "growth_scope": None,
                "growth_ratio": float("nan"),
                "growth_ci_low": float("nan"),
                "growth_ci_high": float("nan"),
                "growth_confidence": None,
            }
        )
    return pd.DataFrame(rows)


def test_named_place_limits_the_search():
    result = search_areas("flat for sale in kelmora under 2 crore", make_profiles())
    assert result.status == "ok"
    assert list(result.results["area"]) == ["Kelmora"]
    assert "Kelmora" in result.searched


def test_no_place_named_searches_all_areas_and_says_so():
    result = search_areas("flat for sale under 2 crore", make_profiles())
    assert result.status == "ok"
    assert result.searched == "all areas"
    assert set(result.results["area"]) == {"Zorbia", "Kelmora"}


def test_unknown_place_stops_the_search():
    result = search_areas("flat for sale in tariq road under 2 crore", make_profiles())
    assert result.status == "place_unclear"
    assert "tariq road" in result.message
    assert result.results.empty


def test_typing_mistake_in_a_place_stops_the_search():
    result = search_areas("flat for sale in zorbi under 2 crore", make_profiles())
    assert result.status == "place_unclear"
    assert "Zorbia" in result.message


def test_second_place_with_a_typing_mistake_is_not_dropped_silently():
    text = "flat for sale in zorbia or kelmoar under 2 crore"
    result = search_areas(text, make_profiles())
    assert result.status == "place_unclear"
    assert "Kelmora" in result.message


def test_unmatched_phase_stops_the_search():
    text = "flat for sale in zorbia phase 9 under 2 crore"
    result = search_areas(text, make_profiles())
    assert result.status == "place_unclear"
    assert "phase 9" in result.message


def test_missing_budget_and_purpose_are_asked_for():
    result = search_areas("flat in zorbia", make_profiles())
    assert result.status == "need_more_info"
    assert "budget" in result.message
    assert "buy or rent" in result.message
    assert result.results.empty


def test_no_statistics_for_the_type_in_the_named_area():
    result = search_areas("plot for sale in zorbia under 2 crore", make_profiles())
    assert result.status == "no_data"
    assert result.results.empty


def test_budget_below_every_area_gives_no_match():
    result = search_areas("flat for sale in zorbia under 10 lakh", make_profiles())
    assert result.status == "no_match"
    assert result.results.empty
    assert "searched areas" in result.message
    assert "Closest:" in result.message


def test_stated_needs_and_size_reach_the_recommender():
    text = "cheap 100 sq yd flat for sale under 2 crore"
    result = search_areas(text, make_profiles())
    assert result.status == "ok"
    assert "low_price" in result.parsed.needs
    assert len(result.results) == 2


def test_parser_names_the_whole_unknown_place_phrase():
    parsed = parse_query("flat for sale in tariq road under 2 crore", AREA_ROOTS)
    assert parsed.place_problems == ["no area stats found for: tariq road"]
    assert parsed.place_problems[0] in parsed.warnings


def test_query_without_a_place_has_no_place_problem():
    parsed = parse_query("flat for sale under 2 crore", AREA_ROOTS)
    assert parsed.place_problems == []


def test_note_counts_the_areas_left_out():
    result = search_areas("flat for sale under 1 crore", make_profiles())
    assert result.status == "ok"
    assert "the budget fits 1 of 2 areas (at typical area sizes)" in result.notes


def test_note_when_no_listing_is_near_the_budget():
    result = search_areas("flat for sale under 90 crore", make_profiles())
    assert result.notes == ["no listings are estimated close to this budget: check the amount"]
