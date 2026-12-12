"""Helpers for the nested tuning of the boosting model (step 5.4).

Tuning is nested so that the test score stays honest. For every outer training set the
settings are chosen with inner folds that only use this training set. The outer test fold
is used once, after the choice. The functions here use plain arrays and no files, so they
are easy to test.
"""

import itertools

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold, KFold

SEED = 42
INNER_SPLITS = 3
N_CANDIDATES = 10   # the default setting plus 9 settings drawn from the grid
MAX_ITER = 300      # same number of trees as the untuned model

# The settings of the untuned model in src/model_utils.py
DEFAULT_PARAMS = {
    "learning_rate": 0.06,
    "max_leaf_nodes": 31,
    "min_samples_leaf": 20,
    "l2_regularization": 1.0,
}

# The grid the candidates are drawn from (81 points, the default is one of them)
GRID = {
    "learning_rate": [0.03, 0.06, 0.1],
    "max_leaf_nodes": [15, 31, 63],
    "min_samples_leaf": [10, 20, 40],
    "l2_regularization": [0.0, 1.0, 5.0],
}

# Row groups used to report errors
SUBSETS = ["checked", "checked_no_repeats", "not_checked"]


def make_candidates(grid=GRID, count=N_CANDIDATES, default=DEFAULT_PARAMS, seed=SEED):
    """Return the default setting first, then a fixed random sample of the other grid points."""
    names = list(grid)
    points = [
        dict(zip(names, values))
        for values in itertools.product(*(grid[name] for name in names))
    ]
    others = [point for point in points if point != default]
    if count - 1 > len(others):
        raise ValueError("the grid has too few settings for " + str(count) + " candidates")
    chosen = np.random.default_rng(seed).choice(len(others), size=count - 1, replace=False)
    return [dict(default), *[others[int(index)] for index in chosen]]


def describe_settings(settings):
    """Short text for a setting, for reports."""
    return (
        "lr " + str(settings["learning_rate"])
        + ", leaves " + str(settings["max_leaf_nodes"])
        + ", min leaf " + str(settings["min_samples_leaf"])
        + ", l2 " + str(settings["l2_regularization"])
    )


def make_booster(params, max_iter=MAX_ITER):
    """Boosting model with a fixed number of trees (no early stopping) and the given settings."""
    return HistGradientBoostingRegressor(
        max_iter=max_iter,
        early_stopping=False,
        random_state=SEED,
        **params,
    )


def error_summary(actual, predicted):
    """Error numbers on the price scale. APE is the absolute error divided by the real price."""
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if len(actual) == 0:
        return {
            "rows": 0,
            "mae_pkr": np.nan,
            "mape_percent": np.nan,
            "median_ape_percent": np.nan,
            "within_20_percent": np.nan,
        }
    error = np.abs(predicted - actual)
    ape = error / actual
    return {
        "rows": len(actual),
        "mae_pkr": float(np.mean(error)),
        "mape_percent": float(np.mean(ape) * 100),
        "median_ape_percent": float(np.median(ape) * 100),
        "within_20_percent": float(np.mean(ape <= 0.2) * 100),
    }


def subset_mask(data, subset):
    """True for the rows of a subset: checked, checked without repeated keys, or not checked."""
    if subset == "checked":
        return data["price_check"] == "ok"
    if subset == "checked_no_repeats":
        return (data["price_check"] == "ok") & (data["dup_key_repeat"] == 0)
    if subset == "not_checked":
        return data["price_check"] == "not_checked"
    raise ValueError("unknown subset: " + str(subset))


def inner_splits(scheme, groups, n_rows, n_splits=INNER_SPLITS, seed=SEED):
    """Return a list of (train positions, validation positions) inside one training set.

    seen: random folds. unseen: whole groups (areas) are held out, like in the outer folds.
    """
    positions = np.arange(n_rows)
    if scheme == "seen":
        splitter = KFold(n_splits=n_splits, shuffle=True, random_state=seed)
        return list(splitter.split(positions))
    if scheme == "unseen":
        splitter = GroupKFold(n_splits=n_splits)
        return list(splitter.split(positions, groups=groups))
    raise ValueError("unknown scheme: " + str(scheme))


def pick_best(scores):
    """Index of the lowest score. Ties go to the first one, missing scores are skipped."""
    best = None
    for index, score in enumerate(scores):
        if np.isnan(score):
            continue
        if best is None or score < scores[best]:
            best = index
    if best is None:
        raise ValueError("no setting has a score")
    return best


def fill_empty_columns(features):
    """Set columns that have no value at all in these training rows to 0.

    The boosting model stops with an error on a completely missing column. This can happen for a
    rare feature inside a small inner split. A constant column is never used for a split, so
    this gives the same model as leaving the column out.
    """
    empty = np.isnan(features).all(axis=0)
    if not empty.any():
        return features
    filled = features.copy()
    filled[:, empty] = 0.0
    return filled


def score_candidate(params, train, splits, max_iter=MAX_ITER):
    """Median APE (percent) of one setting on out-of-fold predictions inside the training set.

    All rows are used for fitting, but only rows with a checked price count in the score.
    """
    predicted = np.full(len(train["price"]), np.nan)
    for train_positions, valid_positions in splits:
        model = make_booster(params, max_iter)
        features = fill_empty_columns(train["features"][train_positions])
        model.fit(features, train["log_price"][train_positions])
        predicted[valid_positions] = np.exp(model.predict(train["features"][valid_positions]))
    use = train["checked"] & ~np.isnan(predicted)
    return error_summary(train["price"][use], predicted[use])["median_ape_percent"]


def tune_and_predict(train, test_features, scheme, candidates, max_iter=MAX_ITER):
    """Choose a setting inside the training rows, refit on all of them, predict the test rows.

    train is a dict of arrays: features, log_price, price, checked (True for a checked price)
    and groups. Returns the predicted prices, the index of the chosen setting and all scores.
    """
    splits = inner_splits(scheme, train["groups"], len(train["price"]))
    scores = [score_candidate(params, train, splits, max_iter) for params in candidates]
    best = pick_best(scores)
    model = make_booster(candidates[best], max_iter)
    model.fit(fill_empty_columns(train["features"]), train["log_price"])
    return np.exp(model.predict(test_features)), best, scores