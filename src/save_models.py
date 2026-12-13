"""Step 5.10: fit the final forest of each family on all rows and save it for the app.

The settings and the model input are the same as in src/run_models.py and src/run_shap.py
(random forest, log price target, seed 42). The forests are saved with joblib and compressed.
models/model_manifest.json lists what the app needs to rebuild the model input (column names
and order, category values) plus versions, sizes and SHA-256 hashes. It holds no listing data.
A saved forest is loaded again and must give the same predictions as the fitted one. A gap
of up to MAX_PREDICTION_GAP is allowed; the script prints the gap it measured.
"""

import json
import platform
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

import run_models
from format_utils import format_half_up
from model_store import category_values, file_sha256, max_gap
from model_utils import CATEGORY_COLUMNS, SEED
from pooled_utils import median_ape

FAMILIES = ["sale_home", "rent_home", "sale_plot"]
MODEL_DIR = Path("models")
MANIFEST_FILE = MODEL_DIR / "model_manifest.json"
SIZE_TEST_DIR = Path(".notes") / "model_size_test"
REPORT_FILE = ".notes/model_save_report.txt"
FINAL_COMPRESS = ("xz", 3)
COMPARE_COMPRESS = ("zlib", 6)  # only to compare file sizes, saved under .notes
CHECK_ROWS = 200
MAX_PREDICTION_GAP = 1e-9  # on the log price scale; real changes are far larger
MAX_SANITY_APE = 30.0  # in sample median error; a sanity check only, not an accuracy number


def megabytes(path):
    return Path(path).stat().st_size / 1_000_000


def save_family(frame, config, family):
    """Fit, save and re-check the forest of one family. Returns a manifest entry and a text line."""
    started = time.time()
    part = frame[frame["model_family"] == family].reset_index(drop=True)
    names = config["features"][family]
    matrix = run_models.build_matrix(part, names)

    model = run_models.make_models()["random_forest"]
    model.fit(matrix, part["log_price"])

    # Sanity: the forest has seen these rows, so this only catches a broken fit (not accuracy).
    in_sample = median_ape(part["price_pkr"], np.exp(model.predict(matrix)))
    if in_sample > MAX_SANITY_APE:
        raise ValueError(family + ": in sample error is too high, the fit looks broken")

    path = MODEL_DIR / (family + "_forest.joblib")
    joblib.dump(model, path, compress=FINAL_COMPRESS)
    compare_path = SIZE_TEST_DIR / (family + "_zlib6.joblib")
    joblib.dump(model, compare_path, compress=COMPARE_COMPRESS)

    # Load the saved file again: same columns and exactly the same predictions
    load_started = time.time()
    loaded = joblib.load(path)
    load_seconds = time.time() - load_started
    if list(loaded.feature_names_in_) != list(matrix.columns):
        raise ValueError(family + ": the saved forest has different input columns")
    check = matrix.iloc[:CHECK_ROWS]
    fitted_first = model.predict(check)
    saved_gap = max_gap(fitted_first, loaded.predict(check))
    repeat_gap = max_gap(fitted_first, model.predict(check))  # the fitted model against itself
    if saved_gap > MAX_PREDICTION_GAP:
        raise ValueError(
            family + ": the saved forest gives different predictions (max gap "
            + format(saved_gap, ".1e") + ", the fitted model against itself "
            + format(repeat_gap, ".1e") + ")"
        )

    entry = {
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": file_sha256(path),
        "compression": FINAL_COMPRESS[0] + " level " + str(FINAL_COMPRESS[1]),
        "fit_rows": len(part),
        "n_trees": int(model.n_estimators),
        "target": config["target"] + " (the price in PKR is exp of the forest output)",
        "feature_names": names,
        "matrix_columns": list(matrix.columns),
        "category_values": category_values(part, CATEGORY_COLUMNS, names),
    }
    line = (
        family + " | rows " + format_half_up(len(part), 0, thousands=True)
        + " | input columns " + str(matrix.shape[1])
        + " | xz " + format_half_up(megabytes(path), 1) + " MB"
        + " | zlib6 " + format_half_up(megabytes(compare_path), 1) + " MB"
        + " | load " + format_half_up(load_seconds, 1) + " s"
        + " | max gap saved vs fitted " + format(saved_gap, ".1e")
        + " (fitted vs itself " + format(repeat_gap, ".1e") + ")"
        + " | in sample median APE " + format_half_up(in_sample, 1) + " (sanity only)"
        + " | " + str(round(time.time() - started)) + " s total"
    )
    return entry, line


def main():
    run_models.check_sklearn_version()
    frame, config, _ = run_models.load_inputs()
    MODEL_DIR.mkdir(exist_ok=True)
    SIZE_TEST_DIR.mkdir(parents=True, exist_ok=True)

    entries = {}
    lines = ["=== FINAL FORESTS (fitted on all rows, seed " + str(SEED) + ") ==="]
    for family in FAMILIES:
        entries[family], line = save_family(frame, config, family)
        lines.append(line)
        print(line)

    manifest = {
        "note": "No listing data. Rebuild the input with the matrix_columns of the family.",
        "versions": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "random_state": SEED,
        "centre_latitude": config["centre_latitude"],
        "centre_longitude": config["centre_longitude"],
        "families": entries,
    }
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    biggest = max(megabytes(MODEL_DIR / entry["file"]) for entry in entries.values())
    total = sum(megabytes(MODEL_DIR / entry["file"]) for entry in entries.values())
    lines.append(
        "total " + format_half_up(total, 1) + " MB | largest file "
        + format_half_up(biggest, 1) + " MB (GitHub warns above 50 MB and blocks above 100 MB)"
    )
    lines.append("saved: " + str(MANIFEST_FILE) + " and models/*_forest.joblib (git ignored)")
    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[-2])
    print(lines[-1])


if __name__ == "__main__":
    main()