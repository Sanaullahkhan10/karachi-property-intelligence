"""Run the app without a browser and check the pages and filters."""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app_data import load_table

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def start_app():
    return AppTest.from_file(APP, default_timeout=30).run()


def choose(app, label, value):
    """Pick a value in the segmented control with this label and run the app again."""
    control = next(item for item in app.segmented_control if item.label == label)
    control.set_value(value).run()


def test_every_filter_combination_loads():
    app = start_app()
    assert len(app.metric) == 5
    prices = load_table("area_price_stats_2026.csv")
    for purpose, type_group in prices[["purpose", "type_group"]].drop_duplicates().values:
        choose(app, "Purpose", purpose)
        app.selectbox[0].set_value(type_group).run()
        for unit in ["sq yd", "sq ft"]:
            choose(app, "Area unit", unit)
            for order in ["Highest", "Lowest"]:
                choose(app, "Order", order)
                assert not app.exception


def test_property_type_is_kept_when_purpose_changes():
    app = start_app()
    app.selectbox[0].set_value("house").run()
    choose(app, "Purpose", "rent")
    assert app.selectbox[0].value == "house"


def test_type_without_rent_data_falls_back_to_the_first_type():
    app = start_app()
    app.selectbox[0].set_value("plot").run()
    choose(app, "Purpose", "rent")
    assert not app.exception
    assert app.selectbox[0].value == "flat"


def test_chart_names_its_bar_order_after_a_filter_change():
    app = start_app()
    app.selectbox[0].set_value("plot").run()
    spec = json.loads(app.get("vega_lite_chart")[0].proto.spec)
    order = spec["layer"][0]["encoding"]["y"]["sort"]
    prices = load_table("area_price_stats_2026.csv")
    plots = prices[(prices["purpose"] == "sale") & (prices["type_group"] == "plot")]
    highest = plots.sort_values(["median_price_per_sq_yd", "area"], ascending=[False, True])
    assert order == highest["area"].head(10).tolist()
