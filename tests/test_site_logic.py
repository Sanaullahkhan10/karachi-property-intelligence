"""Tests for the public page: JavaScript logic (needs Node.js) and page files."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


def test_javascript_logic_passes_in_node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed here")
    script = ROOT / "tests" / "js" / "site_logic_test.js"
    result = subprocess.run(
        [node, str(script)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_page_links_point_to_files_that_exist():
    html = (SITE / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'(?:src|href)="([^"]+)"', html)
    assert links
    for link in links:
        if link.startswith(("http://", "https://", "data:", "#")):
            continue
        assert (SITE / link).exists(), "Missing file for link: " + link
    assert (SITE / "data" / "map_data.json").exists()


def test_library_links_use_an_exact_version():
    html = (SITE / "index.html").read_text(encoding="utf-8")
    library_links = re.findall(r'"(https://cdn\.[^"]+)"', html)
    assert library_links
    for link in library_links:
        assert re.search(r"@\d+\.\d+\.\d+/", link), "Version is not pinned: " + link


def test_page_text_has_no_roman_urdu_markers():
    # A small guard for the rule: plain English only on the public page.
    text = ""
    for name in ["index.html", "js/map_page.js", "js/khi_logic.js"]:
        text += (SITE / name).read_text(encoding="utf-8").lower()
    for word in ["hai", "nahi", "kya", "mein", "ghar"]:
        assert re.search(r"\b" + word + r"\b", text) is None, (
            "Possible Roman Urdu in the page: " + word
        )
