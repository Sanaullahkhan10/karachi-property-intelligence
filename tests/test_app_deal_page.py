"""Run the deal checker page without a browser and check the main paths."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app_data import load_table

PAGE = str(Path(__file__).resolve().parents[1] / "app" / "views" / "deal_checker.py")
MODELS = Path(__file__).resolve().parents[1] / "models"

# The page needs the three saved forests, which are not committed yet
pytestmark = pytest.mark.skipif(
    len(list(MODELS.glob("*_forest.joblib"))) < 3, reason="saved forests are missing"
)


def start_page():
    return AppTest.from_file(PAGE, default_timeout=60).run()


def by_label(items, text):
    """The first widget whose label starts with this text."""
    return next(item for item in items if item.label.startswith(text))


def verdict_texts(app):
    return [box.value for box in [*app.info, *app.success, *app.warning]]


def test_page_loads_with_a_verdict_and_three_numbers():
    app = start_page()
    assert not app.exception
    assert len(app.metric) == 3
    assert any("similar listings" in text for text in verdict_texts(app))


def test_every_purpose_and_type_runs():
    app = start_page()
    prices = load_table("area_price_stats_2026.csv")
    for purpose, type_group in prices[["purpose", "type_group"]].drop_duplicates().values:
        by_label(app.segmented_control, "I want to").set_value(purpose).run()
        by_label(app.selectbox, "Property type").set_value(type_group).run()
        assert not app.exception
        assert len(app.metric) == 3


def test_a_very_low_and_a_very_high_price():
    app = start_page()
    box = by_label(app.number_input, "Asking")
    box.set_value(box.min).run()
    assert any("lower than most" in text for text in verdict_texts(app))
    box = by_label(app.number_input, "Asking")
    box.set_value(box.max).run()
    assert any("higher than most" in text for text in verdict_texts(app))


def test_price_starts_at_the_typical_price_of_the_chosen_area():
    app = start_page()
    prices = load_table("area_price_stats_2026.csv")
    type_group = by_label(app.selectbox, "Property type").value
    groups = prices[(prices["purpose"] == "sale") & (prices["type_group"] == type_group)]
    second_area = sorted(groups["area"])[1]
    by_label(app.selectbox, "Area").set_value(second_area).run()
    assert not app.exception
    typical = float(groups[groups["area"] == second_area]["median_price_pkr"].iloc[0])
    expected = max(round(typical / 10_000_000, 2), 0.01)
    assert abs(by_label(app.number_input, "Asking").value - expected) < 0.011