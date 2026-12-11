import numpy as np

from growth_utils import bootstrap_median_ratios, percentile_interval


def test_same_values_give_ratio_of_one():
    rng = np.random.default_rng(42)
    draws = bootstrap_median_ratios([5.0] * 30, [5.0] * 30, 200, rng)
    assert (draws == 1.0).all()


def test_doubled_prices_give_interval_around_two():
    rng = np.random.default_rng(42)
    base = np.arange(100.0, 200.0)
    draws = bootstrap_median_ratios(base * 2, base, 500, rng)
    low, high = percentile_interval(draws)
    assert low < 2.0 < high
    assert low > 1.5 and high < 2.5


def test_same_seed_gives_same_draws():
    base = np.arange(1.0, 50.0)
    first = bootstrap_median_ratios(base * 3, base, 100, np.random.default_rng(42))
    second = bootstrap_median_ratios(base * 3, base, 100, np.random.default_rng(42))
    assert (first == second).all()


def test_interval_uses_percentiles():
    low, high = percentile_interval(np.arange(0.0, 101.0))
    assert np.isclose(low, 2.5)
    assert np.isclose(high, 97.5)
