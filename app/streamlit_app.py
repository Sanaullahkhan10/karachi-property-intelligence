"""KHI Atlas: entry point of the Streamlit app."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

st.set_page_config(page_title="KHI Atlas", page_icon=":material/map:", layout="wide")

page = st.navigation(
    [
        st.Page("views/overview.py", title="Overview", icon=":material/dashboard:", default=True),
        st.Page("views/estimator.py", title="Price estimator", icon=":material/calculate:"),
        st.Page("views/deal_checker.py", title="Deal checker", icon=":material/fact_check:"),
        st.Page("views/area_finder.py", title="Area finder", icon=":material/travel_explore:"),
        st.Page("views/insights.py", title="Market insights", icon=":material/insights:"),
        st.Page("views/methods.py", title="Methods & model card", icon=":material/menu_book:"),
    ]
)

st.sidebar.markdown("### KHI Atlas")
st.sidebar.caption("Real estate intelligence for Karachi")
st.sidebar.caption(
    "Asking prices from a listing snapshot of 2026-12-08, not sale prices. "
    "The license of this snapshot is unverified. Rent is assumed to be monthly."
)

st.sidebar.page_link(
    "https://sanaullahkhan10.github.io/karachi-property-intelligence/",
    label="Public showcase (map and budget tools)",
    icon=":material/open_in_new:",
)
page.run()
