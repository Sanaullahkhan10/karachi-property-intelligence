"""Rounding and number formatting for shown numbers.

Rule: round half up on the decimal text a person reads (3.685 gives 3.69).
Why: pandas round and Python format break exact ties in different ways, so the
same median could show as 3.68 in a table and 3.69 in a text. The median of an
even number of two-decimal values often ends in 5, so ties are common.
Negative numbers round half away from zero. Use these functions for display only.
"""

import math
from decimal import ROUND_HALF_UP, Decimal, localcontext

import pandas as pd


def round_half_up(value, digits=2):
    """Round a number half up, using its shortest decimal text (3.685 gives 3.69)."""
    number = float(value)  # this also turns numpy floats into plain floats
    if not math.isfinite(number):
        return number  # nan and inf stay as they are
    step = Decimal(1).scaleb(-digits)  # 0.01 for two digits
    with localcontext() as context:
        context.prec = 60  # enough digits for any number we show
        rounded = Decimal(repr(number)).quantize(step, rounding=ROUND_HALF_UP)
    return float(rounded) + 0.0  # adding 0.0 turns -0.0 into 0.0


def format_half_up(value, digits=2, thousands=False):
    """Return the number as text with fixed decimals, rounded half up."""
    number = float(value)
    if not math.isfinite(number):
        return str(number)
    rounded = round_half_up(number, digits)
    spec = ("," if thousands else "") + "." + str(digits) + "f"
    return format(rounded, spec)


def round_frame(frame, digits=2):
    """Return a copy of a table with every float column rounded half up."""
    result = frame.copy()
    for column in result.columns:
        if pd.api.types.is_float_dtype(result[column]):
            result[column] = result[column].map(lambda v: round_half_up(v, digits))
    return result


def round_series(series, digits=2):
    """Return a copy of a series with float values rounded half up (other types stay as they are)."""
    if pd.api.types.is_float_dtype(series):
        return series.map(lambda v: round_half_up(v, digits))
    return series.copy()


def round_columns(frame, digits_by_column):
    """Return a copy of a table where each listed column is rounded half up to its own digits.

    Example: round_columns(table, {"price": 0, "ratio": 2}). A missing column raises an error.
    """
    result = frame.copy()
    for column, digits in digits_by_column.items():
        result[column] = round_series(result[column], digits)
    return result
