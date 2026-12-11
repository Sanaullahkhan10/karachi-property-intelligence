"""Helpers to build the local DuckDB database and to run SQL files."""
from pathlib import Path

import duckdb
import pandas as pd

# Columns copied from the stage 4 file into the listings table.
# No listing text is stored (the stage 4 file has none).
LISTING_COLUMNS = [
    "row_id", "purpose", "type_group", "bedrooms", "bathrooms",
    "price_pkr", "area_sq_yd", "area_sq_ft", "price_per_sq_yd",
    "area", "area_parent", "area_root", "area_level", "area_quality",
    "is_commercial", "price_check", "model_ready",
    "age_known", "property_age", "latitude", "longitude",
]


def missing_columns(csv_path, columns):
    """Return the names from columns that are not in the CSV header."""
    header = pd.read_csv(csv_path, nrows=0).columns
    return [name for name in columns if name not in header]


def build_listings_table(csv_path, db_path):
    """Create the listings table in a fresh database file and return the connection."""
    missing = missing_columns(csv_path, LISTING_COLUMNS)
    if missing:
        raise ValueError("missing columns in " + csv_path + ": " + ", ".join(missing))
    # A fresh file avoids problems with views that depend on the old table.
    old_file = Path(db_path)
    if old_file.exists():
        old_file.unlink()
    safe_path = csv_path.replace("'", "''")
    column_sql = ", ".join(LISTING_COLUMNS)
    con = duckdb.connect(db_path)
    # sample_size = -1 reads the whole file to choose column types
    con.execute(
        "CREATE OR REPLACE TABLE listings AS SELECT " + column_sql
        + " FROM read_csv_auto('" + safe_path + "', header = true, sample_size = -1)"
    )
    return con


def split_sql(text):
    """Split SQL text into statements and drop comment lines that start with --."""
    lines = [line for line in text.splitlines() if not line.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def run_sql_file(con, path):
    """Run every statement of one SQL file and return how many were run."""
    statements = split_sql(Path(path).read_text(encoding="utf-8"))
    for statement in statements:
        con.execute(statement)
    return len(statements)
