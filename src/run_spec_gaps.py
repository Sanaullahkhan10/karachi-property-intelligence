# Build area scorecards, clustered area segments, and regression-controlled feature premiums.
# Run it from the project folder: python src\run_spec_gaps.py

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import silhouette_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from format_utils import format_half_up, round_half_up
from model_utils import SEED

PROFILES_FILE = "data/processed/area_profiles_2026.csv"
FEATURES_FILE = "data/interim/features_2026.csv"
SCORECARDS_FILE = "data/processed/area_scorecards_2026.csv"
SEGMENTS_FILE = "data/processed/area_segments_2026.csv"
PREMIUMS_FILE = "reports/feature_premiums.csv"
REPORT_FILE = ".notes/spec_gaps_report.txt"
MIN_CLUSTER_AREAS = 12
N_CLUSTERS = 4


def percentile_score(series, higher_is_better=True):
    # Convert valid values to a 0..100 percentile score; missing stays NaN.
    valid = series.dropna()
    out = pd.Series(np.nan, index=series.index, dtype=float)
    if valid.empty:
        return out
    ranks = valid.rank(pct=True, method="average") * 100.0
    if not higher_is_better:
        ranks = 100.0 - ranks
    out.loc[valid.index] = ranks.apply(lambda v: round_half_up(v, 1))
    return out


def compute_amenity_shares(features_df):
    # Share of checked listings per (purpose, type_group, area) mentioning furnished or parking.
    checked = features_df[features_df["price_check"] == "ok"].copy()
    has_amenity = (checked["furnished_tag"].fillna(0) > 0) | (checked["parking_mentioned"].fillna(0) > 0)
    checked["has_amenity"] = has_amenity.astype(float)
    grouped = (
        checked.groupby(["purpose", "type_group", "area"], as_index=False)["has_amenity"]
        .mean()
        .rename(columns={"has_amenity": "amenity_share_percent"})
    )
    grouped["amenity_share_percent"] = (grouped["amenity_share_percent"] * 100.0).apply(
        lambda v: round_half_up(v, 1)
    )
    return grouped


def build_area_scorecards(profiles_df, features_df):
    # Score each (purpose, type_group, area) on yield, affordability, size, centrality, and amenities.
    amenities = compute_amenity_shares(features_df)
    merged = profiles_df.merge(amenities, on=["purpose", "type_group", "area"], how="left")
    merged["yield_ok_value"] = np.where(
        merged["yield_quality"] == "ok", merged["gross_yield_percent"], np.nan
    )

    parts = []
    for (_, _), group in merged.groupby(["purpose", "type_group"], sort=False):
        part = group.copy()
        part["yield_score"] = percentile_score(part["yield_ok_value"], higher_is_better=True)
        part["affordability_score"] = percentile_score(
            part["median_price_per_sq_yd"], higher_is_better=False
        )
        part["size_score"] = percentile_score(part["median_area_sq_yd"], higher_is_better=True)
        part["centrality_score"] = percentile_score(part["dist_centre_km"], higher_is_better=False)
        part["amenities_score"] = percentile_score(
            part["amenity_share_percent"], higher_is_better=True
        )
        parts.append(part)

    out = pd.concat(parts, ignore_index=True)
    keep = [
        "purpose",
        "type_group",
        "area",
        "area_root",
        "listings",
        "median_price_per_sq_yd",
        "median_area_sq_yd",
        "dist_centre_km",
        "gross_yield_percent",
        "yield_quality",
        "amenity_share_percent",
        "yield_score",
        "affordability_score",
        "size_score",
        "centrality_score",
        "amenities_score",
    ]
    return out[keep]


def label_cluster(cluster_med_price, global_med_price, cluster_med_dist, global_med_dist):
    # Assign a plain-English segment label from price tier and centrality.
    price_tier = "Premium" if cluster_med_price >= global_med_price else "Value"
    loc_tier = "Central" if cluster_med_dist <= global_med_dist else "Outer"
    return loc_tier + " " + price_tier


def build_area_segments(profiles_df):
    # Cluster areas into N_CLUSTERS segments per (purpose, type_group) with enough areas.
    seg_rows = []
    sil_rows = []
    for (purpose, type_group), group in profiles_df.groupby(["purpose", "type_group"], sort=True):
        sub = group.dropna(subset=["median_price_per_sq_yd", "median_area_sq_yd", "dist_centre_km"]).copy()
        if len(sub) < MIN_CLUSTER_AREAS:
            continue
        x_mat = pd.DataFrame(
            {
                "log_price_sq_yd": np.log(sub["median_price_per_sq_yd"]),
                "log_area_sq_yd": np.log(sub["median_area_sq_yd"]),
                "dist_centre_km": sub["dist_centre_km"],
            },
            index=sub.index,
        )
        scaled = StandardScaler().fit_transform(x_mat)
        km = KMeans(n_clusters=N_CLUSTERS, n_init=10, random_state=SEED)
        labels = km.fit_predict(scaled)
        sil = round_half_up(float(silhouette_score(scaled, labels)), 3)
        sub["segment_id"] = labels

        global_price = float(sub["median_price_per_sq_yd"].median())
        global_dist = float(sub["dist_centre_km"].median())
        cluster_names = {}
        for cid, cpart in sub.groupby("segment_id"):
            base_name = label_cluster(
                float(cpart["median_price_per_sq_yd"].median()),
                global_price,
                float(cpart["dist_centre_km"].median()),
                global_dist,
            )
            cluster_names[cid] = base_name

        # Disambiguate any duplicate label by appending its cluster id.
        seen_names = {}
        for cid in sorted(cluster_names):
            name = cluster_names[cid]
            seen_names[name] = seen_names.get(name, 0) + 1
            if seen_names[name] > 1:
                cluster_names[cid] = f"{name} ({seen_names[name]})"

        sub["segment_label"] = sub["segment_id"].map(cluster_names)
        sub["silhouette_score"] = sil
        seg_rows.append(
            sub[
                [
                    "purpose",
                    "type_group",
                    "area",
                    "listings",
                    "median_price_per_sq_yd",
                    "median_area_sq_yd",
                    "dist_centre_km",
                    "segment_id",
                    "segment_label",
                    "silhouette_score",
                ]
            ]
        )
        sil_rows.append({"purpose": purpose, "type_group": type_group, "areas": len(sub), "silhouette": sil})

    out = pd.concat(seg_rows, ignore_index=True) if seg_rows else pd.DataFrame()
    return out, sil_rows


