import pandas as pd
import pytest

import database_utils


def make_table():
    """Four made-up sale flats with prices 100, 200, 300 and 1000."""
    rows = []
    for number, price in enumerate([100.0, 200.0, 300.0, 1000.0]):
        row = {name: 0 for name in database_utils.LISTING_COLUMNS}
        row["row_id"] = number
        row["purpose"] = "sale"
        row["type_group"] = "flat"
        row["area"] = "Test Area"
        row["area_quality"] = "ok"
        row["price_check"] = "ok"
        row["model_ready"] = 1
        row["price_per_sq_yd"] = price
        rows.append(row)
    rows[3]["property_age"] = None
    return pd.DataFrame(rows)


def build(tmp_path, table):
    csv_path = str(tmp_path / "stage4.csv")
    table.to_csv(csv_path, index=False)
    return database_utils.build_listings_table(csv_path, str(tmp_path / "test.duckdb"))


def test_table_has_all_rows_and_columns(tmp_path):
    con = build(tmp_path, make_table())
    count = con.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    columns = [row[0] for row in con.execute("DESCRIBE listings").fetchall()]
    con.close()
    assert count == 4
    assert columns == database_utils.LISTING_COLUMNS


def test_sql_median_matches_pandas(tmp_path):
    table = make_table()
    con = build(tmp_path, table)
    sql_median = con.execute("SELECT MEDIAN(price_per_sq_yd) FROM listings").fetchone()[0]
    con.close()
    assert sql_median == pytest.approx(table["price_per_sq_yd"].median())


def test_missing_value_stays_null(tmp_path):
    con = build(tmp_path, make_table())
    nulls = con.execute(
        "SELECT COUNT(*) FROM listings WHERE property_age IS NULL"
    ).fetchone()[0]
    con.close()
    assert nulls == 1


def test_missing_column_raises(tmp_path):
    table = make_table().drop(columns=["area_root"])
    with pytest.raises(ValueError):
        build(tmp_path, table)
