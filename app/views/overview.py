"""Overview page: market headlines and asking price by area."""
import altair as alt
import streamlit as st

from app_data import TYPE_LABELS, area_ranking, format_pkr, load_table, market_kpis
from format_utils import format_half_up


@st.cache_data
def tables():
    names = ["area_price_stats_2026.csv", "area_yield_2026.csv", "growth_by_place.csv"]
    return [load_table(name) for name in names]


prices, yields, growth = tables()
kpis = market_kpis(prices, yields, growth)

st.title("Karachi property market")

cards = st.columns(5)
cards[0].metric(
    "Listings", f"{kpis['listings']:,}", border=True,
    help="Listings behind the area statistics (areas with 30 or more).",
)
cards[1].metric("Areas", kpis["areas"], border=True, help="Areas with published statistics.")
cards[2].metric(
    "Gross rental yield", f"{format_half_up(kpis['gross_yield'], 1)}%", border=True,
    help="Median of area yields with 20 or more sale and rent listings.",
)
cards[3].metric(
    "Sale price growth", f"{format_half_up(kpis['sale_growth'], 2)}x", border=True,
    help="Typical place, 2018-19 to 2026, asking price per sq yd in nominal PKR.",
)
cards[4].metric(
    "Rent growth", f"{format_half_up(kpis['rent_growth'], 2)}x", border=True,
    help="Typical place, 2018-19 to 2026, asking rent per sq yd in nominal PKR.",
)

st.subheader("Asking price by area")
controls = st.columns(4)
purpose = controls[0].radio("Purpose", ["sale", "rent"], format_func=str.title, horizontal=True)
available = set(prices.loc[prices["purpose"] == purpose, "type_group"])
types = [name for name in TYPE_LABELS if name in available]
type_group = controls[1].selectbox("Property type", types, format_func=TYPE_LABELS.get)
unit = controls[2].radio("Area unit", ["sq yd", "sq ft"], horizontal=True)
order = controls[3].radio("Show", ["Highest", "Lowest"], horizontal=True)

table = area_ranking(prices, purpose, type_group, unit, highest=order == "Highest")
table["label"] = [format_pkr(value) for value in table["price"]]
period = " per month" if purpose == "rent" else ""
chart = (
    alt.Chart(table)
    .mark_bar(cornerRadiusEnd=3, color="#0B5563" if order == "Highest" else "#B7791F")
    .encode(
        x=alt.X("price:Q", title=f"Median asking price per {unit}{period} (PKR)"),
        y=alt.Y("area:N", sort=None, title=None, axis=alt.Axis(labelLimit=280)),
        tooltip=[
            alt.Tooltip("area:N", title="Area"),
            alt.Tooltip("label:N", title=f"Price per {unit}"),
            alt.Tooltip("listings:Q", title="Listings"),
        ],
    )
    .properties(height=380)
)
st.altair_chart(chart, width="stretch")
st.caption("Only areas with 30 or more listings of the chosen type are shown.")
