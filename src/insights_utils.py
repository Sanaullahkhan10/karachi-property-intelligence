"""Helpers for Market Insights and Methods & Model Card pages."""
from pathlib import Path

import pandas as pd

from format_utils import round_half_up

ROOT_DIR = Path(__file__).resolve().parents[1]
REPORTS_DIR = ROOT_DIR / "reports"
DEFAULT_TYPICAL_ERRORS = {"sale_home": 17.1, "rent_home": 14.6, "sale_plot": 22.4}


def load_report(name):
    """Read one CSV table from reports/."""
    return pd.read_csv(REPORTS_DIR / name, keep_default_na=False, na_values=[""])


def load_typical_error_percent(metrics_df=None):
    """Read unseen checked Random Forest median APE per family from model_metrics.csv."""
    if metrics_df is None:
        path = REPORTS_DIR / "model_metrics.csv"
        if not path.exists():
            return dict(DEFAULT_TYPICAL_ERRORS)
        metrics_df = pd.read_csv(path)
    sub = metrics_df[
        (metrics_df["scheme"] == "unseen")
        & (metrics_df["model"] == "random_forest")
        & (metrics_df["subset"] == "checked")
    ]
    out = dict(DEFAULT_TYPICAL_ERRORS)
    for _, row in sub.iterrows():
        out[str(row["family"])] = round_half_up(float(row["median_ape_percent"]), 1)
    return out


def filter_scorecards(df, purpose, type_group):
    """Filter area scorecards for one purpose and type, sorted by listings descending."""
    sub = df[(df["purpose"] == purpose) & (df["type_group"] == type_group)].copy()
    return sub.sort_values(["listings", "area"], ascending=[False, True]).reset_index(drop=True)


def summarize_segments(df, purpose, type_group):
    """Filter area segments and build a per-segment summary table."""
    sub = df[(df["purpose"] == purpose) & (df["type_group"] == type_group)].copy()
    if sub.empty:
        return sub, pd.DataFrame()
    summary = (
        sub.groupby("segment_label", as_index=False)
        .agg(
            areas=("area", "count"),
            median_price_per_sq_yd=("median_price_per_sq_yd", "median"),
            median_area_sq_yd=("median_area_sq_yd", "median"),
            median_dist_km=("dist_centre_km", "median"),
        )
        .sort_values("median_price_per_sq_yd", ascending=False)
        .reset_index(drop=True)
    )
    return sub, summary


def build_model_comparison_table(model_metrics_df, linear_metrics_df):
    """Combine unseen checked error metrics across baseline, Ridge, boosting, and random forest."""
    frames = [model_metrics_df]
    if linear_metrics_df is not None and not linear_metrics_df.empty:
        frames.append(linear_metrics_df)
    combined = pd.concat(frames, ignore_index=True)
    sub = combined[(combined["scheme"] == "unseen") & (combined["subset"] == "checked")].copy()
    label_map = {
        "baseline": "Area median baseline",
        "ridge": "Ridge linear model",
        "hist_gradient_boosting": "HistGradientBoosting",
        "random_forest": "Random Forest (used in app)",
    }
    sub["model_label"] = sub["model"].map(lambda m: label_map.get(m, m))
    return sub[
        [
            "family",
            "model",
            "model_label",
            "rows",
            "median_ape_percent",
            "within_20_percent",
            "mae_pkr",
        ]
    ].sort_values(["family", "median_ape_percent"]).reset_index(drop=True)
