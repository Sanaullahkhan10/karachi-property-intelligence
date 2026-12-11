from growth_utils import display_place


def test_acronym_is_upper_case():
    assert display_place("dha defence") == "DHA Defence"


def test_small_e_between_hyphens_stays_lower_case():
    assert display_place("gulistan-e-jauhar") == "Gulistan-e-Jauhar"
    assert display_place("gulshan-e-iqbal town") == "Gulshan-e-Iqbal Town"


def test_single_letter_word_is_upper_case():
    assert display_place("federal b area") == "Federal B Area"


def test_numbers_and_plain_names():
    assert display_place("scheme 33") == "Scheme 33"
    assert display_place("bahria town karachi") == "Bahria Town Karachi"
