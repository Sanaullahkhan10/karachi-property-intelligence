"""Tests for the budget explorer page: JavaScript logic (needs Node.js) and page files."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


def test_budget_javascript_logic_passes_in_node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed here")
    script = ROOT / "tests" / "js" / "budget_logic_test.js"
    result = subprocess.run(
        [node, str(script)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_budget_page_links_point_to_files_that_exist():
    html = (SITE / "budget.html").read_text(encoding="utf-8")
    links = re.findall(r'(?:src|href)=\"([^\"]+)\"', html)
    assert links
    for link in links:
        if link.startswith(("http://", "https://", "data:", "#")):
            continue
        assert (SITE / link).exists(), "Missing file for link: " + link


def test_both_pages_have_the_same_menu():
    for name in ["index.html", "budget.html"]:
        html = (SITE / name).read_text(encoding="utf-8")
        assert 'href="index.html"' in html and 'href="budget.html"' in html
        assert html.count('aria-current="page"') == 1


def test_budget_page_scripts_load_in_order():
    html = (SITE / "budget.html").read_text(encoding="utf-8")
    order = [
        html.index("js/khi_logic.js"),
        html.index("js/budget_logic.js"),
        html.index("js/budget_page.js"),
    ]
    assert order == sorted(order)


def test_budget_page_never_offers_marla_or_kanal():
    # Marla and Kanal are never converted by guessing: only sq yd and sq ft are offered.
    html = (SITE / "budget.html").read_text(encoding="utf-8").lower()
    assert "marla" not in html
    assert "kanal" not in html


def test_budget_page_text_has_no_roman_urdu_markers():
    text = ""
    for name in ["budget.html", "js/budget_page.js", "js/budget_logic.js"]:
        text += (SITE / name).read_text(encoding="utf-8").lower()
    for word in ["hai", "nahi", "kya", "mein", "ghar"]:
        assert re.search(r"\b" + word + r"\b", text) is None, (
            "Possible Roman Urdu in the page: " + word
        )
