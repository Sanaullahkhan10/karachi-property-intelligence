"""Tests for the rent or buy page: JavaScript logic (needs Node.js), page files and data."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from export_site_rent_buy import ALLOWED_FIELDS, BLOCKED_TEXT

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PAGES = ["index.html", "budget.html", "rent-or-buy.html"]
NEW_FILES = ["rent-or-buy.html", "js/rent_buy_logic.js", "js/rent_buy_page.js"]


def read_groups():
    data = json.loads((SITE / "data" / "rent_buy_data.json").read_text(encoding="utf-8"))
    return data["meta"], data["groups"]


def test_rent_buy_javascript_logic_passes_in_node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed here")
    script = ROOT / "tests" / "js" / "rent_buy_logic_test.js"
    result = subprocess.run(
        [node, str(script)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_rent_buy_page_links_point_to_files_that_exist():
    html = (SITE / "rent-or-buy.html").read_text(encoding="utf-8")
    links = re.findall(r'(?:src|href)="([^"]+)"', html)
    assert links
    for link in links:
        if link.startswith(("http://", "https://", "data:", "#")):
            continue
        assert (SITE / link).exists(), "Missing file for link: " + link
    assert (SITE / "data" / "rent_buy_data.json").exists()


def test_all_pages_have_the_same_menu():
    for name in PAGES:
        html = (SITE / name).read_text(encoding="utf-8")
        for target in PAGES:
            assert 'href="' + target + '"' in html, name + " has no link to " + target
        assert html.count('aria-current="page"') == 1, name


def test_rent_buy_scripts_load_in_order():
    html = (SITE / "rent-or-buy.html").read_text(encoding="utf-8")
    order = [
        html.index("js/khi_logic.js"),
        html.index("js/budget_logic.js"),
        html.index("js/rent_buy_logic.js"),
        html.index("js/rent_buy_page.js"),
    ]
    assert order == sorted(order)


def test_page_data_has_only_allowed_fields_and_plain_text():
    meta, groups = read_groups()
    assert groups
    assert meta["few_below"] == 20
    assert meta["group_count"] == len(groups)
    for group in groups:
        assert sorted(group) == sorted(ALLOWED_FIELDS)
        assert group["type"] != "plot"
        assert group["sale_listings"] >= meta["min_per_side"]
        assert group["rent_listings"] >= meta["min_per_side"]
        for blocked in BLOCKED_TEXT:
            assert blocked not in group["area"].lower()


def test_page_data_matches_the_yield_table():
    # The yield in the table is 12 x rent / price x 100: the page uses the same medians.
    _, groups = read_groups()
    table = pd.read_csv(ROOT / "data" / "processed" / "area_yield_2026.csv")
    expected = {}
    for row in table.itertuples():
        expected[(row.area, row.type_group)] = row.gross_yield_percent
    for group in groups:
        key = (group["area"], group["type"])
        assert key in expected, "Not in the yield table: " + str(key)
        yield_percent = 1200 * group["rent_per_sq_yd"] / group["sale_per_sq_yd"]
        assert abs(yield_percent - expected[key]) < 0.02, str(key)


def test_rent_buy_page_never_offers_marla_or_kanal():
    html = (SITE / "rent-or-buy.html").read_text(encoding="utf-8").lower()
    assert "marla" not in html
    assert "kanal" not in html


def test_rent_buy_page_text_has_no_roman_urdu_markers():
    text = ""
    for name in NEW_FILES:
        text += (SITE / name).read_text(encoding="utf-8").lower()
    for word in ["hai", "nahi", "kya", "mein", "ghar"]:
        assert re.search(r"\b" + word + r"\b", text) is None, (
            "Possible Roman Urdu in the page: " + word
        )
