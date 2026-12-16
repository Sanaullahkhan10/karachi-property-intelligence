"""Run the area finder page without a browser, and check its wording helpers."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app_data import load_table
from finder_utils import growth_text, near_text, need_labels, similar_html

PAGE = str(Path(__file__).resolve().parents[1] / "app" / "views" / "area_finder.py")


def start_page():
    return AppTest.from_file(PAGE, default_timeout=60).run()


def by_label(items, text):
    return next(item for item in items if item.label.startswith(text))


def html_text(app):
    return " ".join(item.proto.body for item in app.get("html"))


def test_page_loads_with_result_cards():
    app = start_page()
    assert not app.exception
    assert 'class="track"' in html_text(app)


def test_every_purpose_and_type_runs():
    app = start_page()
    profiles = load_table("area_profiles_2026.csv")
    for purpose, type_group in profiles[["purpose", "type_group"]].drop_duplicates().values:
        by_label(app.segmented_control, "I want to").set_value(purpose).run()
        by_label(app.selectbox, "Property type").set_value(type_group).run()
        assert not app.exception


def test_a_tiny_budget_gives_a_clear_message():
    app = start_page()
    by_label(app.number_input, "Most you can pay").set_value(0.1).run()
    assert not app.exception
    assert any("below the lowest" in box.value for box in app.warning)


def test_sentence_search_and_missing_details():
    app = start_page()
    by_label(app.segmented_control, "Search by").set_value("A sentence").run()
    app.text_input[0].set_value("rent a flat under 80 thousand").run()
    assert not app.exception
    assert 'class="track"' in html_text(app)
    app.text_input[0].set_value("a flat please").run()
    assert any("Please add" in box.value for box in app.warning)


def test_wording_helpers():
    assert near_text(1).startswith("About 1 listing ")
    assert "yield" not in need_labels("rent")
    row = {"growth_ratio": 2.0, "growth_scope": "parent area", "growth_place": "Town A",
           "growth_confidence": "low"}
    assert growth_text(row, "sale") == (
        "Asking prices across Town A are 2.0 times the 2018-19 level (uncertain)"
    )


def test_similar_cards_escape_names_and_mark_loose_matches():
    rows = load_table("area_profiles_2026.csv").head(1).copy()
    rows["area"] = "<x>"
    rows["price_vs_target_pct"] = 12.0
    rows["similarity"] = 40.0
    text = similar_html(rows)
    assert "&lt;x&gt;" in text and "Loose match" in text and "12% more" in text


def test_summary_line_reads_well_for_the_other_type():
    app = start_page()
    by_label(app.selectbox, "Property type").set_value("other").run()
    by_label(app.number_input, "Most you can pay").set_value(100.0).run()
    assert any(item.value.startswith("Buy: Other, up to") for item in app.markdown)


def test_one_chosen_place_only():
    app = start_page()
    by_label(app.number_input, "Most you can pay").set_value(100.0).run()
    app.multiselect[0].set_value(["Clifton"]).run()
    assert any("under Clifton." in item.value for item in app.markdown)


def test_ignored_marla_size_is_shown_clearly():
    app = start_page()
    by_label(app.segmented_control, "Search by").set_value("A sentence").run()
    app.text_input[0].set_value("5 marla house for sale 2 crore").run()
    assert any("Marla" in box.value for box in app.info)
