"""Tests for the rent or buy data export (made-up tables, no listing data)."""

import json

import pandas as pd
import pytest

from export_site_rent_buy import (
    ALLOWED_FIELDS,
    build_groups,
    check_payload,
    to_json_text,
)


def make_yields():
    return pd.DataFrame(
        {
            "area": ["Area B", "Area A", "Area C", "Area D", "Area E"],
            "type_group": ["flat", "flat", "flat", "house", "plot"],
            "sale_listings": [12, 40, 9, 30, 50],
            "rent_listings": [10, 30, 30, 30, 50],
            "median_sale_per_sq_yd": [100000.0, 150000.123, 90000.0, 120000.0, 80000.0],
            "median_rent_per_sq_yd": [400.0, 500.456, 300.0, float("nan"), 200.0],
        }
    )


def make_profiles():
    return pd.DataFrame(
        {
            "purpose": ["sale", "rent", "sale"],
            "type_group": ["flat", "flat", "flat"],
            "area": ["Area A", "Area A", "Area X"],
            "median_area_sq_yd": [100.04, 90.0, 500.0],
        }
    )


def test_only_valid_home_groups_are_kept_in_page_order():
    groups, skipped = build_groups(make_yields(), make_profiles())
    # C has under 10 sale listings, D has no rent, E is a plot
    assert [group["area"] for group in groups] == ["Area A", "Area B"]
    assert len(skipped) == 3


def test_numbers_are_rounded_and_size_comes_from_the_sale_profile():
    groups, _ = build_groups(make_yields(), make_profiles())
    first = groups[0]
    assert first["sale_per_sq_yd"] == 150000.12
    assert first["rent_per_sq_yd"] == 500.46
    assert first["size_sq_yd"] == 100.0
    assert first["sale_listings"] == 40
    assert groups[1]["size_sq_yd"] is None


def test_groups_have_only_the_allowed_fields():
    groups, _ = build_groups(make_yields(), make_profiles())
    for group in groups:
        assert sorted(group) == sorted(ALLOWED_FIELDS)
    check_payload({"meta": {}, "groups": groups})


def test_check_payload_blocks_links_and_empty_data():
    groups, _ = build_groups(make_yields(), make_profiles())
    bad = dict(groups[0])
    bad["area"] = "see www.example.com"
    with pytest.raises(ValueError):
        check_payload({"meta": {}, "groups": [bad]})
    with pytest.raises(ValueError):
        check_payload({"meta": {}, "groups": []})
    extra = dict(groups[0])
    extra["title"] = "not allowed"
    with pytest.raises(ValueError):
        check_payload({"meta": {}, "groups": [extra]})


def test_missing_column_stops_the_export():
    table = make_yields().drop(columns=["median_rent_per_sq_yd"])
    with pytest.raises(ValueError):
        build_groups(table, make_profiles())


def test_json_text_can_be_read_back():
    groups, _ = build_groups(make_yields(), make_profiles())
    payload = {"meta": {"few_below": 20}, "groups": groups}
    text = to_json_text(payload)
    assert text.endswith("\n")
    assert json.loads(text) == payload
