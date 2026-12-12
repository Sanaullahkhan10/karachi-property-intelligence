# Cross validation helpers shared by all models: fixed folds and error numbers.

import numpy as np
from sklearn.model_selection import GroupKFold, KFold

N_SPLITS = 5
SEED = 42


def assign_folds(frame, n_splits=N_SPLITS, seed=SEED):
    # Give every row a fold number for two schemes, separately inside each model family.
    # seen_fold: a random split, so most test areas also appear in the training rows.
    # unseen_fold: whole areas are held out, so the test areas are new to the model.
    seen_fold = np.full(len(frame), -1)
    unseen_fold = np.full(len(frame), -1)
    families = frame["model_family"].to_numpy()

    for family in sorted(set(families)):
        positions = np.where(families == family)[0]
        part = frame.iloc[positions]

        random_split = KFold(n_splits=n_splits, shuffle=True, random_state=seed)
        for fold_number, (_, test_index) in enumerate(random_split.split(part)):
            seen_fold[positions[test_index]] = fold_number

        area_split = GroupKFold(n_splits=n_splits)
        groups = part["area"].astype(str).to_numpy()
        for fold_number, (_, test_index) in enumerate(area_split.split(part, groups=groups)):
            unseen_fold[positions[test_index]] = fold_number

    return seen_fold, unseen_fold


def error_metrics(actual, predicted):
    # Error numbers on the price scale (PKR). Returns None if there are no rows.
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    if len(actual) == 0:
        return None
    errors = np.abs(predicted - actual)
    percent_errors = errors / actual * 100
    return {
        "rows": len(actual),
        "mae_pkr": float(np.mean(errors)),
        "mape_percent": float(np.mean(percent_errors)),
        "median_ape_percent": float(np.median(percent_errors)),
        "within_20_percent": float(np.mean(percent_errors <= 20) * 100),
    }
