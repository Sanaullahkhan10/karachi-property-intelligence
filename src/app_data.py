"""Numbers and labels shown in the app, built from the committed aggregate tables only."""
from pathlib import Path

import pandas as pd

from format_utils import format_half_up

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
    """Money as used in Karachi: PKR 2.85 Crore, PKR 2.10 Lakh, PKR 45,000."""
    if value >= 10_000_000:
        return f"PKR {format_half_up(value / 10_000_000, 2)} Crore"
    if value >= 100_000:
        return f"PKR {format_half_up(value / 100_000, 2)} Lakh"
    return f"PKR {format_half_up(value, 0, thousands=True)}"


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


def area_ranking(prices, purpose, type_group, unit="sq yd", highest=True, top=10):
    """The areas with the highest or lowest median asking price per sq yd or sq ft."""
    rows = prices[(prices["purpose"] == purpose) & (prices["type_group"] == type_group)]
    divisor = SQ_FT_PER_SQ_YD if unit == "sq ft" else 1
    table = pd.DataFrame(
        {
            "area": rows["area"],
            "price": rows["median_price_per_sq_yd"] / divisor,
            "listings": rows["listings"],
        }
    )
    table = table.sort_values(["price", "area"], ascending=[not highest, True])
    return table.head(top).reset_index(drop=True)
