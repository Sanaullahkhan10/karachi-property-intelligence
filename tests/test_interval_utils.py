"""Tests for interval_utils (made-up numbers only)."""

import numpy as np

from interval_utils import (
    ALL_GROUPS,
    apply_factors,
    coverage_percent,
    cross_fold_factors,
    error_quantiles,
    group_factors,
    log_errors,
    median_width_percent,
)


def test_log_errors():
    result = log_errors([100.0, 200.0], [100.0, 100.0])
    assert abs(result[0]) < 1e-12
    assert abs(result[1] - np.log(2)) < 1e-12


def test_error_quantiles_give_a_central_interval():
    errors = np.linspace(-1.0, 1.0, 101)
    low, high = error_quantiles(errors, 0.8)
    assert abs(low + 0.8) < 1e-9
    assert abs(high - 0.8) < 1e-9


def test_group_factors_leave_small_groups_out():
    errors = np.concatenate([np.zeros(150), np.ones(5)])
    groups = ["big"] * 150 + ["small"] * 5
    factors = group_factors(errors, groups, 0.8, min_rows=100)
    assert set(factors) == {ALL_GROUPS, "big"}
    assert factors["big"][2] == 150
    assert factors[ALL_GROUPS][2] == 155


def test_apply_factors_and_coverage():
    lower, upper = apply_factors([100.0, 200.0], np.log(0.5), np.log(2.0))
    assert np.allclose(lower, [50.0, 100.0])
    assert np.allclose(upper, [200.0, 400.0])
    assert coverage_percent([60.0, 500.0], lower, upper) == 50.0
    assert np.isnan(coverage_percent([], lower[:0], upper[:0]))


def test_median_width_percent():
    width = median_width_percent([100.0, 100.0], np.array([50.0, 80.0]), np.array([150.0, 120.0]))
    assert abs(width - 70.0) < 1e-9


def test_factors_never_use_the_own_fold():
    folds = np.arange(100) % 5
    errors = np.where(folds == 0, 5.0, 0.0)
    groups = np.full(100, "all", dtype=object)
    low, high = cross_fold_factors(errors, groups, folds, 0.8)
    # Fold 0 rows see only zero errors from the other folds
    assert np.all(low[folds == 0] == 0.0)
    assert np.all(high[folds == 0] == 0.0)
    # Other folds see the big errors of fold 0 in their calibration
    assert np.all(high[folds == 1] > 0.0)


def test_coverage_on_clean_data_is_close_to_the_level():
    rng = np.random.default_rng(42)
    n = 3000
    errors = rng.normal(0.0, 0.2, n)
    predicted = np.full(n, 100.0)
    actual = predicted * np.exp(errors)
    folds = np.arange(n) % 5
    groups = np.full(n, "all", dtype=object)
    low, high = cross_fold_factors(errors, groups, folds, 0.8)
    lower, upper = apply_factors(predicted, low, high)
    assert 77.0 <= coverage_percent(actual, lower, upper) <= 83.0


def test_group_factors_keep_each_group_on_target():
    rng = np.random.default_rng(42)
    n = 1500
    errors = np.concatenate([rng.normal(0.0, 0.1, n), rng.normal(0.0, 0.4, n)])
    groups = np.array(["calm"] * n + ["wild"] * n, dtype=object)
    folds = np.arange(2 * n) % 5
    predicted = np.full(2 * n, 100.0)
    actual = predicted * np.exp(errors)
    one_group = np.full(2 * n, "all", dtype=object)
    # One width for everyone: too wide for the calm group, too narrow for the wild group
    low, high = cross_fold_factors(errors, one_group, folds, 0.8)
    lower, upper = apply_factors(predicted, low, high)
    calm = groups == "calm"
    wild = groups == "wild"
    assert coverage_percent(actual[calm], lower[calm], upper[calm]) > 90.0
    assert coverage_percent(actual[wild], lower[wild], upper[wild]) < 70.0
    # One width per group: both groups are close to the level
    low, high = cross_fold_factors(errors, groups, folds, 0.8)
    lower, upper = apply_factors(predicted, low, high)
    assert 75.0 <= coverage_percent(actual[calm], lower[calm], upper[calm]) <= 85.0
    assert 75.0 <= coverage_percent(actual[wild], lower[wild], upper[wild]) <= 85.0


def test_small_group_uses_the_factors_of_all_rows():
    rng = np.random.default_rng(42)
    errors = rng.normal(0.0, 0.3, 500)
    groups = np.array(["big"] * 495 + ["tiny"] * 5, dtype=object)
    folds = np.arange(500) % 5
    low, high = cross_fold_factors(errors, groups, folds, 0.8, min_rows=100)
    tiny_row = int(np.where((groups == "tiny") & (folds == 0))[0][0])
    expected = error_quantiles(errors[folds != 0], 0.8)
    assert abs(low[tiny_row] - expected[0]) < 1e-12
    assert abs(high[tiny_row] - expected[1]) < 1e-12
