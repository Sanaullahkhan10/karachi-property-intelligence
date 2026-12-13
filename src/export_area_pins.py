"""Write the area pins table for the app: one approximate centre point per published area.

The pins come from the area centres of the 2026 snapshot. They hold no listing data.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CENTROIDS = ROOT / "data" / "interim" / "area_centroids_2026.csv"
PRICES = ROOT / "data" / "processed" / "area_price_stats_2026.csv"
OUTPUT = ROOT / "data" / "processed" / "area_pins_2026.csv"


def build_pins(centroids, prices):
    """One row per area of the price stats table: area, latitude, longitude."""
    areas = sorted(prices["area"].unique())
    pins = centroids[centroids["area"].isin(areas)][["area", "centre_lat", "centre_lon"]]
    pins = pins.rename(columns={"centre_lat": "latitude", "centre_lon": "longitude"})
    if pins["area"].duplicated().any():
        raise ValueError("an area has more than one pin")
    missing = sorted(set(areas) - set(pins["area"]))
    if missing:
        raise ValueError("areas without a pin: " + ", ".join(missing))
    if pins[["latitude", "longitude"]].isna().any().any():
        raise ValueError("an area pin has no coordinates")
    return pins.sort_values("area").reset_index(drop=True)


def read_table(path):
    return pd.read_csv(path, keep_default_na=False, na_values=[""])


def main():
    pins = build_pins(read_table(CENTROIDS), read_table(PRICES))
    pins.to_csv(OUTPUT, index=False)
    print("area_pins_2026.csv:", len(pins), "areas")


if __name__ == "__main__":
    main()
