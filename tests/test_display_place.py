"""Tests for the readable place names used in charts and notebooks."""

from growth_utils import display_place


def test_display_place_keeps_acronyms_in_capitals():
    assert display_place("dha defence") == "DHA Defence"


def test_display_place_keeps_small_letters_between_hyphens():
    assert display_place("gulistan-e-jauhar") == "Gulistan-e-Jauhar"
    assert display_place("gulshan-e-iqbal town") == "Gulshan-e-Iqbal Town"