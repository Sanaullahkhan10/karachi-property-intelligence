"""Tests for the compare page: JavaScript logic (needs Node.js) and page files."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PAGES = ["index.html", "budget.html", "rent-or-buy.html", "compare.html"]
NEW_FILES = ["compare.html", "js/compare_logic.js", "js/compare_page.js"]


def test_compare_javascript_logic_passes_in_node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed here")
    script = ROOT / "tests" / "js" / "compare_logic_test.js"
    result = subprocess.run(
        [node, str(script)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_compare_page_links_point_to_files_that_exist():
    html = (SITE / "compare.html").read_text(encoding="utf-8")
    links = re.findall(r'(?:src|href)="([^"]+)"', html)
    assert links
    for link in links:
        if link.startswith(("http://", "https://", "data:", "#")):
            continue
        assert (SITE / link).exists(), "Missing file for link: " + link
    assert (SITE / "data" / "map_data.json").exists()


def test_all_four_pages_have_the_same_menu():
    for name in PAGES:
        html = (SITE / name).read_text(encoding="utf-8")
        for target in PAGES:
            assert 'href="' + target + '"' in html, name + " has no link to " + target
        assert html.count('aria-current="page"') == 1, name


def test_compare_scripts_load_in_order_and_are_local():
    html = (SITE / "compare.html").read_text(encoding="utf-8")
    sources = re.findall(r'<script[^>]+src="([^"]+)"', html)
    assert sources == ["js/khi_logic.js", "js/compare_logic.js", "js/compare_page.js"]


def test_compare_page_never_offers_marla_or_kanal():
    html = (SITE / "compare.html").read_text(encoding="utf-8").lower()
    assert "marla" not in html
    assert "kanal" not in html


def test_compare_page_text_has_no_roman_urdu_markers():
    text = ""
    for name in NEW_FILES:
        text += (SITE / name).read_text(encoding="utf-8").lower()
    for word in ["hai", "nahi", "kya", "mein", "ghar"]:
        assert re.search(r"\b" + word + r"\b", text) is None, (
            "Possible Roman Urdu in the page: " + word
        )
