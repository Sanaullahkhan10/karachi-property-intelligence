"""Price estimator page: an asking price estimate, a likely range and what moved it."""
import altair as alt
import pandas as pd
import streamlit as st

from app_data import SQ_FT_PER_SQ_YD, TYPE_LABELS, format_pkr, load_table
from estimator_utils import (
    TYPICAL_ERROR_PERCENT,
    driver_table,
    explain_one,
    load_forest,
    make_explainer,
    read_json,
    run_estimate,
    size_in_sq_yd,
    size_note,
    version_problems,
)
from feature_utils import model_family
from format_utils import format_half_up

PAGE_STYLE = """
<style>
[data-testid="stMainBlockContainer"] { padding-top: 3.5rem; }
@media (max-width: 640px) { h1 { font-size: 2rem !important; } }
</style>
"""

PURPOSE_LABELS = {"sale": "Buy", "rent": "Rent"}
LEVEL_LABELS = {"80": "Likely range (80 in 100)", "90": "Wide range (90 in 100)"}
MAX_SIZE_SQ_YD = 5000
BEDROOM_OPTIONS = list(range(1, 11))
BATHROOM_OPTIONS = list(range(1, 9))
FLOOR_OPTIONS = list(range(1, 44))
AGE_OPTIONS = list(range(67))
PARKING_OPTIONS = list(range(11))
YEAR_OPTIONS = list(range(1, 7))


@st.cache_data
def tables():
    return load_table("area_price_stats_2026.csv"), load_table("area_pins_2026.csv")


@st.cache_resource
def forest(family):
    return load_forest(family, read_json("model_manifest.json"))


@st.cache_resource
def explainer(family):
    return make_explainer(forest(family))


def choice(label, options, key, default=None, names=None):
    """Select box with a Not sure choice first: the model accepts missing answers."""
    choices = [None, *options]
    names = names or {}

    def show(value):
        return "Not sure" if value is None else names.get(value, str(value))

    index = choices.index(default) if default in choices else 0
    return st.selectbox(label, choices, index=index, format_func=show, key=key)


try:
    manifest = read_json("model_manifest.json")
    config = read_json("interval_config.json")
except FileNotFoundError:
    st.error("The price models are not available in this copy of the app.")
    st.stop()

for problem in version_problems(manifest):
    st.error(problem)
    st.stop()

prices, pins = tables()

st.html(PAGE_STYLE)
st.title("Price estimator")
st.caption(
    "An estimate of the asking price of a home or plot in Karachi, based on similar listings. "
    "It is an estimate, not a valuation."
)

# Step 1: what and where
purpose = st.segmented_control(
    "I want to", ["sale", "rent"], default="sale", required=True, format_func=PURPOSE_LABELS.get,
    key="est_purpose", width="content",
)
available = set(prices.loc[prices["purpose"] == purpose, "type_group"])
types = [name for name in TYPE_LABELS if name in available]
if st.session_state.get("est_type") not in types:
    st.session_state["est_type"] = types[0]
type_group = st.selectbox(
    "Property type", types, format_func=TYPE_LABELS.get, key="est_type", width=220
)

groups = prices[(prices["purpose"] == purpose) & (prices["type_group"] == type_group)]
area_names = sorted(groups["area"])
if st.session_state.get("est_area") not in area_names:
    # Start with the area that has the most listings
    st.session_state["est_area"] = groups.sort_values("listings", ascending=False)["area"].iloc[0]
area = st.selectbox("Area", area_names, key="est_area")
group = groups[groups["area"] == area].iloc[0]
pin = pins[pins["area"] == area]
if pin.empty:
    st.error("This area has no map point, so it cannot be estimated.")
    st.stop()
pin = pin.iloc[0]

# Step 2: size
default_unit = "sq ft" if type_group == "flat" else "sq yd"
unit = st.segmented_control(
    "Size unit", ["sq ft", "sq yd"], default=default_unit, required=True,
    key="est_unit_" + type_group, width="content",
)
per_unit = SQ_FT_PER_SQ_YD if unit == "sq ft" else 1
largest = MAX_SIZE_SQ_YD * per_unit
typical_size = min(max(1, int(float(group["median_area_sq_yd"]) * per_unit + 0.5)), largest)
size = st.number_input(
    f"Size ({unit})", min_value=1, max_value=largest, value=typical_size, step=1,
    key=f"est_size_{purpose}_{type_group}_{area}_{unit}",
    help="The size starts at the typical size of this area. Change it to your own.",
)

# Step 3: details
commercial = False
bedrooms = bathrooms = floor = age = parking = years = None
furnished = off_plan = False
if type_group == "plot":
    use = st.segmented_control(
        "Plot use", ["Residential", "Commercial"], default="Residential", required=True,
        key="est_plot_use", width="content",
    )
    commercial = use == "Commercial"
else:
    left, right = st.columns(2)
    with left:
        bedrooms = choice("Bedrooms", BEDROOM_OPTIONS, "est_beds", default=3)
    with right:
        bathrooms = choice("Bathrooms", BATHROOM_OPTIONS, "est_baths", default=3)
    with st.expander("More details (optional)"):
        if type_group == "flat":
            floor = choice("Floor", FLOOR_OPTIONS, "est_floor")
        age = choice("Building age (years)", AGE_OPTIONS, "est_age")
        parking = choice("Parking spaces", PARKING_OPTIONS, "est_parking", names={0: "No parking"})
        furnished = st.checkbox("Furnished", key="est_furnished")
        if purpose == "sale":
            off_plan = st.checkbox("Still being built", key="est_offplan")
            if off_plan:
                years = choice("Years until it is ready", YEAR_OPTIONS, "est_years", default=2)

