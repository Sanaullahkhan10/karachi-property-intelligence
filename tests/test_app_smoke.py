"""Run the app without a browser and check that the pages load."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def test_overview_loads_and_reacts_to_rent():
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert not app.exception
    assert len(app.metric) == 5
    app.radio[0].set_value("rent").run()
    assert not app.exception
