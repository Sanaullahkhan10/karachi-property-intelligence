"""Read-only audit of the 2026 Karachi file.

Prints only the structure of the data (shape, types, missing values, ranges).
It never prints listing titles, links, descriptions or contact data.
"""
import pandas as pd

FILE_PATH = "data/raw/karachi_2026.csv"

# Column names with these words may hold private data or free text.
# We list such columns by name only and never print their values.
PRIVATE_WORDS = ["phone", "contact", "agent", "agency", "email", "url", "link", "title", "description"]


def looks_private(column_name):
    """Return True if the column name suggests contact data or free text."""
    lower_name = column_name.lower()
    for word in PRIVATE_WORDS:
        if word in lower_name:
            return True
    return False


# Load the file (low_memory=False avoids mixed-type warnings)
df = pd.read_csv(FILE_PATH, low_memory=False)

# 1. Shape
print("=== 1. SHAPE ===")
print("rows:", len(df), "| columns:", len(df.columns))

# 2. One line per column: dtype, missing percent, unique values
print("\n=== 2. COLUMNS (name | dtype | missing % | unique) ===")
for column in df.columns:
    missing_pct = round(100 * df[column].isna().mean(), 1)
    print(column, "|", df[column].dtype, "|", missing_pct, "|", df[column].nunique())

# 3. Columns whose values we hide
print("\n=== 3. HIDDEN COLUMNS (private or free text) ===")
for column in df.columns:
    if looks_private(column):
        print(column)

# 4. Exact duplicate rows
print("\n=== 4. DUPLICATES ===")
print("fully duplicated rows:", df.duplicated().sum())

# 5. Numeric columns: min, 1%, median, 99%, max (shows outliers and unit problems)
print("\n=== 5. NUMERIC COLUMNS ===")
numeric_columns = df.select_dtypes(include="number").columns
print(df[numeric_columns].describe(percentiles=[0.01, 0.5, 0.99]).T.to_string())

# 6. Text columns that mostly contain numbers (for example price saved as text)
print("\n=== 6. TEXT COLUMNS THAT LOOK NUMERIC (% of values that parse) ===")
for column in df.select_dtypes(include="object").columns:
    if looks_private(column):
        continue
    filled = df[column].notna().sum()
    if filled == 0:
        continue
    parsed = pd.to_numeric(df[column], errors="coerce").notna().sum()
    share = round(100 * parsed / filled, 1)
    if share > 50:
        print(column, "|", share, "%")

# 7. Small category columns (type, purpose, unit ...): show value counts
print("\n=== 7. SMALL CATEGORY COLUMNS ===")
for column in df.select_dtypes(include="object").columns:
    if looks_private(column):
        continue
    if df[column].nunique() > 15:
        continue
    if df[column].astype(str).str.len().max() > 40:
        continue
    print("\n" + column)
    print(df[column].value_counts(dropna=False).to_string())

# 8. Any latitude / longitude columns?
print("\n=== 8. LAT/LONG COLUMNS ===")
found = False
for column in df.columns:
    lower_name = column.lower()
    if "lat" in lower_name or "lon" in lower_name or "lng" in lower_name:
        print(column)
        found = True
if not found:
    print("none found")