level = st.segmented_control(
    "Range", ["80", "90"], default="80", required=True, format_func=LEVEL_LABELS.get,
    key="est_level", width="content",
)

# Estimate
family = model_family(purpose, type_group)
# Every area on this page has a price reference. Commercial plots have none, so they get the
# wider range.
status = "not_checked" if commercial else "checked"
size_sq_yd = size_in_sq_yd(size, unit)
details = {
    "size_sq_yd": size_sq_yd,
    "type_group": type_group,
    "bedrooms": bedrooms,
    "bathrooms": bathrooms,
    "floor": floor,
    "age_years": age,
    "parking": parking,
    "furnished": furnished,
    "off_plan": off_plan,
    "years_to_completion": years,
    "commercial": commercial,
}
try:
    with st.spinner("Estimating..."):
        result = run_estimate(
            forest(family), family, manifest, config, details,
            float(pin["latitude"]), float(pin["longitude"]), status, level,
        )
except (KeyError, ValueError) as problem:
    st.error("The estimate could not be made: " + str(problem))
    st.stop()

what = "monthly rent" if purpose == "rent" else "asking price"
st.divider()
st.metric(f"Estimated {what}", format_pkr(result["price"]), border=True)
st.markdown(
    f"Most listings like this ask between **{format_pkr(result['low'])}** and "
    f"**{format_pkr(result['high'])}** (about {level} in 100)."
)
if status == "checked":
    miss = format_half_up(TYPICAL_ERROR_PERCENT[family], 0)
    st.caption(
        "When the model was tested on areas it had not seen, its typical miss was about "
        f"{miss} percent."
    )
else:
    st.caption("Commercial plots are harder to price, so the range is wider.")

note = size_note(size_sq_yd, float(group["median_area_sq_yd"]))
if note:
    st.info(note)

# What listings in this area usually ask, in the unit the person chose
middle = float(group["median_price_per_sq_yd"]) / per_unit
low_end = float(group["p25_price_per_sq_yd"]) / per_unit
high_end = float(group["p75_price_per_sq_yd"]) / per_unit
st.markdown(
    f"In {area}, {TYPE_LABELS[type_group].lower()} listings for {purpose} usually ask about "
    f"**{format_pkr(middle)} per {unit}** (the middle half ask between {format_pkr(low_end)} and "
    f"{format_pkr(high_end)}). This estimate works out to "
    f"**{format_pkr(result['price'] / size)} per {unit}**."
)

# What moved the estimate
st.subheader("What moved this estimate")
try:
    with st.spinner("Explaining..."):
        values, expected = explain_one(forest(family), explainer(family), result["matrix"])
        table, gap = driver_table(
            values, list(result["matrix"].columns), expected, result["log_price"]
        )
except (ImportError, ValueError) as problem:
    st.caption("The explanation is not available: " + str(problem))
else:
    shown = table[table["effect_percent"].abs() >= 0.5].head(6).copy()
    if gap > 0.001:
        st.caption("The explanation is hidden because it does not match the estimate.")
    elif shown.empty:
        st.caption("No single detail moves this estimate by more than 1 percent.")
    else:
        signs = ["+" if value > 0 else "-" for value in shown["effect_percent"]]
        percents = [format_half_up(abs(value), 0) for value in shown["effect_percent"]]
        shown["name"] = [
            f"{driver}  {sign}{percent}%"
            for driver, sign, percent in zip(shown["driver"], signs, percents, strict=True)
        ]
        shown["direction"] = [
            "Raises the estimate" if value > 0 else "Lowers the estimate"
            for value in shown["effect_percent"]
        ]
        # Name the order: the biggest effect comes first
        names = shown["name"].tolist()
        base = alt.Chart(shown).encode(
            y=alt.Y(
                "name:N", sort=names, title=None,
                axis=alt.Axis(labelLimit=220, labelFontSize=13, labelPadding=8, ticks=False,
                              domain=False, labelColor="#14232B"),
            ),
            x=alt.X("effect_percent:Q", axis=None),
        )
        bars = base.mark_bar(cornerRadius=3).encode(
            color=alt.Color(
                "direction:N",
                scale=alt.Scale(
                    domain=["Raises the estimate", "Lowers the estimate"],
                    range=["#0B5563", "#C2601A"],
                ),
                legend=alt.Legend(title=None, orient="bottom", direction="vertical"),
            ),
            tooltip=[alt.Tooltip("name:N", title="Detail")],
        )
        zero = alt.Chart(pd.DataFrame({"x": [0.0]})).mark_rule(color="#8A9A9F").encode(x="x:Q")
        chart = (
            (bars + zero)
            .properties(
                height=34 * len(shown), padding={"left": 0, "right": 8, "top": 0, "bottom": 0}
            )
            .configure_view(stroke=None)
        )
        st.altair_chart(chart, width="stretch")
        st.caption(
            "Each bar shows how much one detail moves the estimate compared with an average "
            "listing of this kind. It shows how the model reasons, not what causes prices."
        )

st.caption(
    "Based on asking prices in listings of 8 December 2026, not final sale prices. The estimate "
    "uses the centre of the chosen area, not the exact street. Rent is assumed to be monthly. "
    "The model can be wrong, so use the estimate as a starting point."
)
