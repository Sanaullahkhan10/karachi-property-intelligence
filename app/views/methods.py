"""Methods, model card, interval coverage, SHAP importance, and data quality limits."""
import altair as alt
import streamlit as st

from insights_utils import build_model_comparison_table, load_report

PAGE_STYLE = """
<style>
[data-testid="stMainBlockContainer"] { padding-top: 3.5rem; }
@media (max-width: 640px) { h1 { font-size: 2rem !important; } }
</style>
"""


@st.cache_data
def load_methods_data():
    return {
        "models": load_report("model_metrics.csv"),
        "linear": load_report("linear_metrics.csv"),
        "intervals": load_report("interval_coverage.csv"),
        "shap": load_report("shap_importance.csv"),
    }


data = load_methods_data()
st.html(PAGE_STYLE)
st.title("Methods and model card")
st.caption(
    "Honest out-of-sample evaluation on unseen Karachi areas (GroupKFold by area), "
    "measured prediction interval coverage, feature importance, and known data limits."
)

st.subheader("1. Model comparison on unseen areas (checked rows)")
comp = build_model_comparison_table(data["models"], data["linear"])
st.dataframe(comp, use_container_width=True, hide_index=True)

comp_chart = (
    alt.Chart(comp)
    .mark_bar()
    .encode(
        x=alt.X("median_ape_percent:Q", title="Median absolute percentage error (%) - lower is better"),
        y=alt.Y("model_label:N", sort="x", title=None),
        color=alt.Color("family:N", title="Model family"),
        yOffset="family:N",
        tooltip=["family", "model_label", "median_ape_percent", "within_20_percent"],
    )
    .properties(height=280)
)
st.altair_chart(comp_chart, use_container_width=True)

st.subheader("2. Prediction interval coverage (unseen out-of-fold)")
st.caption(
    "80% and 90% ranges are calibrated from unseen out-of-fold log errors per area-quality status. "
    "Areas marked not_checked have wider intervals."
)
st.dataframe(data["intervals"], use_container_width=True, hide_index=True)

st.subheader("3. What drives model predictions (SHAP importance)")
st.caption("SHAP shows how the Random Forest uses each feature; it does not prove causality.")
shap_family = st.segmented_control("Model family", ["sale_home", "rent_home", "sale_plot"], default="sale_home")
shap_sub = data["shap"][data["shap"]["family"] == shap_family].sort_values("share_percent", ascending=False).head(10)
shap_chart = (
    alt.Chart(shap_sub)
    .mark_bar(cornerRadiusEnd=4)
    .encode(
        x=alt.X("share_percent:Q", title="Share of total SHAP importance (%)"),
        y=alt.Y("feature:N", sort="-x", title=None),
        tooltip=["feature", "share_percent"],
    )
    .properties(height=280)
)
st.altair_chart(shap_chart, use_container_width=True)

st.subheader("4. Data sources and honest limits")
st.markdown(
    """
- **Asking prices only:** Listings are from a snapshot collected on 8 December 2026 (unverified license), not closed transaction prices.
- **Rent period:** Rent listings are treated as monthly (inferred from a 4.27% median gross yield); no plot rent or yield model is built.
- **No unit guessing:** Area is in sq yd and sq ft (1 sq yd = 9 sq ft). Marla and Kanal are never converted by guessing.
- **Growth limits:** Only two snapshots (2018-19 and 2026) are compared in nominal PKR; year-by-year trends and inflation adjustments are not possible.
- **Privacy:** Public pages and this app show aggregated statistics and model outputs only—never scraped listing titles, URLs, descriptions, or contacts.
"""
)
