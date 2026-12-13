"""Tests for the app numbers, on made-up rows."""
import pandas as pd

from app_data import area_ranking, format_pkr, market_kpis

PRICES = pd.DataFrame(
    {
        "purpose": ["sale", "sale", "rent"],
        "type_group": ["flat", "flat", "flat"],
        "area": ["Alpha", "Beta", "Alpha"],
        "listings": [40, 50, 30],
        "median_price_per_sq_yd": [90_000, 180_000, 450],
    }
)


def test_format_pkr_uses_crore_and_lakh():
    assert format_pkr(28_500_000) == "PKR 2.85 Crore"
    assert format_pkr(210_000) == "PKR 2.10 Lakh"
    assert format_pkr(45_000) == "PKR 45,000"


def test_area_ranking_orders_and_converts_units():
    table = area_ranking(PRICES, "sale", "flat", unit="sq ft", highest=True)
    assert list(table["area"]) == ["Beta", "Alpha"]
    assert table["price"].iloc[0] == 20_000
    lowest = area_ranking(PRICES, "sale", "flat", highest=False, top=1)
    assert list(lowest["area"]) == ["Alpha"]


def test_market_kpis_ignore_noisy_yields():
    yields = pd.DataFrame(
        {
            "sale_listings": [25, 12],
            "rent_listings": [30, 40],
            "gross_yield_percent": [4.0, 9.0],
        }
    )
    growth = pd.DataFrame({"purpose": ["sale", "rent"], "typical_ratio": [2.0, 2.5]})
    kpis = market_kpis(PRICES, yields, growth)
    assert kpis["listings"] == 120
    assert kpis["areas"] == 2
    assert kpis["gross_yield"] == 4.0
    assert kpis["sale_growth"] == 2.0
