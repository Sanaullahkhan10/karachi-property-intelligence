"""Pure helper functions for the stage 4 price flags.

Each function takes pandas columns and returns a new column. Nothing here reads or
writes a file, so every rule can be tested on small made-up tables.
The flags are evidence based, not proof. No row is deleted and no value is changed.
Leakage note: the reference median and the price ratio are built from the target
price. They only flag rows and are never model features.
"""
import numpy as np
import pandas as pd

# A phrase like "near commercial" or "non commercial" does not make a plot commercial
NOT_COMMERCIAL_PATTERN = r"\b(?:(?:near|nearby|facing|behind|back of|opposite|close to|next to|adjacent to)\s+(?:\w+\s+){0,2}|non[\s-]*|not\s+)commercial"

# price_check values that keep a row out of model training and price statistics
FLAGGED_CHECKS = ["price_low", "price_high", "area_unit_suspect"]


def find_commercial(title_text, place_text, not_commercial_pattern):
    """Return 1 where the title or the place name says commercial, else 0."""
    # remove phrases like "near commercial" first, then look for the word that is left
    title_clean = title_text.str.replace(not_commercial_pattern, " ", regex=True)
    place_clean = place_text.str.replace(not_commercial_pattern, " ", regex=True)
    has_word = title_clean.str.contains("commercial") | place_clean.str.contains("commercial")
    return has_word.astype(int)


def reference_median(rows, eligible, min_rows):
    """Find the reference median price per sq yd for every eligible row.

    Returns two columns: the level that gave the reference (area, area_root or none)
    and the median itself. The area is tried first, then the area root.
    Plots only use their own area, and only if the area quality is ok.
    """
    ref_level = pd.Series("none", index=rows.index)
    ref_median = pd.Series(np.nan, index=rows.index)
    eligible_rows = rows[eligible]
    levels = [
        ("area", ["purpose", "type_group", "area", "ref_split"]),
        ("area_root", ["purpose", "type_group", "area_root", "ref_split"]),
    ]
    for level_name, key_columns in levels:
        # size and median of the group each eligible row belongs to
        group_sizes = eligible_rows.groupby(key_columns)["price_per_sq_yd"].transform("size")
        group_medians = eligible_rows.groupby(key_columns)["price_per_sq_yd"].transform("median")
        plot_here = eligible_rows["type_group"] == "plot"
        if level_name == "area":
            # plots need an area with good quality
            level_allowed = ~plot_here | (eligible_rows["area_quality"] == "ok")
        else:
            # plots never fall back to the area root
            level_allowed = ~plot_here
        # a row takes the first level that has enough rows
        no_reference_yet = ref_level.loc[eligible_rows.index] == "none"
        take = no_reference_yet & level_allowed & (group_sizes >= min_rows)
        take_index = take[take].index
        ref_level.loc[take_index] = level_name
        ref_median.loc[take_index] = group_medians.loc[take_index]
    return ref_level, ref_median


def make_price_ratio(price_per_sq_yd, ref_median, has_ref):
    """Price per sq yd divided by the reference median (missing if no reference)."""
    ratio = pd.Series(np.nan, index=price_per_sq_yd.index)
    ratio.loc[has_ref] = price_per_sq_yd[has_ref] / ref_median[has_ref]
    return ratio


def make_area_ratio(rows, eligible, is_plot, min_rows):
    """Area divided by the typical area of the same purpose, type group and bedrooms.

    Only for eligible non plot rows with 1 to 10 bedrooms and a group of enough rows.
    """
    result = pd.Series(np.nan, index=rows.index)
    bedrooms_ok = rows["bedrooms"].between(1, 10)
    area_part = rows[eligible & ~is_plot & bedrooms_ok]
    bed_keys = ["purpose", "type_group", "bedrooms"]
    bed_sizes = area_part.groupby(bed_keys)["area_sq_yd"].transform("size")
    bed_medians = area_part.groupby(bed_keys)["area_sq_yd"].transform("median")
    ratio = (area_part["area_sq_yd"] / bed_medians).where(bed_sizes >= min_rows)
    result.loc[area_part.index] = ratio
    return result


def make_price_check_reason(eligible, has_ref, usable, is_wide):
    """Say why a row was checked or not checked (the last rule wins)."""
    reason = pd.Series("checked", index=eligible.index)
    reason.loc[eligible & ~has_ref] = "no_reference"
    reason.loc[usable & is_wide] = "wide_area"
    reason.loc[~usable] = "bad_area_or_price"
    return reason


def make_price_check(
    has_ref,
    price_ratio,
    area_ratio,
    is_plot,
    low_limit,
    high_limit,
    plot_low_limit,
    plot_high_limit,
    area_ratio_suspect,
):
    """Label every row: ok, price_low, price_high, area_unit_suspect or not_checked."""
    # plots have heavier tails, so they get wider limits
    low = np.where(is_plot, plot_low_limit, low_limit)
    high = np.where(is_plot, plot_high_limit, high_limit)
    too_low = has_ref & (price_ratio < low)
    too_high = has_ref & (price_ratio > high)
    # a very cheap row with a very big area for its bedrooms looks like sq ft typed as sq yd
    unit_suspect = too_low & ~is_plot & (area_ratio >= area_ratio_suspect)
    result = pd.Series("not_checked", index=has_ref.index)
    result.loc[has_ref] = "ok"
    result.loc[too_low] = "price_low"
    result.loc[too_high] = "price_high"
    result.loc[unit_suspect] = "area_unit_suspect"
    return result


def is_price_flagged(price_check):
    """True where the price check says low, high or area unit suspect."""
    return price_check.isin(FLAGGED_CHECKS)


def make_model_ready(usable, flagged_price):
    """1 = usable for model training and price statistics. not_checked rows stay in."""
    return (usable & ~flagged_price).astype(int)


def make_years_to_completion(future, built_year_num, reference_year):
    """Years until a future built year (off plan or under construction), else missing."""
    years = pd.Series(np.nan, index=built_year_num.index)
    years.loc[future] = built_year_num[future] - reference_year
    return years