def estimate_feature_premiums(features_df):
    # Estimate controlled log-price premiums with Ridge regression vs naive raw median differences.
    rows = []
    specs = [
        ("sale_home", ["furnished_tag", "parking_mentioned", "off_plan", "age_known"]),
        ("rent_home", ["furnished_tag", "parking_mentioned", "age_known"]),
        ("sale_plot", ["is_commercial"]),
    ]
    base_controls = {
        "sale_home": ["log_area_sq_yd", "bedrooms", "bathrooms", "floor_num", "property_age", "dist_centre_km"],
        "rent_home": ["log_area_sq_yd", "bedrooms", "bathrooms", "floor_num", "property_age", "dist_centre_km"],
        "sale_plot": ["log_area_sq_yd", "dist_centre_km"],
    }

    for family, test_features in specs:
        part = features_df[
            (features_df["model_family"] == family) & (features_df["price_check"] == "ok")
        ].copy()
        if part.empty:
            continue

        # Raw median price/sq_yd comparison vs controlled Ridge log-price regression.
        part["price_per_sq_yd"] = part["price_pkr"] / np.exp(part["log_area_sq_yd"])
        ctrl_cols = base_controls[family] + test_features
        x_num = part[ctrl_cols].astype(float)
        x_area = pd.get_dummies(part["area"], prefix="area", dtype=float)
        parts_to_cat = [x_num, x_area]
        if family != "sale_plot":
            parts_to_cat.append(pd.get_dummies(part["type_group"], prefix="type", dtype=float))
        x_all = pd.concat(parts_to_cat, axis=1)

        pipe = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("ridge", Ridge(alpha=1.0, random_state=SEED)),
            ]
        )
        pipe.fit(x_all, part["log_price"])
        coefs = dict(zip(x_all.columns, pipe.named_steps["ridge"].coef_, strict=True))

        for feat in test_features:
            with_mask = part[feat].fillna(0) > 0
            without_mask = ~with_mask
            n_with = int(with_mask.sum())
            n_without = int(without_mask.sum())
            if n_with == 0 or n_without == 0:
                continue
            med_with = float(part.loc[with_mask, "price_per_sq_yd"].median())
            med_without = float(part.loc[without_mask, "price_per_sq_yd"].median())
            raw_pct = round_half_up((med_with / med_without - 1.0) * 100.0, 1)
            ctrl_pct = round_half_up((np.exp(coefs[feat]) - 1.0) * 100.0, 1)
            rows.append(
                {
                    "family": family,
                    "feature": feat,
                    "rows_with_feature": n_with,
                    "rows_without_feature": n_without,
                    "raw_premium_percent": raw_pct,
                    "controlled_premium_percent": ctrl_pct,
                }
            )
    return pd.DataFrame(rows)


def main():
    profiles_df = pd.read_csv(PROFILES_FILE)
    features_df = pd.read_csv(FEATURES_FILE)

    scorecards = build_area_scorecards(profiles_df, features_df)
    segments, sil_rows = build_area_segments(profiles_df)
    premiums = estimate_feature_premiums(features_df)

    scorecards.to_csv(SCORECARDS_FILE, index=False)
    segments.to_csv(SEGMENTS_FILE, index=False)
    Path(PREMIUMS_FILE).parent.mkdir(parents=True, exist_ok=True)
    premiums.to_csv(PREMIUMS_FILE, index=False)

    lines = [
        f"AREA SCORECARDS: {len(scorecards)} rows saved to {SCORECARDS_FILE}",
        f"AREA SEGMENTS: {len(segments)} rows saved to {SEGMENTS_FILE}",
    ]
    for s in sil_rows:
        lines.append(
            f"  {s['purpose']} {s['type_group']}: {s['areas']} areas, silhouette={format_half_up(s['silhouette'], 3)}"
        )
    lines.append(f"FEATURE PREMIUMS (raw vs controlled): {len(premiums)} rows saved to {PREMIUMS_FILE}")
    for _, r in premiums.iterrows():
        lines.append(
            f"  {r['family']} | {r['feature']}: raw={format_half_up(r['raw_premium_percent'], 1)}%, "
            f"controlled={format_half_up(r['controlled_premium_percent'], 1)}%"
        )
    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
