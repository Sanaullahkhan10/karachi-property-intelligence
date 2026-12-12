import pandas as pd
import pytest

from cv_utils import assign_folds, error_metrics


def make_frame():
    # Made-up listings: two families, ten areas per family, six rows per area.
    rows = []
    for family in ["sale_home", "rent_home"]:
        for area_number in range(10):
            for _ in range(6):
                rows.append({"model_family": family, "area": "area " + str(area_number)})
    return pd.DataFrame(rows)


def test_every_row_gets_a_fold_in_both_schemes():
    seen, unseen = assign_folds(make_frame())
    assert set(seen) == {0, 1, 2, 3, 4}
    assert set(unseen) == {0, 1, 2, 3, 4}


def test_unseen_scheme_keeps_each_area_in_one_fold():
    frame = make_frame()
    _, unseen = assign_folds(frame)
    frame["unseen_fold"] = unseen
    folds_per_area = frame.groupby(["model_family", "area"])["unseen_fold"].nunique()
    assert folds_per_area.max() == 1


def test_seen_scheme_mixes_areas_across_folds():
    frame = make_frame()
    seen, _ = assign_folds(frame)
    frame["seen_fold"] = seen
    folds_per_area = frame.groupby(["model_family", "area"])["seen_fold"].nunique()
    assert folds_per_area.max() > 1


def test_folds_are_the_same_every_time():
    first = assign_folds(make_frame())
    second = assign_folds(make_frame())
    assert list(first[0]) == list(second[0])
    assert list(first[1]) == list(second[1])


def test_error_metrics_on_simple_numbers():
    metrics = error_metrics([100, 200], [110, 180])
    assert metrics["rows"] == 2
    assert metrics["mae_pkr"] == pytest.approx(15)
    assert metrics["mape_percent"] == pytest.approx(10)
    assert metrics["median_ape_percent"] == pytest.approx(10)
    assert metrics["within_20_percent"] == pytest.approx(100)


def test_error_metrics_with_no_rows_returns_none():
    assert error_metrics([], []) is None
