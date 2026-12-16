"""Smoke test: every app page must run without an exception."""

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
PAGES = sorted((ROOT / "app" / "views").glob("*.py"))


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_page_runs(page):
    app = AppTest.from_file(str(page), default_timeout=60)
    app.run()
    assert not app.exception, [e.message for e in app.exception]


def test_main_app_runs_and_links_to_showcase():
    """The main app starts and its sidebar links to the public showcase."""
    source = (ROOT / "app" / "streamlit_app.py").read_text(encoding="utf-8")
    assert "https://sanaullahkhan10.github.io/karachi-property-intelligence/" in source
    app = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60)
    app.run()
    assert not app.exception, [e.message for e in app.exception]
