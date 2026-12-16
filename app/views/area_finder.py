"""Area finder page: which areas fit a budget, and which areas are similar."""
import streamlit as st

from app_data import SQ_FT_PER_SQ_YD, TYPE_LABELS, format_pkr, load_table
from area_search import OK, search_areas, search_parsed
from deal_utils import CRORE, LAKH
from finder_utils import STYLE, card_html, need_labels, similar_html, size_text
from format_utils import round_half_up
from query_parser import ParsedQuery
from similar_areas import find_similar_areas

UNITS = {"sale": {"Lakh": LAKH, "Crore": CRORE}, "rent": {"Thousand": 1000, "Lakh": LAKH}}
DEFAULTS = {"sale": ("Crore", 2.0), "rent": ("Thousand", 60.0)}
PURPOSE_LABELS = {"sale": "Buy", "rent": "Rent"}


@st.cache_data
def profile_table():
    return load_table("area_profiles_2026.csv")


def form_search(profiles):
    """Read the option widgets and search. Returns None until there is a budget."""
    purpose = st.segmented_control(
        "I want to", ["sale", "rent"], default="sale", required=True,
        format_func=PURPOSE_LABELS.get, key="finder_purpose",
    )
    rows = profiles[profiles["purpose"] == purpose]
    types = [name for name in TYPE_LABELS if name in set(rows["type_group"])]
    if st.session_state.get("finder_type") not in types:
        st.session_state["finder_type"] = types[0]
    type_group = st.selectbox(
        "Property type", types, format_func=TYPE_LABELS.get, key="finder_type"
    )
    default_unit, default_amount = DEFAULTS[purpose]
    left, right = st.columns([2, 1])
    unit = right.selectbox(
        "Unit", list(UNITS[purpose]), index=list(UNITS[purpose]).index(default_unit),
        key="finder_unit_" + purpose,
    )
    label = "Most you can pay a month" if purpose == "rent" else "Most you can pay"
    amount = left.number_input(
        label, min_value=0.1, max_value=10000.0, value=default_amount, step=1.0,
        key="finder_amount_" + purpose,
    )
    size_unit = "sq ft" if type_group == "flat" else "sq yd"
    size = st.number_input(
        f"Size you want in {size_unit} (optional)", min_value=20.0, max_value=45000.0,
        value=None, step=10.0, key="finder_size_" + size_unit,
        help="Leave empty to use the usual size of each area.",
    )
    group = rows[rows["type_group"] == type_group]
    places = st.multiselect(
        "Only look in these places (optional)", sorted(group["area_root"].dropna().unique()),
        key=f"finder_places_{purpose}_{type_group}",
    )
    labels = need_labels(purpose)
    needs = st.pills(
        "What matters to you? (optional)", list(labels), selection_mode="multi",
        format_func=labels.get, key="finder_needs_" + purpose,
    )
    if amount is None:
        st.info("Enter the most you can pay.")
        return None
    if size is not None and size_unit == "sq ft":
        size = size / SQ_FT_PER_SQ_YD
    parsed = ParsedQuery(
        purpose=purpose, type_group=type_group,
        budget_pkr=int(round_half_up(amount * UNITS[purpose][unit], 0)), size_sq_yd=size,
        needs=list(needs), places=places,
        areas=list(group.loc[group["area_root"].isin(places), "area"]),
    )
    return search_parsed(parsed, profiles, top_n=15)


def text_search(profiles):
    """Read one sentence and search. Returns None until something is typed."""
    text = st.text_input(
        "Describe what you want", key="finder_text",
        placeholder="buy a flat under 2 crore in Clifton",
    )
    if not text.strip():
        st.caption(
            "Say buy or rent, the property type and your budget. "
            "Example: rent a portion under 60 thousand near the centre."
        )
        return None
    return search_areas(text, profiles, top_n=15)


profiles = profile_table()
st.html(
    "<style>[data-testid='stMainBlockContainer']{padding-top:3.5rem}"
    "@media(max-width:640px){h1{font-size:2rem!important}}</style>"
)
st.title("Area finder")
st.caption("Tell us your budget and see which Karachi areas have listings that fit it.")
mode = st.segmented_control(
    "Search by", ["Options", "A sentence"], default="Options", required=True, key="finder_mode"
)
search = form_search(profiles) if mode == "Options" else text_search(profiles)
if search is None:
    st.stop()

if search.status != OK:
    st.warning(search.message)
for note in search.notes:
    # Words we could not use must be easy to see, so they get a box
    show = st.info if note in search.parsed.warnings else st.caption
    show(note[0].upper() + note[1:] + ".")
if search.status != OK:
    st.stop()

parsed = search.parsed
budget = parsed.budget_pkr
period = " a month" if parsed.purpose == "rent" else ""
size_part = ""
if parsed.size_sq_yd:
    size_part = ", size " + size_text(parsed.size_sq_yd, parsed.type_group)
searched = search.searched
if len(parsed.places) > 3:
    # A long list of place names is hard to read on a phone
    searched = f"{len(parsed.areas)} areas in {len(parsed.places)} chosen places"
st.subheader("Areas that fit your budget")
st.markdown(
    f"{PURPOSE_LABELS[parsed.purpose]}: {TYPE_LABELS[parsed.type_group]}, up to "
    f"**{format_pkr(budget)}**{period}{size_part}. Searched {searched}."
)
more = len(search.results) > 6 and st.toggle("Show more areas", key="finder_more")
shown = search.results.head(15 if more else 6).merge(
    profiles.loc[
        (profiles["purpose"] == parsed.purpose) & (profiles["type_group"] == parsed.type_group),
        ["area", "yield_sale_listings", "yield_rent_listings"],
    ],
    on="area", how="left",
)
top = max(shown["price_high_pkr"].max(), budget) * 1.05
cards = "".join(
    card_html(row, budget, top, parsed.purpose, parsed.type_group)
    for _, row in shown.iterrows()
)
st.html(
    STYLE + '<p class="key">Bar: usual price range of the area. Dark line: middle price. '
    '<b>Orange line: your budget.</b></p><div class="areas">' + cards + "</div>"
)

st.subheader("Similar areas")
chosen = st.selectbox("Find areas like", list(shown["area"]), key="finder_like")
try:
    similar = find_similar_areas(profiles, parsed.purpose, parsed.type_group, chosen)
except ValueError:
    similar = None
if similar is None or similar.empty:
    st.info("There is no similar area to show for this one.")
else:
    st.caption(
        "Alike in price per sq yd, usual size and distance from the middle point of all listings. "
        "Not filtered by your budget."
    )
    st.html(similar_html(similar))

with st.expander("How to read these results"):
    st.markdown(
        "- **Usual price** is the middle half of asking prices per sq yd, times the size.\n"
        "- **Listings close to your budget** (70 to 100 percent of it) is an estimate, "
        "not a live count.\n"
        "- Areas are ordered by that estimate. What matters to you adds to the order.\n"
        "- Only areas with enough listings appear. Blocks of one society can appear together.\n"
        "- Very large or small sizes are less reliable. This is a guide, not advice to buy."
    )
