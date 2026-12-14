"""Deal checker page: is an asking price low, usual or high for similar listings?"""
import streamlit as st

from app_data import SQ_FT_PER_SQ_YD, TYPE_LABELS, format_pkr, load_table
from deal_utils import (
    MAX_PRICE_PKR,
    POSITION_TEXT,
    PRICE_UNITS,
    VERDICT_TEXT,
    deal_verdict,
    gap_percent,
    price_position,
    to_pkr,
)
from estimator_utils import (
    TYPICAL_ERROR_PERCENT,
    load_forest,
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
ROOM_OPTIONS = list(range(1, 11))
MAX_SIZE_SQ_YD = 5000  # same limit as the area size flag in the cleaning stages
LEVEL = "80"  # the likely range: about 80 in 100 similar listings


@st.cache_data
def tables():
    return load_table("area_price_stats_2026.csv"), load_table("area_pins_2026.csv")


@st.cache_resource
def forest(family):
    return load_forest(family, read_json("model_manifest.json"))


def choice(label, options, key, default=None):
    """Select box with a Not sure choice first: the model accepts missing answers."""
    choices = [None, *options]
    index = choices.index(default) if default in choices else 0
    return st.selectbox(
        label, choices, index=index, key=key,
        format_func=lambda value: "Not sure" if value is None else str(value),
    )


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
st.title("Deal checker")
st.caption(
    "Found a home or plot you like? Enter the details and the price in the advert. "
    "You will see if the price is low, usual or high for similar listings in Karachi."
)

# Step 1: what and where
purpose = st.segmented_control(
    "I want to", ["sale", "rent"], default="sale", required=True, format_func=PURPOSE_LABELS.get,
    key="deal_purpose", width="content",
)
available = set(prices.loc[prices["purpose"] == purpose, "type_group"])
types = [name for name in TYPE_LABELS if name in available]
if st.session_state.get("deal_type") not in types:
    st.session_state["deal_type"] = types[0]
type_group = st.selectbox(
    "Property type", types, format_func=TYPE_LABELS.get, key="deal_type", width=220
)
groups = prices[(prices["purpose"] == purpose) & (prices["type_group"] == type_group)]
area_names = sorted(groups["area"])
if st.session_state.get("deal_area") not in area_names:
    # Start with the area that has the most listings
    st.session_state["deal_area"] = groups.sort_values("listings", ascending=False)["area"].iloc[0]
area = st.selectbox("Area", area_names, key="deal_area")
group = groups[groups["area"] == area].iloc[0]
pin = pins[pins["area"] == area]
if pin.empty:
    st.error("This area has no map point, so it cannot be checked.")
    st.stop()
pin = pin.iloc[0]

# Step 2: size
default_unit = "sq ft" if type_group == "flat" else "sq yd"
unit = st.segmented_control(
    "Size unit", ["sq ft", "sq yd"], default=default_unit, required=True,
    key="deal_unit_" + type_group, width="content",
)
per_unit = SQ_FT_PER_SQ_YD if unit == "sq ft" else 1
largest = MAX_SIZE_SQ_YD * per_unit
typical_size = min(max(1, int(float(group["median_area_sq_yd"]) * per_unit + 0.5)), largest)
size = st.number_input(
    f"Size ({unit})", min_value=1, max_value=largest, value=typical_size, step=1,
    key=f"deal_size_{purpose}_{type_group}_{area}_{unit}",
    help="The size starts at the typical size of this area. Change it to the size in the advert.",
)

# Step 3: details
commercial = False
bedrooms = bathrooms = None
if type_group == "plot":
    use = st.segmented_control(
        "Plot use", ["Residential", "Commercial"], default="Residential", required=True,
        key="deal_plot_use", width="content",
    )
    commercial = use == "Commercial"
else:
    left, right = st.columns(2)
    with left:
        bedrooms = choice("Bedrooms", ROOM_OPTIONS, "deal_beds", default=3)
    with right:
        bathrooms = choice("Bathrooms", ROOM_OPTIONS, "deal_baths", default=3)
    st.caption(
        "Floor, building age and parking are left out here. "
        "Use the Price estimator for a closer estimate."
    )

# Step 4: the price in the advert
what = "monthly rent" if purpose == "rent" else "asking price"
price_unit = st.segmented_control(
    "Price unit", list(PRICE_UNITS), default="Crore" if purpose == "sale" else "Lakh",
    required=True, key="deal_price_unit_" + purpose, width="content",
)
factor = PRICE_UNITS[price_unit]
top = MAX_PRICE_PKR / factor
typical_price = round(float(group["median_price_pkr"]) / factor, 2)
amount = st.number_input(
    f"Asking {'rent per month' if purpose == 'rent' else 'price'} ({price_unit})",
    min_value=0.01, max_value=top, value=min(max(typical_price, 0.01), top), step=0.05,
    format="%.2f", key=f"deal_price_{purpose}_{type_group}_{area}_{price_unit}",
    help="Starts at the typical price of this area. Change it to the price in the advert.",
)
asking = to_pkr(amount, price_unit)
st.caption(f"That is {format_pkr(asking)}.")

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
    "floor": None,
    "age_years": None,
    "parking": None,
    "furnished": False,
    "off_plan": False,
    "years_to_completion": None,
    "commercial": commercial,
}
try:
    with st.spinner("Checking..."):
        result = run_estimate(
            forest(family), family, manifest, config, details,
            float(pin["latitude"]), float(pin["longitude"]), status, LEVEL,
        )
