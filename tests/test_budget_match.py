"""The budget explorer (JavaScript) must give the same list as the recommender (Python)."""

import json
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from format_utils import round_half_up
from recommender import recommend_areas

ROOT = Path(__file__).resolve().parents[1]
MAP_DATA = ROOT / "site" / "data" / "map_data.json"
DUMP = ROOT / "tests" / "js" / "budget_dump.js"

# (purpose, type, budget in PKR, size in sq yd or None)
CASES = [
    ("sale", "flat", 30_000_000, None),
    ("sale", "flat", 12_000_000, None),
    ("sale", "house", 60_000_000, 240),
    ("sale", "plot", 20_000_000, None),
    ("sale", "plot", 9_000_000, 120),
    ("rent", "flat", 150_000, None),
    ("rent", "house", 400_000, 500),
    ("rent", "portion", 250_000, None),
    ("sale", "flat", 5_000_000, None),
]


def profiles_from_map_data():
    """Turn the published map data into the profile columns the recommender reads."""
    groups = json.loads(MAP_DATA.read_text(encoding="utf-8"))["groups"]
    rows = []
    for group in groups:
        rows.append(
            {
                "area": group["area"],
                "purpose": group["purpose"],
                "type_group": group["type"],
                "listings": group["listings"],
                "median_area_sq_yd": group["size_sq_yd"],
                "p25_price_per_sq_yd": group["low_sq_yd"],
                "median_price_per_sq_yd": group["price_sq_yd"],
                "p75_price_per_sq_yd": group["high_sq_yd"],
                "dist_centre_km": group["centre_km"],
                "gross_yield_percent": float("nan"),
                "yield_quality": None,
                "growth_ratio": float("nan"),
                "growth_confidence": None,
                "growth_scope": None,
                "growth_place": None,
            }
        )
    return pd.DataFrame(rows)


@pytest.mark.parametrize("purpose,type_group,budget,size", CASES)
def test_javascript_list_matches_python_list(purpose, type_group, budget, size):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed here")
    command = [node, str(DUMP), str(MAP_DATA), purpose, type_group, str(budget)]
    if size is not None:
        command.append(str(size))
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    js_rows = json.loads(result.stdout)

    python_rows = recommend_areas(
        profiles_from_map_data(), purpose, type_group, budget, size, top_n=10_000
    )
    assert len(js_rows) == len(python_rows)
    for js_row, py_row in zip(js_rows, python_rows.to_dict("records"), strict=True):
        assert js_row["area"] == py_row["area"]
        assert js_row["fit"] == py_row["budget_fit"]
        assert js_row["size"] == pytest.approx(py_row["size_used_sq_yd"])
        assert js_row["low"] == round_half_up(py_row["price_low_pkr"], 0)
        assert js_row["mid"] == round_half_up(py_row["price_mid_pkr"], 0)
        assert js_row["high"] == round_half_up(py_row["price_high_pkr"], 0)
        assert js_row["near"] == py_row["near_budget_estimate"]


def test_cases_are_not_empty():
    # A case with no areas would pass without comparing anything.
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is not installed here")
    result = subprocess.run(
        [node, str(DUMP), str(MAP_DATA), "sale", "flat", "30000000"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert len(json.loads(result.stdout)) > 5
