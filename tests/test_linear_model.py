import numpy as np
import pandas as pd

from run_linear_model import make_linear_pipeline, predict_linear_oof


def test_linear_pipeline_handles_missing_values():
    matrix = pd.DataFrame(
        {
            "log_area_sq_yd": [5.0, 5.5, 6.0, 6.2, 5.2, 5.8],
            "bedrooms": [2.0, np.nan, 3.0, 4.0, np.nan, 3.0],
        }
    )
    target = np.log([10_000_000, 15_000_000, 22_000_000, 30_000_000, 12_000_000, 20_000_000])
    pipe = make_linear_pipeline()
    pipe.fit(matrix, target)
    preds = pipe.predict(matrix)
    assert len(preds) == 6
    assert np.isfinite(preds).all()


def test_predict_linear_oof_returns_positive_finite_predictions():
    part = pd.DataFrame(
        {
            "log_price": np.log([1e7, 1.2e7, 1.5e7, 2e7, 2.5e7, 3e7]),
            "seen_fold": [0, 0, 1, 1, 2, 2],
        }
    )
    matrix = pd.DataFrame(
        {
            "log_area_sq_yd": [4.5, 4.7, 5.0, 5.3, 5.6, 5.9],
            "bedrooms": [2.0, 2.0, np.nan, 3.0, 4.0, 4.0],
        }
    )
    preds = predict_linear_oof(part, matrix, "seen_fold")
    assert len(preds) == 6
    assert np.isfinite(preds).all()
    assert (preds > 0).all()
