"""Tests for the series and column rounding helpers (made-up numbers only)."""

import pandas as pd
import pytest

from format_utils import round_columns, round_series


def test_round_series_keeps_index_and_name():
    series = pd.Series([3.685, 4.2], index=["a", "b"], name="ratio")
    result = round_series(series, 2)
    assert list(result) == [3.69, 4.2]
    assert list(result.index) == ["a", "b"]
    assert result.name == "ratio"


def test_round_series_from_groupby_median():
    table = pd.DataFrame({"purpose": ["sale", "sale", "rent"], "ratio": [3.0, 4.0, 2.0]})
    medians = table.groupby("purpose")["ratio"].median()
    assert round_series(medians, 0).to_dict() == {"rent": 2.0, "sale": 4.0}


def test_round_series_leaves_integers_and_text():
    assert list(round_series(pd.Series([1, 2]), 2)) == [1, 2]
    assert list(round_series(pd.Series(["a", "b"]), 2)) == ["a", "b"]


def test_round_series_does_not_change_the_input():
    series = pd.Series([3.685])
    round_series(series, 2)
    assert series.iloc[0] == 3.685


def test_round_columns_uses_own_digits_per_column():
    frame = pd.DataFrame({"a": [1234.5, 2.5], "b": [3.685, 4.25], "c": [3.685, 1.0]})
    result = round_columns(frame, {"a": 0, "b": 1})
    assert list(result["a"]) == [1235.0, 3.0]
    assert list(result["b"]) == [3.7, 4.3]
    assert list(result["c"]) == [3.685, 1.0]  # not listed, so not changed
    assert frame["a"].iloc[0] == 1234.5  # the input is not changed


def test_round_columns_missing_column_raises():
    frame = pd.DataFrame({"a": [1.5]})
    with pytest.raises(KeyError):
        round_columns(frame, {"missing": 0})
