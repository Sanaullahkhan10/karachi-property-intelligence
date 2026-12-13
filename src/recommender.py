"""Area recommender: rank areas for a budget and a set of needs.

It works on the area profile table (aggregates only): no listing rows, no listing text.
Each area gets a score from 0 to 100: a weighted mean of the budget fit and one rank score
per need. Every rank score runs from 0 (worst) to 1 (best) among the areas inside the budget.
"""
import pandas as pd

from format_utils import round_half_up

# Starting weights, not tuned. A weight of 0 switches a need off.
DEFAULT_WEIGHTS = {"low_price": 1.0, "yield": 1.0, "growth": 1.0, "central": 1.0, "data": 0.5}
# The budget fit always counts, with this weight.
BUDGET_WEIGHT = 1.0
# A row with no data for a signal gets this neutral score (not a reward, not a punishment).
NEUTRAL_SCORE = 0.5
# A need counts as a strength of an area when its rank score is at least this.
STRONG_SCORE = 0.75

RESULT_COLUMNS = [
    "rank",
    "area",
    "type_group",
    "size_used_sq_yd",
    "price_low_pkr",
    "price_mid_pkr",
    "price_high_pkr",
    "budget_fit",
    "score",
    "reason",
    "missing_signals",
    "listings",
    "median_price_per_sq_yd",
    "dist_centre_km",
    "gross_yield_percent",
    "yield_quality",
    "growth_ratio",
    "growth_scope",
    "growth_place",
    "growth_confidence",
]


def rank_score(values, higher_is_better=True):
    """Score each value from 0 (worst) to 1 (best) by its rank. Missing stays missing."""
    series = pd.Series(values, dtype="float64")
    count = int(series.notna().sum())
    if count < 2:
        # With one value there is nothing to compare with: score it as neutral.
        return series.where(series.isna(), NEUTRAL_SCORE)
    ranks = series.rank(method="average", ascending=higher_is_better)
    return (ranks - 1) / (count - 1)


def budget_fit(budget, price_low, price_mid, price_high):
    """Return (label, score). Label is None when the budget is below the low price."""
    if pd.isna(price_low) or pd.isna(price_mid) or pd.isna(price_high):
        return None, 0.0
    if budget < price_low:
        return None, 0.0
    if budget < price_mid:
        return "tight", 0.5 * (budget - price_low) / (price_mid - price_low)
    if budget < price_high:
        return "fits", 0.5 + 0.5 * (budget - price_mid) / (price_high - price_mid)
    return "comfortable", 1.0


def check_inputs(purpose, budget_pkr, size_sq_yd, weights, top_n):
    """Stop early with a clear message when an input makes no sense."""
    if purpose not in ("sale", "rent"):
        raise ValueError("purpose must be sale or rent")
    if budget_pkr <= 0:
        raise ValueError("budget_pkr must be above 0")
    if size_sq_yd is not None and size_sq_yd <= 0:
        raise ValueError("size_sq_yd must be above 0")
    if top_n < 1:
        raise ValueError("top_n must be at least 1")
    for name, weight in weights.items():
        if name not in DEFAULT_WEIGHTS:
            raise ValueError("unknown weight: " + name)
        if weight < 0:
            raise ValueError("weights cannot be negative: " + name)


def add_budget_columns(group, budget_pkr, size_sq_yd):
    """Add the size used, the price range for that size and the budget fit to each row."""
    sizes = []
    lows = []
    mids = []
    highs = []
    labels = []
    scores = []
    for _, row in group.iterrows():
        size = row["median_area_sq_yd"] if size_sq_yd is None else size_sq_yd
        price_low = row["p25_price_per_sq_yd"] * size
        price_mid = row["median_price_per_sq_yd"] * size
        price_high = row["p75_price_per_sq_yd"] * size
        label, score = budget_fit(budget_pkr, price_low, price_mid, price_high)
        sizes.append(size)
        lows.append(price_low)
        mids.append(price_mid)
        highs.append(price_high)
        labels.append(label)
        scores.append(score)
    result = group.copy()
    result["size_used_sq_yd"] = sizes
    result["price_low_pkr"] = lows
    result["price_mid_pkr"] = mids
    result["price_high_pkr"] = highs
    result["budget_fit"] = labels
    result["budget_score"] = scores
    return result


