"""Tests for src/area_utils.py."""

import numpy as np
import pytest

from area_utils import MAX_DEPTH, chain_of, clean_name, final_area, km_between


def test_clean_name():
    assert clean_name("  DHA Phase 8 ") == "DHA Phase 8"
    assert clean_name("") is None
    assert clean_name("   ") is None
    assert clean_name(None) is None
    assert clean_name(float("nan")) is None
    assert clean_name(123) == "123"


def test_km_between_known_distances():
    # one degree of latitude is about 111.19 km
    assert km_between(24.0, 67.0, 25.0, 67.0) == pytest.approx(111.19, abs=0.05)
    assert km_between(24.86, 67.01, 24.86, 67.01) == pytest.approx(0.0, abs=1e-9)
    # the distance is the same in both directions
    forward = km_between(24.8, 67.0, 25.0, 67.2)
    backward = km_between(25.0, 67.2, 24.8, 67.0)
    assert forward == pytest.approx(backward)


def test_km_between_works_with_arrays():
    lats = np.array([24.0, 24.0])
    lons = np.array([67.0, 67.0])
    distances = km_between(lats, lons, 25.0, 67.0)
    assert list(distances) == pytest.approx([111.19, 111.19], abs=0.05)


def test_chain_of():
    parent_of = {"Emaar Crescent Bay": "DHA Phase 8", "DHA Phase 8": "DHA Defence"}
    assert chain_of("Emaar Crescent Bay", parent_of) == ["Emaar Crescent Bay", "DHA Phase 8", "DHA Defence"]
    assert chain_of("DHA Defence", parent_of) == ["DHA Defence"]
    assert chain_of("Unknown place", parent_of) == ["Unknown place"]


def test_chain_of_loop_and_depth_limit():
    # a loop must stop instead of running forever
    assert chain_of("A", {"A": "B", "B": "A"}) == ["A", "B"]
    # a very long chain is cut at max_depth
    long_tree = {str(i): str(i + 1) for i in range(30)}
    assert chain_of("0", long_tree, max_depth=4) == ["0", "1", "2", "3"]
    assert len(chain_of("0", long_tree)) == MAX_DEPTH


def test_final_area():
    moves_to = {"Sector 1": "Scheme 33 North", "Scheme 33 North": "Scheme 33"}
    assert final_area("Sector 1", moves_to) == "Scheme 33"
    assert final_area("Scheme 33", moves_to) == "Scheme 33"
    assert final_area("Other place", {}) == "Other place"


def test_final_area_loop_stops():
    assert final_area("A", {"A": "B", "B": "A"}) in ("A", "B")