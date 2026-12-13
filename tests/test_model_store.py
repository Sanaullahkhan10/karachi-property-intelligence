import hashlib

import pandas as pd

from model_store import category_values, file_sha256, max_gap


def test_file_sha256_matches_hashlib(tmp_path):
    content = b"made up bytes" * 1000
    path = tmp_path / "data.bin"
    path.write_bytes(content)
    assert file_sha256(path) == hashlib.sha256(content).hexdigest()


def test_category_values_are_sorted():
    frame = pd.DataFrame({"type_group": ["house", "flat", "house", "portion"]})
    found = category_values(frame, ["type_group"], ["size", "type_group"])
    assert found == {"type_group": ["flat", "house", "portion"]}


def test_category_values_skip_unused_columns():
    frame = pd.DataFrame({"type_group": ["house", "flat"]})
    assert category_values(frame, ["type_group"], ["size"]) == {}


def test_max_gap_is_zero_for_equal_lists():
    assert max_gap([1.0, 2.0], [1.0, 2.0]) == 0.0


def test_max_gap_finds_the_largest_difference():
    assert abs(max_gap([1.0, 2.0, 3.0], [1.0, 2.5, 2.9]) - 0.5) < 1e-12


def test_max_gap_is_infinite_for_different_sizes():
    assert max_gap([1.0], [1.0, 2.0]) == float("inf")