"""Every showcase page must link to the live Streamlit app in its footer."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted((ROOT / "site").glob("*.html"))
APP_URL = "https://khi-atlas.streamlit.app/"


def test_all_four_pages_are_checked():
    assert len(PAGES) == 4


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_footer_links_to_streamlit_app(page):
    text = page.read_text(encoding="utf-8")
    footer = text.split('<footer class="site-footer">')[1].split("</footer>")[0]
    assert APP_URL in footer