from pathlib import Path

import pandas as pd

import database_utils

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "01_area_price_views.sql"


def make_area_rows(start_id, area, prices, area_quality="ok", model_ready=1):
    """Make sale flat rows with made-up prices for one area."""
    rows = []
    for offset, price in enumerate(prices):
        row = {name: 0 for name in database_utils.LISTING_COLUMNS}
        row.update({
            "row_id": start_id + offset,
            "purpose": "sale",
            "type_group": "flat",
            "area": area,
            "area_quality": area_quality,
            "model_ready": model_ready,
            "price_per_sq_yd": price,
            "area_sq_yd": 100.0,
            "price_pkr": price * 100,
        })
        rows.append(row)
    return rows


def build(tmp_path, rows):
    csv_path = str(tmp_path / "stage4.csv")
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    return database_utils.build_listings_table(csv_path, str(tmp_path / "test.duckdb"))


def test_split_sql_drops_comments_and_empty_parts():
    text = "-- first comment\nSELECT 1;\n\n-- second\nSELECT 2;\n"
    assert database_utils.split_sql(text) == ["SELECT 1", "SELECT 2"]


def test_run_sql_file_creates_a_view(tmp_path):
    con = build(tmp_path, make_area_rows(0, "Test Area", [1.0, 2.0, 3.0]))
    sql_file = tmp_path / "views.sql"
    sql_file.write_text(
        "-- count view\nCREATE OR REPLACE VIEW v_test AS "
        "SELECT COUNT(*) AS n FROM listings;\n",
        encoding="utf-8",
    )
    ran = database_utils.run_sql_file(con, sql_file)
    value = con.execute("SELECT n FROM v_test").fetchone()[0]
    con.close()
    assert ran == 1
    assert value == 3


def test_rebuild_works_after_a_view_exists(tmp_path):
    rows = make_area_rows(0, "Test Area", [1.0, 2.0, 3.0])
    con = build(tmp_path, rows)
    con.execute("CREATE VIEW v_test AS SELECT COUNT(*) AS n FROM listings")
    con.close()
    con = build(tmp_path, rows)
    count = con.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    con.close()
    assert count == 3


def test_area_price_views_filter_and_group(tmp_path):
    rows = make_area_rows(0, "Big Area", [float(n) for n in range(1, 31)])
    rows += make_area_rows(100, "Small Area", [5.0] * 10)
    rows += make_area_rows(200, "Wide Area", [5.0] * 40, area_quality="wide")
    rows += make_area_rows(300, "Big Area", [9999.0], model_ready=0)
    con = build(tmp_path, rows)
    database_utils.run_sql_file(con, SQL_FILE)
    usable = con.execute("SELECT COUNT(*) FROM v_price_listings").fetchone()[0]
    stats = con.execute(
        "SELECT area, listings, median_price_per_sq_yd FROM v_area_price_stats"
    ).fetchall()
    con.close()
    # Wide rows and rows that are not model ready are left out of the view.
    assert usable == 40
    # Only the group with 30 listings is kept, and its median is 15.5.
    assert stats == [("Big Area", 30, 15.5)]
