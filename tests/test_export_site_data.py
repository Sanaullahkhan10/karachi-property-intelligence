"""Tests for src/export_site_data.py. All table data below is made up."""

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_export_module():
    """Load the script by its path, so the test does not depend on import settings."""
    path = ROOT / "src" / "export_site_data.py"
    spec = importlib.util.spec_from_file_location("export_site_data", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["export_site_data"] = module
    spec.loader.exec_module(module)
    return module


export = load_export_module()


def make_profile_row(**values):
    """One made-up profile row; any column can be changed with a keyword."""
    row = {
        "purpose": "sale",
        "type_group": "flat",
        "area": "Test Society",
        "area_root": "Test Society",
        "listings": 50,
        "median_price_per_sq_yd": 100000.0,
        "p25_price_per_sq_yd": 80000.0,
        "p75_price_per_sq_yd": 120000.0,
        "median_price_pkr": 28500000.0,
        "median_area_sq_yd": 120.0,
        "dist_centre_km": 12.5,
        "gross_yield_percent": float("nan"),
        "yield_sale_listings": float("nan"),
        "yield_rent_listings": float("nan"),
        "yield_quality": float("nan"),
        "growth_place": float("nan"),
        "growth_scope": float("nan"),
        "growth_ratio": float("nan"),
        "growth_ci_low": float("nan"),
        "growth_ci_high": float("nan"),
        "growth_confidence": float("nan"),
    }
    row.update(values)
    return row


def make_pins(*names):
    rows = []
    for position, name in enumerate(names):
        rows.append(
            {
                "area": name,
                "latitude": 24.8 + position * 0.01,
                "longitude": 67.0 + position * 0.01,
            }
        )
    return pd.DataFrame(rows)


def test_group_has_only_allowed_fields():
    profiles = pd.DataFrame([make_profile_row()])
    groups, _ = export.build_groups(profiles, make_pins("Test Society"))
    assert len(groups) == 1
    assert set(groups[0]) == set(export.ALLOWED_FIELDS)
    assert groups[0]["lat"] == 24.8
    assert groups[0]["lon"] == 67.0
    assert groups[0]["price_sq_yd"] == 100000.0


def test_small_groups_are_left_out_and_counted():
    profiles = pd.DataFrame(
        [
            make_profile_row(area="Big", listings=30),
            make_profile_row(area="Small", listings=29),
        ]
    )
    groups, notes = export.build_groups(profiles, make_pins("Big", "Small"))
    assert [group["area"] for group in groups] == ["Big"]
    assert notes["too_few_listings"] == 1


def test_area_without_a_pin_is_left_out_and_named():
    profiles = pd.DataFrame(
        [make_profile_row(area="Pinned"), make_profile_row(area="Lost")]
    )
    groups, notes = export.build_groups(profiles, make_pins("Pinned"))
    assert [group["area"] for group in groups] == ["Pinned"]
    assert notes["no_pin"] == ["Lost"]


def test_empty_values_become_none_and_json_has_no_nan(tmp_path):
    profiles = pd.DataFrame([make_profile_row(type_group="plot")])
    groups, _ = export.build_groups(profiles, make_pins("Test Society"))
    assert groups[0]["growth_times"] is None
    assert groups[0]["rent_share_pct"] is None
    assert groups[0]["growth_wider"] is None
    payload = export.build_payload(groups)
    path = tmp_path / "data" / "map_data.json"
    export.write_json(payload, path)
    text = path.read_text(encoding="utf-8")
    assert "NaN" not in text
    assert json.loads(text) == payload


def test_rent_share_and_growth_are_copied():
    row = make_profile_row(
        gross_yield_percent=4.3,
        yield_sale_listings=40,
        yield_rent_listings=22,
        yield_quality="ok",
        growth_place="test society",
        growth_scope="parent area",
        growth_ratio=1.98,
        growth_ci_low=1.88,
        growth_ci_high=2.01,
        growth_confidence="high",
    )
    groups, notes = export.build_groups(pd.DataFrame([row]), make_pins("Test Society"))
    group = groups[0]
    assert group["rent_share_pct"] == 4.3
    assert group["rent_share_sale_n"] == 40
    assert group["rent_share_rent_n"] == 22
    assert group["rent_share_quality"] == "ok"
    assert group["growth_times"] == 1.98
    assert group["growth_wider"] is True
    # The place name comes back with capital letters from the area names.
    assert group["growth_place"] == "Test Society"
    assert notes["place_name_rebuilt"] == []


def test_place_name_is_rebuilt_when_the_tables_have_no_good_spelling():
    row = make_profile_row(
        growth_place="dha phase 6",
        growth_scope="area",
        growth_ratio=2.0,
        growth_ci_low=1.9,
        growth_ci_high=2.1,
        growth_confidence="medium",
    )
    groups, notes = export.build_groups(pd.DataFrame([row]), make_pins("Test Society"))
    assert groups[0]["growth_place"] == "DHA Phase 6"
    assert groups[0]["growth_wider"] is False
    assert notes["place_name_rebuilt"] == ["DHA Phase 6"]


def test_rent_share_given_on_one_side_only_is_dropped_and_reported():
    row = make_profile_row(gross_yield_percent=4.0)
    groups, notes = export.build_groups(pd.DataFrame([row]), make_pins("Test Society"))
    assert groups[0]["rent_share_pct"] is None
    assert notes["rent_share_mismatch"] == ["Test Society"]


def test_groups_are_sorted_sale_first_then_type_then_name():
    profiles = pd.DataFrame(
        [
            make_profile_row(area="B", purpose="rent", type_group="flat"),
            make_profile_row(area="B", purpose="sale", type_group="plot"),
            make_profile_row(area="C", purpose="sale", type_group="flat"),
            make_profile_row(area="A", purpose="sale", type_group="flat"),
            make_profile_row(area="A", purpose="sale", type_group="house"),
        ]
    )
    groups, _ = export.build_groups(profiles, make_pins("A", "B", "C"))
    order = [(g["purpose"], g["type"], g["area"]) for g in groups]
    assert order == [
        ("sale", "flat", "A"),
        ("sale", "flat", "C"),
        ("sale", "house", "A"),
        ("sale", "plot", "B"),
        ("rent", "flat", "B"),
    ]


def test_price_order_problem_is_reported():
    row = make_profile_row(p25_price_per_sq_yd=150000.0)
    _, notes = export.build_groups(pd.DataFrame([row]), make_pins("Test Society"))
    assert notes["bad_price_order"] == ["Test Society"]


def test_pin_outside_karachi_is_reported_but_kept():
    pins = pd.DataFrame(
        [{"area": "Test Society", "latitude": 31.5, "longitude": 74.3}]
    )
    groups, notes = export.build_groups(pd.DataFrame([make_profile_row()]), pins)
    assert len(groups) == 1
    assert notes["outside_karachi"] == ["Test Society"]


def test_missing_column_stops_with_a_clear_message():
    profiles = pd.DataFrame([make_profile_row()]).drop(columns=["listings"])
    try:
        export.build_groups(profiles, make_pins("Test Society"))
    except ValueError as error:
        assert "listings" in str(error)
    else:
        raise AssertionError("A missing column should stop the export")


def test_unknown_type_and_purpose_stop_the_export():
    for change in [{"type_group": "villa"}, {"purpose": "lease"}]:
        profiles = pd.DataFrame([make_profile_row(**change)])
        try:
            export.build_groups(profiles, make_pins("Test Society"))
        except ValueError:
            continue
        raise AssertionError("An unknown value should stop the export")


def test_two_pins_for_one_area_stop_the_export():
    pins = make_pins("Test Society", "Test Society")
    try:
        export.build_groups(pd.DataFrame([make_profile_row()]), pins)
    except ValueError as error:
        assert "Test Society" in str(error)
    else:
        raise AssertionError("Duplicate pins should stop the export")


def test_check_blocks_extra_fields_links_and_long_text():
    groups, _ = export.build_groups(
        pd.DataFrame([make_profile_row()]), make_pins("Test Society")
    )
    export.check_payload(export.build_payload(groups))

    bad_field = [dict(groups[0], title="A listing title")]
    bad_link = [dict(groups[0], area="see http://example.test")]
    bad_mail = [dict(groups[0], area="call me@example.test")]
    bad_long = [dict(groups[0], area="x" * 101)]
    for bad_groups in [bad_field, bad_link, bad_mail, bad_long]:
        try:
            export.check_payload(export.build_payload(bad_groups))
        except ValueError:
            continue
        raise AssertionError("The check should block this group")


def test_payload_counts():
    profiles = pd.DataFrame(
        [
            make_profile_row(area="A", type_group="flat"),
            make_profile_row(area="A", type_group="house"),
            make_profile_row(area="B", type_group="flat"),
        ]
    )
    groups, _ = export.build_groups(profiles, make_pins("A", "B"))
    meta = export.build_payload(groups)["meta"]
    assert meta["area_count"] == 2
    assert meta["group_count"] == 3
    assert meta["data_date"] == "2026-12-08"
    assert meta["min_listings"] == 30


def test_summary_is_short():
    groups, notes = export.build_groups(
        pd.DataFrame([make_profile_row()]), make_pins("Test Society")
    )
    lines = export.summary_lines(export.build_payload(groups), notes)
    assert 5 < len(lines) < 60


def test_saved_site_data_matches_the_area_tables():
    """The committed page data must be rebuilt after the tables change."""
    profiles_path = ROOT / "data" / "processed" / "area_profiles_2026.csv"
    pins_path = ROOT / "data" / "processed" / "area_pins_2026.csv"
    saved_path = ROOT / "site" / "data" / "map_data.json"
    for path in [profiles_path, pins_path, saved_path]:
        if not path.exists():
            pytest.skip("Missing " + path.name + " (not available here)")
    groups, _ = export.build_groups(
        pd.read_csv(profiles_path), pd.read_csv(pins_path)
    )
    saved = json.loads(saved_path.read_text(encoding="utf-8"))
    assert saved["groups"] == groups
    assert saved["meta"]["group_count"] == len(groups)
