"""Tests for half-up rounding in report_utils (made-up numbers only)."""

from report_utils import pct, percent


def test_percent_rounds_ties_up():
    # 1 / 16 is exactly 6.25 percent, a true tie
    assert percent(1, 16) == 6.3
    assert percent(5, 16) == 31.3


def test_pct_text_rounds_ties_up():
    assert pct(1, 16) == "6.3 %"
    assert pct(5, 16) == "31.3 %"


def test_plain_values_and_zero_whole():
    assert pct(1, 3) == "33.3 %"
    assert pct(2, 3) == "66.7 %"
    assert percent(3, 0) == 0.0
    assert pct(3, 0) == "0.0 %"
