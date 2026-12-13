"""Estimate how many listings of each area are close to a budget.

It uses aggregates only (listing count and the p25, median and p75 price per sq yd). The
price spread of an area is approximated by a log-normal curve. No listing rows or text.
"""
import math

# "Close to the budget" means priced from 70 percent of the budget up to the budget (untuned).
LOWER_SHARE = 0.7
# Distance from p25 to p75 of a normal curve, in standard deviations
IQR_IN_SIGMAS = 1.349
# Below half a listing the estimate is only the tail of the curve: it is counted as zero
MIN_NEAR_LISTINGS = 0.5
# Smallest spread used, so that an area with identical prices does not break the formula
MIN_SIGMA = 0.05


def normal_cdf(z):
    """Share of a standard normal curve below z."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def near_budget_share(budget_per_sq_yd, p25, median, p75):
    """Share (0 to 1) of an area's listings priced from 70 to 100 percent of the budget."""
    # A missing value fails the comparison too, so it gives 0
    if not all(value > 0 for value in [budget_per_sq_yd, p25, median, p75]):
        return 0.0
    sigma = max((math.log(p75) - math.log(p25)) / IQR_IN_SIGMAS, MIN_SIGMA)
    upper = (math.log(budget_per_sq_yd) - math.log(median)) / sigma
    lower = (math.log(budget_per_sq_yd * LOWER_SHARE) - math.log(median)) / sigma
    return normal_cdf(upper) - normal_cdf(lower)


def matching_listings(profiles, budget_pkr, size_sq_yd=None):
    """Estimated number of listings near the budget for each area: {area: number}.

    profiles holds the rows of one purpose and type group. Without a size, each area uses
    its own typical size.
    """
    result = {}
    for row in profiles.itertuples():
        size = row.median_area_sq_yd if size_sq_yd is None else size_sq_yd
        share = near_budget_share(
            budget_pkr / size,
            row.p25_price_per_sq_yd,
            row.median_price_per_sq_yd,
            row.p75_price_per_sq_yd,
        )
        estimate = row.listings * share
        result[row.area] = estimate if estimate >= MIN_NEAR_LISTINGS else 0.0
    return result
