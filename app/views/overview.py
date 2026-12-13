"""Overview page: market headlines and asking price by area."""
import altair as alt
import streamlit as st

from app_data import TYPE_LABELS, area_table, load_table, market_kpis, top_areas
from format_utils import format_half_up

# Less empty space above the title, and headline cards that wrap instead of being cut off
PAGE_STYLE = """
<style>
[data-testid="stMainBlockContainer"] { padding-top: 3.5rem; }
.st-key-headlines { display: grid !important;
    grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr)); }
.st-key-headlines > div { width: auto !important; }
.st-key-headlines [data-testid="stMetricLabel"] * { white-space: normal !important; }
.st-key-headlines [data-testid="stMetricValue"] { font-size: 1.85rem; }
.st-key-filters { row-gap: 0.75rem !important; }
@media (max-width: 640px) { h1 { font-size: 2rem !important; } }
</style>
"""


@st.cache_data
def tables():
    names = ["area_price_stats_2026.csv", "area_yield_2026.csv", "growth_by_place.csv"]
    return [load_table(name) for name in names]


prices, yields, growth = tables()
kpis = market_kpis(prices, yields, growth)

st.html(PAGE_STYLE)
st.title("Karachi property market")
st.caption(
    "Asking prices from listings of 8 December 2026, not final sale prices. "
    "Growth compares them with 2018-19."
)

with st.container(horizontal=True, key="headlines"):
    st.metric(
        "Listings covered", f"{kpis['listings']:,}", border=True,
        help="Listings in area and property type groups of 30 or more. "
        "Smaller groups are not shown.",
    )
    st.metric(
        "Areas covered", kpis["areas"], border=True,
        help="Areas with enough listings to show.",
    )
    st.metric(
        "Yearly rent as share of price", f"{format_half_up(kpis['gross_yield'], 1)}%", border=True,
        help="Typical yearly rent as a share of the price (gross rental yield), from area and "
        "property groups with 20 or more sale and 20 or more rent listings. Before costs and "
        "empty months.",
    )
    st.metric(
        "Sale price growth", f"{format_half_up(kpis['sale_growth'], 2)}x", border=True,
        help="2018-19 to 2026, typical place for flats, houses and portions. Asking price per sq yd in PKR, "
        "not adjusted for inflation.",
    )
    st.metric(
        "Rent growth", f"{format_half_up(kpis['rent_growth'], 2)}x", border=True,
        help="2018-19 to 2026, typical place for flats, houses and portions. Asking rent per sq yd in PKR, "
        "not adjusted for inflation.",
    )

st.subheader("Asking price by area")
with st.container(horizontal=True, gap="large", key="filters"):
    purpose = st.segmented_control(
        "Purpose", ["sale", "rent"], default="sale", required=True, format_func=str.title,
        width="content",
    )
    available = set(prices.loc[prices["purpose"] == purpose, "type_group"])
    types = [name for name in TYPE_LABELS if name in available]
    # Keep the chosen type when the purpose changes; use the first type if it has no data
    if st.session_state.get("type_group") not in types:
        st.session_state["type_group"] = types[0]
    type_group = st.selectbox(
        "Property type", types, format_func=TYPE_LABELS.get, key="type_group", width=220
    )
    unit = st.segmented_control(
        "Area unit", ["sq yd", "sq ft"], default="sq yd", required=True, width="content"
    )
    order = st.segmented_control(
        "Order", ["Highest", "Lowest"], default="Highest", required=True, width="content"
    )

table = area_table(prices, purpose, type_group, unit, highest=order == "Highest")
shown = top_areas(table)
kind = f"{TYPE_LABELS[type_group].lower()} listings for {purpose}"
measure = "monthly rent" if purpose == "rent" else "price"

st.markdown(f"**Typical asking {measure} per {unit}**")
if len(table) == 1:
    st.caption(f"Only one area has 30 or more {kind}.")
elif len(table) == len(shown):
    st.caption(f"All {len(table)} areas with 30 or more {kind}.")
else:
    st.caption(
        f"{order} {len(shown)} of {len(table)} areas with 30 or more {kind}."
    )

base = alt.Chart(shown).encode(
    x=alt.X("price:Q", axis=None),
    y=alt.Y(
        # Name the order: with sort=None the browser keeps old positions after a filter change
        "area:N", sort=shown["area"].tolist(), title=None,
        axis=alt.Axis(labelLimit=220, labelFontSize=13, labelPadding=8, ticks=False,
                      domain=False, labelColor="#14232B"),
    ),
    tooltip=[
        alt.Tooltip("area:N", title="Area"),
        alt.Tooltip("price_label:N", title=f"Typical per {unit}"),
        alt.Tooltip("range_label:N", title="Middle half of listings"),
        alt.Tooltip("listings:Q", title="Listings"),
    ],
)
bars = base.mark_bar(cornerRadiusEnd=3, color="#0B5563")
values = base.mark_text(align="left", baseline="middle", dx=6, fontSize=13).encode(
    text="short_label:N"
)
chart = (
    (bars + values)
    .properties(height=36 * len(shown), padding={"right": 8, "left": 0, "top": 0, "bottom": 0})
    .configure_view(stroke=None)
)
st.altair_chart(chart, width="stretch")

with st.expander("Table of all areas for this selection"):
    money = "Typical rent (PKR)" if purpose == "rent" else "Typical price (PKR)"
    headings = {
        "area": "Area",
        "listings": "Listings",
        "price": f"Per {unit} (PKR)",
        "low": "Low end",
        "high": "High end",
        "size": f"Size ({unit})",
        "asking_price": money,
    }
    columns = {
        name: st.column_config.NumberColumn(label, format="localized")
        for name, label in headings.items()
    }
    columns["area"] = st.column_config.TextColumn("Area", width="medium")
    st.caption("Low end: a quarter of listings ask less. High end: a quarter ask more.")
    st.dataframe(table[list(headings)], hide_index=True, column_config=columns)

st.caption(
    "Rent is assumed to be monthly. Each listing is counted under one area only, so a broad "
    "name such as DHA Phase 8 does not include listings shown under its own blocks or zones."
)
