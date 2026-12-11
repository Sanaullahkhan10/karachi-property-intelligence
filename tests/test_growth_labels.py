from growth_utils import confidence_label


def test_narrow_interval_and_many_rows_is_high():
    assert confidence_label(0.10, 120, 80) == "high"


def test_narrow_interval_but_few_rows_is_medium():
    assert confidence_label(0.10, 120, 35) == "medium"


def test_wide_interval_is_low_whatever_the_rows():
    assert confidence_label(0.40, 500, 500) == "low"


def test_middle_width_is_medium():
    assert confidence_label(0.20, 200, 200) == "medium"


def test_limits_high_is_inclusive_and_low_is_not():
    assert confidence_label(0.15, 50, 50) == "high"
    assert confidence_label(0.25, 50, 50) == "medium"
    assert confidence_label(0.2501, 50, 50) == "low"
