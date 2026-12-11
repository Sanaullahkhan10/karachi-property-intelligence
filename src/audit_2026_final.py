"""Audit of the raw 2026 file (FINAL) and comparison with the CLEAN file.

Read-only. Prints counts and short category values only.
Never prints title, url, description or the values of contact-like columns.
"""
import pandas as pd

FINAL_PATH = "data/raw/karachi_2026_final.csv"
CLEAN_PATH = "data/raw/karachi_2026.csv"
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 40)

# Column names with these words may hold private data or free text: values are never printed
PRIVATE_WORDS = ["phone", "contact", "mobile", "whatsapp", "number", "agent", "agency",
                 "seller", "owner", "email", "url", "link", "title", "description", "name"]


def looks_private(column_name):
    """Return True if the column name suggests contact data or free text."""
    lower_name = column_name.lower()
    for word in PRIVATE_WORDS:
        if word in lower_name:
            return True
    return False


def difference_mask(first, second):
    """Return True where two columns differ (numbers compared as numbers, text as trimmed text)."""
    first_num = pd.to_numeric(first, errors="coerce")
    second_num = pd.to_numeric(second, errors="coerce")
    all_numeric = (first_num.notna().sum() == first.notna().sum()) and (second_num.notna().sum() == second.notna().sum())
    if all_numeric:
        same = (first_num == second_num) | (first_num.isna() & second_num.isna())
        return ~same
    first_text = first.fillna("").astype(str).str.strip()
    second_text = second.fillna("").astype(str).str.strip()
    return first_text != second_text


final = pd.read_csv(FINAL_PATH, low_memory=False, encoding="utf-8-sig")
clean = pd.read_csv(CLEAN_PATH, low_memory=False)

# A. Shape and column lists
print("=== A. SHAPE AND COLUMNS ===")
print("FINAL rows:", len(final), "| columns:", len(final.columns))
print("CLEAN rows:", len(clean), "| columns:", len(clean.columns))
only_final = []
for column in final.columns:
    if column not in clean.columns:
        only_final.append(column)
only_clean = []
for column in clean.columns:
    if column not in final.columns:
        only_clean.append(column)
print("columns only in FINAL:", only_final)
print("columns only in CLEAN (made by the friend's cleaning):", only_clean)

# B. Every FINAL column: dtype, missing percent, unique values
print("\n=== B. FINAL COLUMNS (name | dtype | missing % | unique) ===")
for column in final.columns:
    missing_pct = round(100 * final[column].isna().mean(), 1)
    print(column, "|", final[column].dtype, "|", missing_pct, "|", final[column].nunique())
print("\ncolumns with hidden values (private or free text):")
for column in final.columns:
    if looks_private(column):
        print(column)

# C. Columns that exist only in FINAL: show safe values
print("\n=== C. COLUMNS ONLY IN FINAL ===")
for column in only_final:
    print("\n" + column)
    if looks_private(column):
        print("values hidden")
        continue
    if final[column].nunique() <= 15 and final[column].astype(str).str.len().max() <= 40:
        print(final[column].value_counts(dropna=False).to_string())
    else:
        print("too many distinct values to list:", final[column].nunique())

# D. Match rows by url
print("\n=== D. ROW MATCH BY URL ===")
has_url = ("url" in final.columns) and ("url" in clean.columns)
if has_url:
    final_url = final["url"].astype(str).str.strip()
    clean_url = clean["url"].astype(str).str.strip()
    in_clean = final_url.isin(set(clean_url))
    print("FINAL rows:", len(final), "| unique urls:", final_url.nunique())
    print("FINAL rows whose url is in CLEAN:", in_clean.sum())
    print("FINAL rows whose url is NOT in CLEAN (removed by the friend's cleaning):", (~in_clean).sum())
    print("CLEAN urls not found in FINAL:", (~clean_url.isin(set(final_url))).sum())
else:
    print("url column missing in one of the files, cannot match rows")

# E. Which rows were removed?
print("\n=== E. REMOVED ROWS (in FINAL, not in CLEAN) ===")
if has_url and (~in_clean).sum() > 0:
    removed = final[~in_clean]
    kept = final[in_clean]
    for column in ["status", "purpose", "property_type", "scraped_at"]:
        if column in final.columns:
            print("\n" + column, "- all FINAL rows (top 8):")
            print(final[column].value_counts(dropna=False).head(8).to_string())
            print(column, "- removed rows (top 8):")
            print(removed[column].value_counts(dropna=False).head(8).to_string())
    print("\nmissing % in removed rows vs kept rows:")
    for column in ["price_text", "area_text", "location", "bedrooms", "bathrooms", "latitude", "longitude"]:
        if column in final.columns:
            print(column, "| removed:", round(100 * removed[column].isna().mean(), 1), "| kept:", round(100 * kept[column].isna().mean(), 1))
    if "price_text" in final.columns:
        print("\nprice unit word in removed rows (top 8):")
        print(removed["price_text"].str.findall(r"[A-Za-z]+").str[-1].str.lower().value_counts(dropna=False).head(8).to_string())
else:
    print("no removed rows, or no url match")

# F. For matched rows: did the friend's cleaning change any raw column?
print("\n=== F. CHANGES IN SHARED COLUMNS (matched rows only) ===")
if has_url:
    final_first = final.assign(url_key=final_url).drop_duplicates("url_key")
    clean_first = clean.assign(url_key=clean_url).drop_duplicates("url_key")
    merged = final_first.merge(clean_first, on="url_key", suffixes=("_final", "_clean"))
    print("matched rows:", len(merged))
    for column in final.columns:
        if column == "url" or column not in clean.columns:
            continue
        different = difference_mask(merged[column + "_final"], merged[column + "_clean"])
        print("\n" + column, "| rows that differ:", different.sum())
        if different.sum() > 0 and not looks_private(column):
            examples = merged.loc[different, [column + "_final", column + "_clean"]].head(3)
            for index in examples.index:
                before = str(examples.loc[index, column + "_final"])[:80]
                after = str(examples.loc[index, column + "_clean"])[:80]
                print("   FINAL:", before, "-> CLEAN:", after)
else:
    print("skipped")

print("\naudit finished")
