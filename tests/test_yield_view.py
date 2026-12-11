from pathlib import Path

import pandas as pd
import pytest

import database_utils

SQL_FOLDER = Path(__file__).resolve().parent.parent / "sql"
VIEW_FILES = ["01_area_price_views.sql", "02_area_yield_view.sql"]


def make_rows(start_id, key, prices, changes=None):
    """Make made-up rows. key = (area, purpose, type_group); changes overrides columns."""
    area, purpose, type_group = key
    rows = []
    for offset, price in enumerate(prices):
        row = {name: 0 for name in database_utils.LISTING_COLUMNS}
        row.update({
            "row_id": start_id + offset,
            "purpose": purpose,
            "type_group": type_group,
            "area": area,
            "area_quality": "ok",
            "model_ready": 1,
            "price_per_sq_yd": price,
            "area_sq_yd": 100.0,
            "price_pkr": price * 100,
        })
        row.update(changes or {})
        rows.append(row)
    return rows


def build_views(tmp_path, rows):
    csv_path = str(tmp_path / "stage4.csv")
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    con = database_utils.build_listings_table(csv_path, str(tmp_path / "test.duckdb"))
    for name in VIEW_FILES:
        database_utils.run_sql_file(con, SQL_FOLDER / name)
    return con


def test_yield_view_filters_and_calculates(tmp_path):
    mixed_sale = [90.0] * 5 + [110.0] * 5
    mixed_rent = [0.4] * 5 + [0.6] * 5
    rows = []
    # Area A: valid group, median sale 100, median rent 0.5, so yield is 6.0
    rows += make_rows(0, ("Area A", "sale", "flat"), mixed_sale)
    rows += make_rows(20, ("Area A", "rent", "flat"), mixed_rent)
    # Area B: only 9 rent listings, left out
    rows += make_rows(100, ("Area B", "sale", "flat"), [100.0] * 10)
    rows += make_rows(120, ("Area B", "rent", "flat"), [0.5] * 9)
    # Area C: plots are left out
    rows += make_rows(200, ("Area C", "sale", "plot"), [100.0] * 10)
    rows += make_rows(220, ("Area C", "rent", "plot"), [0.5] * 10)
    # Area D: wide area, left out
    rows += make_rows(300, ("Area D", "sale", "flat"), [100.0] * 10, {"area_quality": "wide"})
    rows += make_rows(320, ("Area D", "rent", "flat"), [0.5] * 10, {"area_quality": "wide"})
    # Area E: 8 usable rent rows, because 2 are not model ready, left out
    rows += make_rows(400, ("Area E", "sale", "flat"), [100.0] * 10)
    rows += make_rows(420, ("Area E", "rent", "flat"), [0.5] * 8)
    rows += make_rows(440, ("Area E", "rent", "flat"), [0.5] * 2, {"model_ready": 0})
    # Area F: valid group, median sale 200, median rent 2.0, so yield is 12.0
    rows += make_rows(500, ("Area F", "sale", "flat"), [200.0] * 10)
    rows += make_rows(520, ("Area F", "rent", "flat"), [2.0] * 10)

    con = build_views(tmp_path, rows)
    result = con.execute(
        "SELECT area, type_group, sale_listings, rent_listings, gross_yield_percent "
        "FROM v_area_yield ORDER BY area"
    ).fetchall()
    con.close()

    assert [row[:4] for row in result] == [
        ("Area A", "flat", 10, 10),
        ("Area F", "flat", 10, 10),
    ]
    assert result[0][4] == pytest.approx(6.0)
    assert result[1][4] == pytest.approx(12.0)
