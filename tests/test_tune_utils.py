"""Tests for the nested tuning helpers (made-up data, no real listings)."""

import numpy as np
import pandas as pd
import pytest

from tune_utils import (
    DEFAULT_PARAMS,
    GRID,
    N_CANDIDATES,
    describe_settings,
    error_summary,
    fill_empty_columns,
    inner_splits,
    make_candidates,
    pick_best,
    subset_mask,
    tune_and_predict,
)


def make_toy_data(rows=240):
    # Made-up log prices that depend on two features and on one of 6 areas.
    generator = np.random.default_rng(0)
    features = generator.normal(size=(rows, 2))
    areas = np.arange(rows) % 6
    log_price = 12 + 0.5 * features[:, 0] - 0.3 * features[:, 1] + 0.1 * areas
    log_price = log_price + generator.normal(scale=0.05, size=rows)
    return features, log_price, areas


def make_train(features, log_price, areas, positions):
    # The training dict that tune_and_predict expects.
    return {
        "features": features[positions],
        "log_price": log_price[positions],
        "price": np.exp(log_price[positions]),
        "checked": np.ones(len(positions), dtype=bool),
        "groups": areas[positions],
    }


def test_make_candidates_default_first_and_fixed():
    candidates = make_candidates()
    assert len(candidates) == N_CANDIDATES
    assert candidates[0] == DEFAULT_PARAMS
    assert make_candidates() == candidates
    unique = {tuple(sorted(item.items())) for item in candidates}
    assert len(unique) == N_CANDIDATES
    for item in candidates:
        for name, value in item.items():
            assert value in GRID[name]


def test_make_candidates_rejects_too_large_count():
    with pytest.raises(ValueError, match="too few"):
        make_candidates(count=1000)


def test_error_summary_known_numbers():
    result = error_summary([100.0, 200.0], [110.0, 150.0])
    assert result["rows"] == 2
    assert result["mae_pkr"] == pytest.approx(30.0)
    assert result["mape_percent"] == pytest.approx(17.5)
    assert result["median_ape_percent"] == pytest.approx(17.5)
    assert result["within_20_percent"] == pytest.approx(50.0)


def test_error_summary_empty_input_gives_nan():
    result = error_summary([], [])
    assert result["rows"] == 0
    assert np.isnan(result["median_ape_percent"])


def test_inner_splits_seen_use_every_row_once_for_validation():
    splits = inner_splits("seen", None, 30)
    assert len(splits) == 3
    validated = np.concatenate([valid for _train, valid in splits])
    assert sorted(validated) == list(range(30))
    for train, valid in splits:
        assert not set(train) & set(valid)


def test_inner_splits_unseen_never_share_an_area():
    areas = np.arange(60) % 6
    splits = inner_splits("unseen", areas, 60)
    assert len(splits) == 3
    for train, valid in splits:
        assert not set(areas[train]) & set(areas[valid])


def test_inner_splits_rejects_unknown_scheme():
    with pytest.raises(ValueError, match="unknown scheme"):
        inner_splits("other", None, 30)


def test_pick_best_takes_lowest_score_and_first_of_ties():
    assert pick_best([3.0, 2.0, 2.0, float("nan")]) == 1
    assert pick_best([float("nan"), 5.0]) == 1


def test_pick_best_rejects_all_missing():
    with pytest.raises(ValueError, match="no setting"):
        pick_best([float("nan")])


def test_subset_mask_splits_rows():
    data = pd.DataFrame({
        "price_check": ["ok", "ok", "not_checked", "ok"],
        "dup_key_repeat": [0, 1, 0, 0],
    })
    assert list(subset_mask(data, "checked")) == [True, True, False, True]
    assert list(subset_mask(data, "checked_no_repeats")) == [True, False, False, True]
    assert list(subset_mask(data, "not_checked")) == [False, False, True, False]


def test_subset_mask_rejects_unknown_subset():
    data = pd.DataFrame({"price_check": ["ok"], "dup_key_repeat": [0]})
    with pytest.raises(ValueError, match="unknown subset"):
        subset_mask(data, "all")


def test_describe_settings_is_short_text():
    settings = {
        "learning_rate": 0.03,
        "max_leaf_nodes": 15,
        "min_samples_leaf": 40,
        "l2_regularization": 5.0,
    }
    assert describe_settings(settings) == "lr 0.03, leaves 15, min leaf 40, l2 5.0"


def test_tune_and_predict_returns_a_valid_choice():
    features, log_price, areas = make_toy_data()
    train_positions = np.flatnonzero(areas != 0)
    test_positions = np.flatnonzero(areas == 0)
    train = make_train(features, log_price, areas, train_positions)
    candidates = make_candidates(count=3)
    predicted, best, scores = tune_and_predict(
        train, features[test_positions], "unseen", candidates, max_iter=40)
    assert len(predicted) == len(test_positions)
    assert np.all(np.isfinite(predicted))
    assert len(scores) == 3
    assert best == int(np.argmin(scores))
    again, best_again, _scores = tune_and_predict(
        train, features[test_positions], "unseen", candidates, max_iter=40)
    assert best_again == best
    assert np.allclose(again, predicted)


def test_fill_empty_columns_changes_only_empty_columns():
    features = np.array([[1.0, np.nan, np.nan], [2.0, np.nan, 5.0]])
    filled = fill_empty_columns(features)
    assert np.array_equal(filled[:, 1], [0.0, 0.0])
    assert np.array_equal(filled[:, [0, 2]], features[:, [0, 2]], equal_nan=True)
    assert np.isnan(features[:, 1]).all()


def test_tune_and_predict_with_a_column_missing_in_an_inner_split():
    # Only area 1 has a value, so the column is empty when area 1 is held out.
    features, log_price, areas = make_toy_data()
    features = np.column_stack([features, np.where(areas == 1, 1.0, np.nan)])
    train_positions = np.flatnonzero(areas != 0)
    test_positions = np.flatnonzero(areas == 0)
    train = make_train(features, log_price, areas, train_positions)
    predicted, _best, scores = tune_and_predict(
        train, features[test_positions], "unseen", make_candidates(count=2), max_iter=20)
    assert np.all(np.isfinite(predicted))
    assert np.all(np.isfinite(scores))


def test_tune_and_predict_prefers_the_better_setting():
    features, log_price, areas = make_toy_data()
    train_positions = np.flatnonzero(areas != 0)
    test_positions = np.flatnonzero(areas == 0)
    train = make_train(features, log_price, areas, train_positions)
    weak = {"learning_rate": 0.001, "max_leaf_nodes": 15,
            "min_samples_leaf": 10, "l2_regularization": 0.0}
    strong = {"learning_rate": 0.1, "max_leaf_nodes": 15,
              "min_samples_leaf": 10, "l2_regularization": 0.0}
    _predicted, best, scores = tune_and_predict(
        train, features[test_positions], "seen", [weak, strong], max_iter=60)
    assert best == 1
    assert scores[1] < scores[0]