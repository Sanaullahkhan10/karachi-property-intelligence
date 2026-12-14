"""Tests for the deal checker helpers (made-up numbers only)."""
import pytest

from deal_utils import (
    POSITION_TEXT,
    VERDICT_TEXT,
    deal_verdict,
    gap_percent,
    price_position,
    to_pkr,
)


def test_amounts_become_whole_pkr():
    assert to_pkr(2.85, "Crore") == 28_500_000
    assert to_pkr(2.1, "Lakh") == 210_000
    assert to_pkr(0.01, "Lakh") == 1_000


def test_unknown_unit_is_an_error():
    with pytest.raises(KeyError):
        to_pkr(1, "Million")


def test_verdict_edges_belong_to_the_range():
    assert deal_verdict(99, 100, 200) == "below"
    assert deal_verdict(100, 100, 200) == "inside"
    assert deal_verdict(200, 100, 200) == "inside"
    assert deal_verdict(201, 100, 200) == "above"


def test_gap_is_negative_when_the_price_is_lower():
    assert gap_percent(120, 100) == pytest.approx(20)
    assert gap_percent(80, 100) == pytest.approx(-20)
    assert gap_percent(100, 100) == 0


def test_price_position_bands():
    # p25 = 10, median = 20, p75 = 30
    assert price_position(9, 10, 20, 30) == "below_usual"
    assert price_position(10, 10, 20, 30) == "lower_half"
    assert price_position(20, 10, 20, 30) == "lower_half"
    assert price_position(21, 10, 20, 30) == "upper_half"
    assert price_position(30, 10, 20, 30) == "upper_half"
    assert price_position(31, 10, 20, 30) == "above_usual"


def test_every_result_has_text_in_plain_words():
    assert set(VERDICT_TEXT) == {"below", "inside", "above"}
    assert set(POSITION_TEXT) == {"below_usual", "lower_half", "upper_half", "above_usual"}
    texts = [part for pair in VERDICT_TEXT.values() for part in pair]
    texts += list(POSITION_TEXT.values())
    for text in texts:
        assert text.strip()
        for hard_word in ("median", "percentile", "quartile", "p25", "p75"):
            assert hard_word not in text.lower()