except (KeyError, ValueError) as problem:
    st.error("The check could not be made: " + str(problem))
    st.stop()

# Result
verdict = deal_verdict(asking, result["low"], result["high"])
gap = gap_percent(asking, result["price"])
if abs(gap) < 0.5:
    gap_text = "About the same"
else:
    gap_text = f"{format_half_up(abs(gap), 0)} percent " + ("higher" if gap > 0 else "lower")
headline, explanation = VERDICT_TEXT[verdict]
show_verdict = {"below": st.info, "inside": st.success, "above": st.warning}[verdict]
st.divider()
show_verdict(f"**{headline}** {explanation}")
first, second, third = st.columns(3)
first.metric("Rent in the advert" if purpose == "rent" else "Price in the advert",
             format_pkr(asking), border=True)
second.metric(f"Estimated {what}", format_pkr(result["price"]), border=True)
third.metric("Difference", gap_text, border=True)
st.markdown(
    f"Most listings like this ask between **{format_pkr(result['low'])}** and "
    f"**{format_pkr(result['high'])}** (about {LEVEL} in 100)."
)
if status == "checked":
    miss = format_half_up(TYPICAL_ERROR_PERCENT[family], 0)
    st.caption(
        "When the estimate was tested on areas it had not seen, its typical miss was about "
        f"{miss} percent."
    )
else:
    st.caption("Commercial plots are harder to price, so the range is wider.")
note = size_note(size_sq_yd, float(group["median_area_sq_yd"]))
if note:
    st.info(note)

# The same price against listings of this area (commercial plots have no area reference)
if not commercial:
    middle = float(group["median_price_per_sq_yd"]) / per_unit
    low_end = float(group["p25_price_per_sq_yd"]) / per_unit
    high_end = float(group["p75_price_per_sq_yd"]) / per_unit
    ask_per_unit = asking / size_sq_yd / per_unit
    position = price_position(
        asking / size_sq_yd, float(group["p25_price_per_sq_yd"]),
        float(group["median_price_per_sq_yd"]), float(group["p75_price_per_sq_yd"]),
    )
    st.markdown(
        f"In {area}, {TYPE_LABELS[type_group].lower()} listings for {purpose} usually ask "
        f"about **{format_pkr(middle)} per {unit}** (the middle half ask between {format_pkr(low_end)} "
        f"and {format_pkr(high_end)}). This advert asks **{format_pkr(ask_per_unit)} per {unit}**, "
        f"which is {POSITION_TEXT[position]}"
    )
    st.caption(
        f"The price per {unit} usually falls as the size grows, "
        "so this is a rough guide for very large or very small sizes."
    )

st.caption(
    "This is a second opinion from asking prices in listings, not a valuation. "
    "It cannot see the condition, the papers or the exact street. Check these yourself."
)