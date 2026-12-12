"""Small number helpers for the cleaning reports.

They read no files and print nothing, so they are easy to test.
They are used by src/cleaning_stage4.py and src/data_quality_report.py.
"""

from format_utils import format_half_up, round_half_up


def percent(part, whole):
    """Percentage rounded to 1 decimal (a number), safe when whole is 0."""
    if whole == 0:
        return 0.0
    return float(round_half_up(100 * part / whole, 1))


def num(value):
    """Whole number with a thousands separator, as text."""
    return f"{int(value):,}"


def pct(part, whole):
    """Percent with one decimal, as text like 12.5 %, safe when whole is 0."""
    if whole == 0:
        return "0.0 %"
    return format_half_up(100 * part / whole, 1) + " %"