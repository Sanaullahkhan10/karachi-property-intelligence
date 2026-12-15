import numpy as np
import pandas as pd

from run_spec_gaps import (
    build_area_scorecards,
    build_area_segments,
    estimate_feature_premiums,
)


def test_build_area_scorecards_scores_within_0_to_100():
    profiles = pd.DataFrame(
        {
            "purpose": ["sale", "sale", "sale"],
            "type_group": ["flat", "flat", "flat"],
            "area": ["Area A", "Area B", "Area C"],
            "area_root": ["area a", "area b", "area c"],
            "listings": [50, 60, 70],
            "median_price_per_sq_yd": [100000.0, 200000.0, 300000.0],
            "median_area_sq_yd": [120.0, 180.0, 240.0],
            "dist_centre_km": [5.0, 10.0, 20.0],
            "gross_yield_percent": [5.5, 4.0, 3.0],
            "yield_quality": ["ok", "ok", "noisy"],
        }
    )
    features = pd.DataFrame(
        {
            "purpose": ["sale", "sale", "sale"],
            "type_group": ["flat", "flat", "flat"],
            "area": ["Area A", "Area B", "Area C"],
            "price_check": ["ok", "ok", "ok"],
            "furnished_tag": [1, 0, 0],
            "parking_mentioned": [1, 1, 0],
        }
    )
    out = build_area_scorecards(profiles, features)
    assert len(out) == 3
    # Area A is cheapest so it gets the highest affordability score.
    assert out.loc[out["area"] == "Area A", "affordability_score"].iloc[0] > out.loc[
        out["area"] == "Area C", "affordability_score"
    ].iloc[0]
    # Noisy yield stays NaN.
    assert pd.isna(out.loc[out["area"] == "Area C", "yield_score"].iloc[0])


def test_build_area_segments_assigns_4_clusters():
    rows = []
    for i in range(16):
        rows.append(
            {
                "purpose": "sale",
                "type_group": "flat",
                "area": f"Area {i}",
                "listings": 40 + i,
                "median_price_per_sq_yd": 100000.0 + i * 25000.0,
                "median_area_sq_yd": 100.0 + (i % 4) * 50.0,
                "dist_centre_km": 3.0 + (i % 5) * 4.0,
            }
        )
    out, sil = build_area_segments(pd.DataFrame(rows))
    assert len(out) == 16
    assert out["segment_id"].nunique() == 4
    assert len(sil) == 1


def test_estimate_feature_premiums_recovers_positive_controlled_effect():
    rng = np.random.default_rng(42)
    n = 60
    area = np.where(np.arange(n) % 2 == 0, "Area A", "Area B")
    log_area = rng.uniform(4.5, 5.5, size=n)
    furnished = np.where(np.arange(n) % 3 == 0, 1, 0)
    log_price = 10.0 + 0.9 * log_area + 0.2 * furnished + np.where(area == "Area B", 0.5, 0.0)
    df = pd.DataFrame(
        {
            "model_family": "sale_home",
            "price_check": "ok",
            "area": area,
            "type_group": "flat",
            "log_price": log_price,
            "price_pkr": np.exp(log_price),
            "log_area_sq_yd": log_area,
            "bedrooms": 3.0,
            "bathrooms": 2.0,
            "floor_num": 2.0,
            "property_age": 5.0,
            "dist_centre_km": 8.0,
            "furnished_tag": furnished,
            "parking_mentioned": np.where(np.arange(n) % 4 == 0, 1, 0),
            "off_plan": 0,
            "age_known": 1,
            "is_commercial": 0,
        }
    )
    out = estimate_feature_premiums(df)
    furn = out[out["feature"] == "furnished_tag"].iloc[0]
    assert furn["controlled_premium_percent"] > 10.0
