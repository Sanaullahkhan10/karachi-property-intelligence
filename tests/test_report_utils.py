"""Tests for src/report_utils.py."""

from report_utils import num, pct, percent


def test_percent():
    assert percent(1, 3) == 33.3
    assert percent(1, 8) == 12.5
    assert percent(0, 10) == 0.0
    assert percent(5, 0) == 0.0


def test_num():
    assert num(0) == "0"
    assert num(999) == "999"
    assert num(1000) == "1,000"
    assert num(1234567) == "1,234,567"
    assert num(12.7) == "12"


def test_pct():
    assert pct(1, 3) == "33.3 %"
    assert pct(1, 8) == "12.5 %"
    assert pct(5, 0) == "0.0 %"