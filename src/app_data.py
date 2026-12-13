"""Numbers and labels shown in the app, built from the committed aggregate tables only."""
from pathlib import Path

import pandas as pd

from format_utils import format_half_up, round_half_up

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"
SQ_FT_PER_SQ_YD = 9
TYPE_LABELS = {
    "flat": "Flat",
    "house": "House",
    "portion": "Portion",
    "plot": "Plot",
    "other": "Other",
}


def load_table(name):
    """Read one aggregate table from data/processed."""
    return pd.read_csv(DATA_DIR / name, keep_default_na=False, na_values=[""])


def format_pkr(value):
    """Money as used in Karachi: PKR 2.85 Crore, PKR 2.10 Lakh, PKR 45,000, PKR 36.1."""
    if value >= 10_000_000:
        return f"PKR {format_half_up(value / 10_000_000, 2)} Crore"
    if value >= 100_000:
        return f"PKR {format_half_up(value / 100_000, 2)} Lakh"
    # Small values are rents per sq ft, where one decimal keeps close areas apart
    digits = 1 if value < 100 else 0
    return f"PKR {format_half_up(value, digits, thousands=True)}"


def market_kpis(prices, yields, growth):
    """Headline numbers for the Overview page."""
    # Only yields with 20 or more listings on both sides are solid enough for a headline
    solid = yields[(yields["sale_listings"] >= 20) & (yields["rent_listings"] >= 20)]
    typical = growth.groupby("purpose")["typical_ratio"].first()
    return {
        "listings": int(prices["listings"].sum()),
        "areas": int(prices["area"].nunique()),
        "gross_yield": float(solid["gross_yield_percent"].median()),
        "sale_growth": float(typical["sale"]),
        "rent_growth": float(typical["rent"]),
    }


def area_table(prices, purpose, type_group, unit="sq yd", highest=True):
    """All areas for one purpose and property type, ordered by median price per unit."""
    rows = prices[(prices["purpose"] == purpose) & (prices["type_group"] == type_group)]
    divisor = SQ_FT_PER_SQ_YD if unit == "sq ft" else 1
    table = pd.DataFrame(
        {
            "area": rows["area"],
            "price": rows["median_price_per_sq_yd"] / divisor,
            "low": rows["p25_price_per_sq_yd"] / divisor,
            "high": rows["p75_price_per_sq_yd"] / divisor,
            # A size in sq ft is 9 times the size in sq yd
            "size": rows["median_area_sq_yd"] * divisor,
            "asking_price": rows["median_price_pkr"],
            "listings": rows["listings"],
        }
    )
    table = table.sort_values(["price", "area"], ascending=[not highest, True])

    # Text for the chart: full money text for the tooltip, without PKR at the bar end
    table["price_label"] = [format_pkr(value) for value in table["price"]]
    table["short_label"] = [text.removeprefix("PKR ") for text in table["price_label"]]
    table["range_label"] = [
        f"{format_pkr(low)} to {format_pkr(high)}"
        for low, high in zip(table["low"], table["high"])
    ]

    # Numbers for the data table, rounded half up with the same decimals as the chart text
    for column in ["price", "low", "high"]:
        table[column] = [round_half_up(value, 1 if value < 100 else 0) for value in table[column]]
    for column in ["size", "asking_price"]:
        table[column] = [round_half_up(value, 0) for value in table[column]]
    return table.reset_index(drop=True)


def top_areas(table, count=10):
    """The first areas of an ordered area table, for the chart."""
    return table.head(count)
