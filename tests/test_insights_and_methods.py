import ast
from pathlib import Path

import pandas as pd

from insights_utils import (
    build_model_comparison_table,
    filter_scorecards,
    load_typical_error_percent,
    summarize_segments,
)

ROOT = Path(__file__).resolve().parents[1]


def test_load_typical_error_percent_reads_unseen_checked_rf():
    df = pd.DataFrame(
        [
            {"family": "sale_home", "scheme": "unseen", "model": "random_forest", "subset": "checked", "median_ape_percent": 17.08},
            {"family": "rent_home", "scheme": "unseen", "model": "random_forest", "subset": "checked", "median_ape_percent": 14.59},
            {"family": "sale_plot", "scheme": "unseen", "model": "random_forest", "subset": "checked", "median_ape_percent": 22.36},
        ]
    )
    out = load_typical_error_percent(df)
    assert out == {"sale_home": 17.1, "rent_home": 14.6, "sale_plot": 22.4}


def test_filter_scorecards_sorts_by_listings_desc():
    df = pd.DataFrame(
        [
            {"purpose": "sale", "type_group": "flat", "area": "B", "listings": 40},
            {"purpose": "sale", "type_group": "flat", "area": "A", "listings": 80},
            {"purpose": "rent", "type_group": "flat", "area": "C", "listings": 90},
        ]
    )
    out = filter_scorecards(df, "sale", "flat")
    assert out["area"].tolist() == ["A", "B"]


def test_summarize_segments_groups_by_label():
    df = pd.DataFrame(
        [
            {"purpose": "sale", "type_group": "flat", "area": "A", "segment_label": "Central Premium", "median_price_per_sq_yd": 300000, "median_area_sq_yd": 150, "dist_centre_km": 4.0},
            {"purpose": "sale", "type_group": "flat", "area": "B", "segment_label": "Outer Value", "median_price_per_sq_yd": 100000, "median_area_sq_yd": 120, "dist_centre_km": 18.0},
        ]
    )
    sub, summary = summarize_segments(df, "sale", "flat")
    assert len(sub) == 2
    assert summary["segment_label"].tolist() == ["Central Premium", "Outer Value"]


def test_build_model_comparison_table_combines_and_sorts():
    m = pd.DataFrame(
        [
            {"family": "sale_home", "scheme": "unseen", "model": "baseline", "subset": "checked", "rows": 100, "median_ape_percent": 37.7, "within_20_percent": 30.0, "mae_pkr": 1e7},
            {"family": "sale_home", "scheme": "unseen", "model": "random_forest", "subset": "checked", "rows": 100, "median_ape_percent": 17.1, "within_20_percent": 58.0, "mae_pkr": 5e6},
        ]
    )
    lin = pd.DataFrame(
        [
            {"family": "sale_home", "scheme": "unseen", "model": "ridge", "subset": "checked", "rows": 100, "median_ape_percent": 20.85, "within_20_percent": 48.0, "mae_pkr": 6e6},
        ]
    )
    out = build_model_comparison_table(m, lin)
    assert out["model"].tolist() == ["random_forest", "ridge", "baseline"]


def test_new_app_pages_parse_cleanly():
    for rel in ["app/streamlit_app.py", "app/views/insights.py", "app/views/methods.py"]:
        src = (ROOT / rel).read_text(encoding="utf-8")
        ast.parse(src, filename=rel)
