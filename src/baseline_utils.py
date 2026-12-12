# A simple baseline: the typical price per sq yd of similar listings in the same area.

import numpy as np

MIN_GROUP_ROWS = 5
OTHER_AREA = "Other"

# Each level is a list of columns that define similar listings. The last level is empty, which
# means all listings of the family. A group is skipped if it has too few training rows.
HOME_LEVELS = [["area_key", "type_group"], ["area_key"], ["type_group"], []]
PLOT_LEVELS = [["area_key", "is_commercial"], ["area_key"], ["is_commercial"], []]


def make_area_key(areas, qualities):
    # Small and wide areas share one bucket called Other, as decided for the model.
    keys = []
    for area, quality in zip(areas, qualities, strict=True):
        if quality == "ok":
            keys.append(area)
        else:
            keys.append(OTHER_AREA)
    return keys


def levels_for_family(family):
    # Plots have their own levels, all home families share the same ones.
    if family == "sale_plot":
        return PLOT_LEVELS
    return HOME_LEVELS


def fit_baseline(train, levels, min_rows=MIN_GROUP_ROWS):
    # For each level keep the median price per sq yd of every group with enough rows.
    tables = []
    for columns in levels:
        table = {}
        if len(columns) == 0:
            table[()] = float(train["price_per_sq_yd"].median())
        else:
            for key, group in train.groupby(columns):
                if len(group) >= min_rows:
                    group_key = key if isinstance(key, tuple) else (key,)
                    table[group_key] = float(group["price_per_sq_yd"].median())
        tables.append(table)
    return tables


def predict_price_per_sq_yd(tables, levels, frame):
    # Use the first level that has a median for the group of the row.
    predictions = []
    levels_used = []
    for record in frame.to_dict("records"):
        for level_number, columns in enumerate(levels):
            key = tuple(record[column] for column in columns)
            if key in tables[level_number]:
                predictions.append(tables[level_number][key])
                levels_used.append(level_number)
                break
    return np.array(predictions), np.array(levels_used)
