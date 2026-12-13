import pytest

from pooled_utils import fold_wins, median_ape, verdict


def test_median_ape_uses_the_middle_error():
    # Errors of 10, 20 and 50 percent: the median is 20 percent.
    assert median_ape([100, 100, 100], [110, 80, 150]) == pytest.approx(20.0)


def test_fold_wins_counts_each_fold():
    actual = [100, 100, 100, 100]
    pooled = [120, 120, 110, 110]
    per_type = [110, 110, 120, 120]
    folds = [0, 0, 1, 1]
    # Fold 0 goes to the per type model, fold 1 to the pooled model.
    assert fold_wins(actual, pooled, per_type, folds) == (1, 1, 2)


def test_fold_wins_tie_counts_for_nobody():
    actual = [100, 100]
    same = [110, 110]
    assert fold_wins(actual, same, same, [0, 0]) == (0, 0, 1)


def test_verdict_per_type_better():
    assert verdict(20.0, 19.0, 4, 1) == "per_type_better"


def test_verdict_pooled_better():
    assert verdict(19.0, 20.0, 1, 4) == "pooled_better"


def test_verdict_small_gain_is_no_clear_difference():
    assert verdict(20.0, 19.8, 5, 0) == "no_clear_difference"


def test_verdict_gain_with_too_few_fold_wins_is_no_clear_difference():
    assert verdict(20.0, 19.0, 3, 2) == "no_clear_difference"