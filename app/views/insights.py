"""Market insights page: area scorecards, segments, feature premiums, and 2018-19 vs 2026 growth."""
import altair as alt
import pandas as pd
import streamlit as st

from app_data import TYPE_LABELS, load_table
from format_utils import format_half_up
from growth_utils import display_place
from insights_utils import filter_scorecards, load_report, summarize_segments

PAGE_STYLE = """
<style>
[data-testid="stMainBlockContainer"] { padding-top: 3.5rem; }
@media (max-width: 640px) { h1 { font-size: 2rem !important; } }
</style>
"""


@st.cache_data
def load_insights_data():
    return {
        "scorecards": load_table("area_scorecards_2026.csv"),
        "segments": load_table("area_segments_2026.csv"),
        "growth": load_table("growth_by_place.csv"),
        "premiums": load_report("feature_premiums.csv"),
    }


data = load_insights_data()
st.html(PAGE_STYLE)
st.title("Market insights")
st.caption(
    "Area scorecards, clustered market segments, regression-controlled feature premiums, "
    "and 2018-19 to 2026 nominal asking-price ratios."
)

col1, col2 = st.columns(2)
purpose = col1.segmented_control("Purpose", ["sale", "rent"], default="sale", format_func=str.title)
types_for_purpose = sorted(
    data["scorecards"][data["scorecards"]["purpose"] == purpose]["type_group"].unique()
)
type_group = col2.selectbox(
    "Property type",
    types_for_purpose,
    format_func=lambda t: TYPE_LABELS.get(t, t.title()),
)

st.subheader("1. Area scorecards (0 to 100 percentile)")
sc = filter_scorecards(data["scorecards"], purpose, type_group)
if sc.empty:
    st.info("No scorecards available for this selection.")
else:
    chosen_area = st.selectbox("Inspect area scorecard", sc["area"].tolist())
    row = sc[sc["area"] == chosen_area].iloc[0]
    score_rows = [
        {"Metric": "Affordability (lower price/sq yd)", "Score": row["affordability_score"]},
        {"Metric": "Typical size (larger sq yd)", "Score": row["size_score"]},
        {"Metric": "Centrality (closer to listing centre)", "Score": row["centrality_score"]},
        {"Metric": "Amenities (furnished or parking tag)", "Score": row["amenities_score"]},
    ]
    if pd.notna(row["yield_score"]):
        score_rows.append({"Metric": "Gross yield (verified 20+ each side)", "Score": row["yield_score"]})
    score_df = pd.DataFrame(score_rows).dropna()
    bar = (
        alt.Chart(score_df)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X("Score:Q", scale=alt.Scale(domain=[0, 100]), title="Percentile score (0-100)"),
            y=alt.Y("Metric:N", sort="-x", title=None),
            tooltip=["Metric", "Score"],
        )
        .properties(height=200)
    )
    st.altair_chart(bar, use_container_width=True)
    st.dataframe(
        sc[
            [
                "area",
                "listings",
                "median_price_per_sq_yd",
                "affordability_score",
                "size_score",
                "centrality_score",
                "amenities_score",
                "yield_score",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

st.subheader("2. Area segments (KMeans clustering)")
seg, seg_summary = summarize_segments(data["segments"], purpose, type_group)
if seg.empty:
    st.info("Too few areas in this group for clustering (minimum 12 areas required).")
else:
    sil = seg["silhouette_score"].iloc[0]
    st.caption(f"4 clusters on log price/sq yd, log size, and centre distance (silhouette score: {sil}).")
    scatter = (
        alt.Chart(seg)
        .mark_circle()
        .encode(
            x=alt.X("dist_centre_km:Q", title="Distance from listing centre (km)"),
            y=alt.Y("median_price_per_sq_yd:Q", title="Median price per sq yd (PKR)"),
            size=alt.Size("listings:Q", title="Listings"),
            color=alt.Color("segment_label:N", title="Segment"),
            tooltip=["area", "segment_label", "listings", "median_price_per_sq_yd", "median_area_sq_yd"],
        )
        .properties(height=340)
    )
    st.altair_chart(scatter, use_container_width=True)
    st.dataframe(seg_summary, use_container_width=True, hide_index=True)

st.subheader("3. Feature premiums: raw average vs regression controls")
st.caption(
    "Raw averages compare listings with and without a feature directly and are confounded by area and size. "
    "Controlled premiums hold area, property type, size, bedrooms, bathrooms, and distance constant."
)
prem = data["premiums"].copy()
prem["label"] = prem["family"] + " | " + prem["feature"]
prem_long = prem.melt(
    id_vars=["label"],
    value_vars=["raw_premium_percent", "controlled_premium_percent"],
    var_name="Method",
    value_name="Percent",
)
prem_chart = (
    alt.Chart(prem_long)
    .mark_bar()
    .encode(
        x=alt.X("Percent:Q", title="Price difference (%)"),
        y=alt.Y("label:N", sort=prem["label"].tolist(), title=None),
        color=alt.Color("Method:N"),
        yOffset="Method:N",
        tooltip=["label", "Method", "Percent"],
    )
    .properties(height=320)
)
st.altair_chart(prem_chart, use_container_width=True)

st.subheader("4. Nominal asking-price ratio: 2018-19 vs 2026")
st.caption(
    "Only two snapshots (2018-19 and 2026) are compared here, not year-by-year trends. "
    "Values are nominal PKR asking prices, not adjusted for inflation."
)
gr = data["growth"][data["growth"]["purpose"] == purpose].copy()
if not gr.empty:
    # One property type at a time so each place appears once
    type_group = st.selectbox(
        "Property type", sorted(gr["type_group"].unique()), key="growth_type"
    )
    gr = gr[gr["type_group"] == type_group].copy()
    gr["place"] = gr["place_key"].map(display_place)
    gr = gr.sort_values("ratio", ascending=False)
    columns = ["place", "rows_2018_19", "rows_2026", "ratio"]
    columns += ["ci_low", "ci_high", "confidence"]
    st.dataframe(gr[columns], width="stretch", hide_index=True)

    # Rank only places with high or medium confidence
    high_med = gr[gr["confidence"].isin(["high", "medium"])].head(15)
    if not high_med.empty:
        st.caption(
            f"Chart: {len(high_med)} places with high or medium confidence, "
            "sorted by ratio (highest first)."
        )
        gr_chart = (
            alt.Chart(high_med)
            .mark_bar(cornerRadiusEnd=4)
            .encode(
                x=alt.X("ratio:Q", title="2026 / 2018-19 asking price ratio (x)"),
                y=alt.Y("place:N", sort=high_med["place"].tolist(), title=None),
                tooltip=["place", "ratio", "ci_low", "ci_high", "confidence"],
            )
            .properties(height=360)
        )
        st.altair_chart(gr_chart, width="stretch")
        top_row = high_med.iloc[0]
        st.caption(
            f"Highest ranked: {top_row['place']} at "
            f"{format_half_up(top_row['ratio'], 2)}x."
        )
