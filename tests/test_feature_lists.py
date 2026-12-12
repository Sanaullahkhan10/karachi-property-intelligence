from feature_utils import FEATURES_BY_FAMILY, HOME_FEATURES

DROPPED = "years_to_completion"


def test_rent_home_does_not_use_years_to_completion():
    assert DROPPED not in FEATURES_BY_FAMILY["rent_home"]


def test_sale_home_keeps_years_to_completion():
    assert DROPPED in FEATURES_BY_FAMILY["sale_home"]


def test_rent_home_is_the_home_list_without_that_one_feature():
    expected = [name for name in HOME_FEATURES if name != DROPPED]
    assert FEATURES_BY_FAMILY["rent_home"] == expected


def test_home_list_itself_still_has_the_feature():
    assert DROPPED in HOME_FEATURES