def add_need_scores(candidates, purpose):
    """Add one rank score per need (among the candidates). Missing data stays missing."""
    result = candidates.copy()
    result["low_price_score"] = rank_score(result["median_price_per_sq_yd"], False)
    result["central_score"] = rank_score(result["dist_centre_km"], False)
    result["data_score"] = rank_score(result["listings"], True)

    # Yield matters to buyers only, and only when both sides have 20+ listings.
    if purpose == "sale":
        solid_yield = result["gross_yield_percent"].where(result["yield_quality"] == "ok")
        result["yield_score"] = rank_score(solid_yield, True)
    else:
        result["yield_score"] = float("nan")

    # Growth with low confidence is not ranked. A buyer wants more growth, a tenant less.
    growth = result["growth_ratio"].where(result["growth_confidence"] != "low")
    result["growth_score"] = rank_score(growth, purpose == "sale")
    return result


def strength_text(need, purpose):
    """Plain English phrase for a need an area is strong on."""
    if need == "growth" and purpose == "rent":
        return "slower past rent growth"
    phrases = {
        "low_price": "lower price per sq yd than most areas",
        "yield": "higher rental yield",
        "growth": "stronger past price growth",
        "central": "closer to the city centre",
        "data": "more listings behind its numbers",
    }
    return phrases[need]


def final_scores(candidates, weights, purpose):
    """Return score (0 to 1), reason text and missing signals for each candidate."""
    needs = ["low_price", "yield", "growth", "central", "data"]
    # A need is used only if its weight is above 0 and at least one candidate has data for it.
    used_needs = []
    for need in needs:
        if weights[need] > 0 and candidates[need + "_score"].notna().any():
            used_needs.append(need)

    totals = []
    reasons = []
    missing = []
    for _, row in candidates.iterrows():
        weight_sum = BUDGET_WEIGHT
        weighted = BUDGET_WEIGHT * row["budget_score"]
        strengths = []
        gaps = []
        for need in used_needs:
            score = row[need + "_score"]
            if pd.isna(score):
                score = NEUTRAL_SCORE
                gaps.append(need)
            elif score >= STRONG_SCORE:
                strengths.append(strength_text(need, purpose))
            weight_sum += weights[need]
            weighted += weights[need] * score
        totals.append(weighted / weight_sum)
        if strengths:
            reasons.append("Strong on: " + ", ".join(strengths))
        else:
            reasons.append("Balanced across the chosen needs")
        missing.append(", ".join(gaps))
    return totals, reasons, missing


def recommend_areas(
    profiles, purpose, type_group, budget_pkr, size_sq_yd=None, weights=None, top_n=10
):
    """Rank the areas of one purpose and type group for a budget (PKR) and optional size.

    size_sq_yd is the size you want in square yards (flats: square feet divided by 9).
    Without it each area uses its own typical size.
    weights can change any of DEFAULT_WEIGHTS (for example {"yield": 0}).
    """
    used_weights = dict(DEFAULT_WEIGHTS)
    if weights:
        used_weights.update(weights)
    check_inputs(purpose, budget_pkr, size_sq_yd, used_weights, top_n)

    # 1. Keep the group and the areas where the budget reaches the low price
    group = profiles[(profiles["purpose"] == purpose) & (profiles["type_group"] == type_group)]
    group = add_budget_columns(group.reset_index(drop=True), budget_pkr, size_sq_yd)
    candidates = group[group["budget_fit"].notna()].reset_index(drop=True)
    if candidates.empty:
        return pd.DataFrame(columns=RESULT_COLUMNS)

    # 2. Score the needs and combine them with the budget fit
    candidates = add_need_scores(candidates, purpose)
    totals, reasons, missing = final_scores(candidates, used_weights, purpose)
    candidates["score_raw"] = totals
    candidates["reason"] = reasons
    candidates["missing_signals"] = missing

    # 3. Sort (best score, then more listings, then area name) and tidy the columns
    candidates = candidates.sort_values(
        ["score_raw", "listings", "area"], ascending=[False, False, True]
    ).head(top_n)
    candidates = candidates.reset_index(drop=True)
    candidates["rank"] = range(1, len(candidates) + 1)
    candidates["score"] = [round_half_up(value * 100, 1) for value in candidates["score_raw"]]
    for name in ["price_low_pkr", "price_mid_pkr", "price_high_pkr"]:
        candidates[name] = [int(round_half_up(value, 0)) for value in candidates[name]]
    if purpose == "rent":
        # Yield is a buyer measure: it is not used for rent, so it is not shown.
        candidates["gross_yield_percent"] = float("nan")
        candidates["yield_quality"] = None
    return candidates[RESULT_COLUMNS]
