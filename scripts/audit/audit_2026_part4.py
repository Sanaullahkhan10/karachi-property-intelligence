"""Part 4 of the 2026 audit: society naming, text tokens, duplicates and price tails.

Read-only. Prints place names, counts and numbers only.
Never prints title, url or description.
"""
import pandas as pd

FILE_PATH = "data/raw/karachi_2026.csv"
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)
pd.set_option("display.max_rows", 200)

df = pd.read_csv(FILE_PATH, low_memory=False)

# A. Duplicate definitions (we only count, nothing is deleted)
print("=== A. DUPLICATE DEFINITIONS ===")
key_columns = ["purpose", "property_type", "society", "phase_block", "price_pkr", "area_sq_yd", "bedrooms"]
same_key = df.duplicated(subset=key_columns, keep="first")
same_description = df.duplicated(subset=["description"], keep="first")
strong = df.duplicated(subset=key_columns + ["description"], keep="first")
print("rows removed by key only:", same_key.sum())
print("rows removed by description only:", same_description.sum())
print("rows removed by key AND description (strong duplicates):", strong.sum())
print("key-only removals by property type:")
print(df[same_key].groupby("property_type").size().to_string())

# B. Society vs location: how are the names built?
print("\n=== B. SOCIETY vs LOCATION ===")
parts = df["location"].str.split(",")
location_last = parts.str[-1].str.strip()
print("number of comma parts in location:")
print(parts.str.len().value_counts().sort_index().to_string())
print("society equals the last part of location (share):", round((df["society"] == location_last).mean(), 3))
print("\nsociety values, top 40:")
print(df["society"].value_counts().head(40).to_string())
for word in ["DHA", "Bahria", "Gulshan", "Gulistan", "Malir", "Clifton"]:
    matches = df[df["society"].str.contains(word, case=False, na=False)]["society"].value_counts()
    print("\nsociety values containing", word, "| distinct values:", len(matches), "| top 12:")
    print(matches.head(12).to_string())
print("\nphase_block missing share:", round(df["phase_block"].isna().mean(), 3))
print("phase_block top 20 values:")
print(df["phase_block"].value_counts().head(20).to_string())


# C. Text tokens inside amenities and furnished
def token_type(token):
    """Group one text token into a simple type."""
    lower = token.lower().strip()
    if lower == "furnished":
        return "FURNISHED_EXACT"
    if lower.startswith("furnished ") and " in " in lower:
        return "LINK_STYLE"
    if lower.startswith("parking spaces"):
        return "PARKING"
    return "OTHER: " + token[:40]


print("\n=== C. TEXT TOKENS ===")
for column in ["amenities", "furnished"]:
    tokens = df[column].dropna().str.split(";").explode().str.strip()
    print("\n" + column, "- token groups (top 20):")
    print(tokens.map(token_type).value_counts().head(20).to_string())

exact_in_furnished = df["furnished"].str.strip().str.lower() == "furnished"
exact_in_amenities = df["amenities"].str.contains(r"(?:^|;)\s*Furnished\s*(?:;|$)", case=False, na=False, regex=True)
print("\nexact Furnished in furnished column:", exact_in_furnished.sum())
print("exact Furnished token in amenities:", exact_in_amenities.sum())
print("exact Furnished in either column:", (exact_in_furnished | exact_in_amenities).sum())

# Parking number: parking column vs amenities text
number_pattern = r"Parking Spaces\s*:\s*(\d+)"
parking_column = df["parking"].str.extract(number_pattern)[0].astype(float)
parking_amenities = df["amenities"].str.extract(number_pattern)[0].astype(float)
both = parking_column.notna() & parking_amenities.notna()
print("\nrows with a parking number in the parking column:", parking_column.notna().sum())
print("rows with a parking number in amenities:", parking_amenities.notna().sum())
print("rows with a number in amenities but not in the parking column:", (parking_amenities.notna() & parking_column.isna()).sum())
print("rows with both numbers:", both.sum(), "| numbers equal:", (parking_column[both] == parking_amenities[both]).sum())

# D. Sale plot price tails
print("\n=== D. SALE PLOT TAILS (price per sq yd) ===")
plots = df[(df["purpose"] == "sale") & (df["property_type"] == "plot")]
low_cut = plots["price_per_sq_yd"].quantile(0.01)
high_cut = plots["price_per_sq_yd"].quantile(0.99)
tails = [
    ("lowest 1%", plots[plots["price_per_sq_yd"] <= low_cut], low_cut),
    ("highest 1%", plots[plots["price_per_sq_yd"] >= high_cut], high_cut),
]
for name, tail, cut in tails:
    print("\n" + name, "| rows:", len(tail), "| cut at price per sq yd:", round(cut))
    print("area sq yd quartiles:", tail["area_sq_yd"].quantile([0.25, 0.5, 0.75]).round(0).tolist())
    print("top societies:")
    print(tail["society"].value_counts().head(6).to_string())

# E. Very high rents
print("\n=== E. RENT ABOVE 1.5 MILLION ===")
rent = df[df["purpose"] == "rent"]
big_rent = rent[rent["price_pkr"] > 1_500_000]
print("by property type:")
print(big_rent.groupby("property_type").size().to_string())
print("area sq yd quartiles:", big_rent["area_sq_yd"].quantile([0.25, 0.5, 0.75]).round(0).tolist())
print("top societies:")
print(big_rent["society"].value_counts().head(6).to_string())
print("\nrent per sq yd percentiles (1%, 50%, 99%) by type:")
print(rent.groupby("property_type")["price_per_sq_yd"].quantile([0.01, 0.5, 0.99]).unstack().round(0).to_string())
