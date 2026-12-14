"""Helpers for the deal checker page: price units, the verdict and the area comparison."""

LAKH = 100_000
CRORE = 10_000_000
PRICE_UNITS = {"Lakh": LAKH, "Crore": CRORE}
MAX_PRICE_PKR = 1000 * CRORE

# Plain words for each verdict: a headline and one short explanation
VERDICT_TEXT = {
    "below": (
        "This price is lower than most similar listings.",
        (
            "A low price can be a good deal. It can also point to a problem with the property, "
            "its papers or a mistake in the advert, so check these before you decide."
        ),
    ),
    "inside": (
        "This price is in line with similar listings.",
        (
            "It is inside the range where most similar listings are priced. "
            "Use this as a second opinion, not as proof that the price is fair."
        ),
    ),
    "above": (
        "This price is higher than most similar listings.",
        (
            "The seller may have a reason, such as a better street or a better finish. "
            "If not, you may be able to ask for a lower price."
        ),
    ),
}

POSITION_TEXT = {
    "below_usual": "lower than most listings in this area.",
    "lower_half": "in the lower half of what listings in this area usually ask.",
    "upper_half": "in the upper half of what listings in this area usually ask.",
    "above_usual": "higher than most listings in this area.",
}


def to_pkr(amount, unit):
    """Turn an amount in Lakh or Crore into whole PKR."""
    return round(amount * PRICE_UNITS[unit])


def deal_verdict(asking, low, high):
    """Say if the asking price is below, inside or above the likely range."""
    if asking < low:
        return "below"
    if asking > high:
        return "above"
    return "inside"


def gap_percent(asking, estimate):
    """How far the asking price is from the estimate in percent (negative = lower)."""
    return (asking / estimate - 1) * 100


def price_position(price_per_sq_yd, p25, median, p75):
    """Place a price per sq yd against what listings of the same area usually ask."""
    if price_per_sq_yd < p25:
        return "below_usual"
    if price_per_sq_yd > p75:
        return "above_usual"
    if price_per_sq_yd <= median:
        return "lower_half"
    return "upper_half"