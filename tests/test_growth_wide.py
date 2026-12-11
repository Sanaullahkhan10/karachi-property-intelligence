from growth_utils import wide_place_keys


def test_names_are_lower_cased_and_stripped():
    assert wide_place_keys(["Gadap Town", " SITE "]) == {"gadap town", "site"}


def test_several_lists_are_merged_without_repeats():
    keys = wide_place_keys(["Gadap Town", "University Road"], ["gadap town"])
    assert keys == {"gadap town", "university road"}


def test_empty_lists_give_an_empty_set():
    assert wide_place_keys([], []) == set()
