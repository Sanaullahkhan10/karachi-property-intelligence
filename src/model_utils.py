# Helpers that turn the feature table into model input and build the models.

import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor

SEED = 42
MIN_SKLEARN = (1, 4)  # random forests accept missing values from this version
CATEGORY_COLUMNS = ["type_group"]


def check_sklearn_version():
    # Random forests need scikit-learn 1.4 or newer to accept missing values.
    parts = sklearn.__version__.split(".")
    version = (int(parts[0]), int(parts[1]))
    if version < MIN_SKLEARN:
        raise RuntimeError("scikit-learn 1.4 or newer is needed, found " + sklearn.__version__)


def build_matrix(frame, feature_names):
    # Numeric model input. True/false columns become 0/1, missing values stay missing,
    # and each category column becomes one 0/1 column per value.
    columns = {}
    for name in feature_names:
        if name in CATEGORY_COLUMNS:
            continue
        values = frame[name]
        if values.dtype == bool:
            values = values.astype(int)
        if not pd.api.types.is_numeric_dtype(values):
            raise ValueError("feature is not numeric: " + name)
        columns[name] = values.astype(float)
    matrix = pd.DataFrame(columns, index=frame.index)
    for name in feature_names:
        if name in CATEGORY_COLUMNS:
            dummies = pd.get_dummies(frame[name], prefix=name, dtype=float)
            matrix = pd.concat([matrix, dummies], axis=1)
    return matrix


def make_models():
    # Fresh untrained models. The settings are fixed (no tuning yet) so the comparison is fair.
    return {
        "hist_gradient_boosting": HistGradientBoostingRegressor(
            max_iter=300,
            learning_rate=0.06,
            max_leaf_nodes=31,
            min_samples_leaf=20,
            l2_regularization=1.0,
            early_stopping=False,
            random_state=SEED,
        ),
        "random_forest": RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=3,
            max_features=0.5,
            n_jobs=-1,
            random_state=SEED,
        ),
    }
