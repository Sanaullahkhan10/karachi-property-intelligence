"""Tests for the 2018-19 helpers. All texts and numbers are made up."""
import pandas as pd

from cleaning_2019_utils import (
    TYPE_GROUP,
    area_to_sq_yd,
    count_status,
    outside_box,
    parse_date_column,
)


def test_area_to_sq_yd_converts_marla_and_kanal():
    sizes = pd.Series([8.0, 1.0, 2.0])
    units = pd.Series(["Marla", "Kanal", "Marla"])
    assert area_to_sq_yd(sizes, units).tolist() == [200.0, 500.0, 50.0]


def test_area_to_sq_yd_gives_missing_for_bad_rows():
    sizes = pd.Series([0.0, -3.0, 5.0])
    units = pd.Series(["Marla", "Marla", "Acre"])
    assert area_to_sq_yd(sizes, units).isna().all()


def test_count_status_labels():
    counts = pd.Series([0, 1, 10, 11, 3])
    expected = ["zero_or_less", "ok", "ok", "above_10", "ok"]
    assert count_status(counts).tolist() == expected


def test_parse_date_column_picks_the_format_that_fits_every_row():
    texts = pd.Series(["7-18-2019", "8-7-2018"])
    dates, date_format = parse_date_column(texts, ["%Y-%m-%d", "%d-%m-%Y", "%m-%d-%Y"])
    assert date_format == "%m-%d-%Y"
    assert dates.iloc[0] == pd.Timestamp("2019-07-18")


def test_parse_date_column_returns_none_when_nothing_fits():
    dates, date_format = parse_date_column(pd.Series(["not a date"]), ["%Y-%m-%d"])
    assert date_format is None
    assert dates.isna().all()


def test_outside_box_flags_far_and_missing_points():
    latitudes = pd.Series([24.9, 30.0, None])
    longitudes = pd.Series([67.0, 67.0, 67.0])
    result = outside_box(latitudes, longitudes, (24.5, 25.5, 66.5, 67.8))
    assert result.tolist() == [False, True, True]


def test_type_group_keeps_penthouse_and_room_unmapped():
    assert TYPE_GROUP["Lower Portion"] == "portion"
    assert "Penthouse" not in TYPE_GROUP
    assert "Room" not in TYPE_GROUP
