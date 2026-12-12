"""Tests for the display rounding helpers."""

import math

import numpy as np
import pandas as pd

from format_utils import format_half_up, round_frame, round_half_up


def test_exact_tie_rounds_up():
    assert round_half_up(3.685, 2) == 3.69  # pandas round gives 3.68 here


def test_float_tie_cases():
    assert round_half_up(2.675, 2) == 2.68
    assert round_half_up(1.005, 2) == 1.01
    assert round_half_up(0.5, 0) == 1.0
    assert round_half_up(2.5, 0) == 3.0


def test_non_ties_are_normal():
    assert round_half_up(3.684, 2) == 3.68
    assert round_half_up(3.686, 2) == 3.69
    assert round_half_up(27.137, 2) == 27.14


def test_negative_rounds_away_from_zero():
    assert round_half_up(-3.685, 2) == -3.69


def test_numpy_float_works():
    assert round_half_up(np.float64(3.685), 2) == 3.69


def test_nan_and_inf_stay():
    assert math.isnan(round_half_up(float("nan"), 2))
    assert math.isinf(round_half_up(float("inf"), 2))


def test_negative_zero_is_clean():
    assert format_half_up(-0.001, 2) == "0.00"


def test_format_half_up():
    assert format_half_up(3.685) == "3.69"
    assert format_half_up(4.2, 2) == "4.20"
    assert format_half_up(1234567.5, 0, thousands=True) == "1,234,568"
    assert format_half_up(float("nan")) == "nan"


def test_round_frame_rounds_only_float_columns():
    frame = pd.DataFrame({"rate": [3.685, 4.2], "count": [1, 2], "name": ["a", "b"]})
    result = round_frame(frame, 2)
    assert list(result["rate"]) == [3.69, 4.2]
    assert list(result["count"]) == [1, 2]
    assert list(result["name"]) == ["a", "b"]
    assert frame["rate"].iloc[0] == 3.685  # the input table is not changed


def test_round_frame_keeps_missing_values():
    frame = pd.DataFrame({"x": [1.005, float("nan")]})
    result = round_frame(frame, 2)
    assert result["x"].iloc[0] == 1.01
    assert math.isnan(result["x"].iloc[1])


def test_house_median_case():
    # The step 3.35 case: the median of the two middle values 3.64 and 3.73 is a tie.
    median = pd.Series([3.64, 3.73]).median()
    assert format_half_up(median, 2) == "3.69"
    assert round_frame(pd.DataFrame({"m": [median]}), 2)["m"].iloc[0] == 3.69
