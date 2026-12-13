"""Connect the query parser to the area recommender.

search_areas takes one search text and the area profile table and returns ranked areas.
It never guesses: an unclear place, or a missing purpose, type or budget, stops the
search with a clear message. When no place is named, all areas are searched and the
result says so.
"""

from dataclasses import dataclass, field

import pandas as pd

from query_parser import ParsedQuery, parse_query
from recommender import recommend_areas

# Status values of a search
OK = "ok"
PLACE_UNCLEAR = "place_unclear"
NEED_MORE_INFO = "need_more_info"
NO_DATA = "no_data"
NO_MATCH = "no_match"

# What to ask for when a field was not found in the text
MISSING_TEXT = {
    "purpose": "buy or rent",
    "type_group": "a property type (for example flat, house, portion or plot)",
    "budget_pkr": "a budget with a unit (for example 80 lakh or 2 crore)",
}

PURPOSE_TEXT = {"sale": "for sale", "rent": "for rent"}


@dataclass
class SearchResult:
    """The answer to one search text."""

    status: str
    message: str
    parsed: ParsedQuery
    searched: str
    results: pd.DataFrame = field(default_factory=pd.DataFrame)
    notes: list = field(default_factory=list)


def describe_scope(parsed):
    """Say in words which areas are searched."""
    if not parsed.places:
        return "all areas"
    count = len(parsed.areas)
    word = " area" if count == 1 else " areas"
    return str(count) + word + " under " + ", ".join(parsed.places)


def no_result(status, message, parsed, searched="nothing searched"):
    """A search that did not run or found nothing: no rows and one clear message."""
    notes = [text for text in parsed.warnings if text not in parsed.place_problems]
    return SearchResult(status, message, parsed, searched, notes=notes)


def search_areas(text, profiles, top_n=10):
    """Parse one search text and rank the areas that fit it. Returns a SearchResult."""
    area_roots = dict(zip(profiles["area"], profiles["area_root"]))
    parsed = parse_query(text, area_roots)

    # 1. A place that was named but not understood must never turn into "all areas"
    if parsed.place_problems or (parsed.places and not parsed.areas):
        problems = parsed.place_problems or ["no area found for: " + ", ".join(parsed.places)]
        message = "The place is not clear. " + "; ".join(problems)
        return no_result(PLACE_UNCLEAR, message, parsed)

    # 2. Purpose, type and budget are needed. They are never guessed.
    missing = parsed.missing_fields()
    if missing:
        wanted = ", ".join(MISSING_TEXT[name] for name in missing)
        return no_result(NEED_MORE_INFO, "Please add: " + wanted + ".", parsed)

    # 3. Keep the named areas (all areas when no place was named)
    pool = profiles
    if parsed.areas:
        pool = profiles[profiles["area"].isin(parsed.areas)]
    searched = describe_scope(parsed)
    label = parsed.type_group + " " + PURPOSE_TEXT.get(parsed.purpose, parsed.purpose)

    same_purpose = pool["purpose"] == parsed.purpose
    same_type = pool["type_group"] == parsed.type_group
    if pool[same_purpose & same_type].empty:
        message = "No area statistics for " + label + " (searched: " + searched + ")."
        return no_result(NO_DATA, message, parsed, searched)

    # 4. Rank. Stated needs get a higher weight (see ParsedQuery.weights).
    ranked = recommend_areas(
        pool,
        parsed.purpose,
        parsed.type_group,
        parsed.budget_pkr,
        size_sq_yd=parsed.size_sq_yd,
        weights=parsed.weights() or None,
        top_n=top_n,
    )
    if ranked.empty:
        message = (
            "The budget is below the lower price range of every area ("
            + label
            + "; searched: "
            + searched
            + ")."
        )
        return no_result(NO_MATCH, message, parsed, searched)

    message = "Top areas (" + label + "; searched: " + searched + ")."
    return SearchResult(OK, message, parsed, searched, ranked, list(parsed.warnings))
