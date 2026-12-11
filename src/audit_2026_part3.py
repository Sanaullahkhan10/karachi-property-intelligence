"""Part 3 of the 2026 audit: root causes behind the suspicious columns.

Read-only. Prints counts and short category values only.
Never prints title, url or description.
"""
import pandas as pd

FILE_PATH = "data/raw/karachi_2026.csv"
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)

df = pd.read_csv(FILE_PATH, low_memory=False)

# The last word of price_text is the price unit (crore, lakh, thousand, arab)
df["price_unit"] = df["price_text"].str.findall(r"[A-Za-z]+").str[-1].str.lower()

# A. Price unit by purpose (does any unit appear in the wrong purpose?)
print("=== A. PRICE UNIT BY PURPOSE ===")
print(pd.crosstab(df["price_unit"], df["purpose"]).to_string())

# B. Listings priced in arab (1 billion or more)
print("\n=== B. ARAB LISTINGS ===")
arab = df[df["price_unit"] == "arab"]
print(arab.groupby(["purpose", "property_type"]).size().to_string())
print(arab["price_pkr"].describe().round(0).to_string())

# C. Furnished column: is it a real attribute or a category-link text?
print("\n=== C. FURNISHED COLUMN ===")
furnished = df["furnished"]
has_text = furnished.notna()
print("is_furnished equals 'text is not missing' (share of rows):", (df["is_furnished"] == has_text.astype(int)).mean())
link_style = furnished.str.contains(r"For (?:Rent|Sale) in", na=False, regex=True)
print("rows with furnished text:", has_text.sum())
print("  of which look like a category link:", link_style.sum())
print("  plain values (top 15):")
print(furnished[has_text & ~link_style].str[:40].value_counts().head(15).to_string())
# Does the link text name the row's own society?
own_society_count = 0
for text, society in zip(furnished[link_style], df.loc[link_style, "society"]):
    if str(society) in text:
        own_society_count += 1
print("  link-style text that contains the row's own society name:", own_society_count)
print("rows with unfurnished or semi text:", furnished.str.contains("unfurnished|semi", case=False, na=False).sum())

# D. Amenities: which separator is used, and what are the common values?
print("\n=== D. AMENITIES ===")
amenities = df["amenities"].dropna()
for character in [",", ";", "|", "\n", "/", " - "]:
    print("rows containing", repr(character), ":", amenities.str.contains(character, regex=False).sum())
print("most common values (only values with 30 or more rows):")
value_counts = amenities.str[:70].value_counts()
print(value_counts[value_counts >= 30].head(15).to_string())
print("amenities_count vs amenities missing:")
print(pd.crosstab(df["amenities_count"], df["amenities"].isna()).to_string())

# E. Parking: missing text became 0
print("\n=== E. PARKING ===")
parking_missing = df["parking"].isna()
print("parking text missing and parking_spaces == 0 (share):", (df.loc[parking_missing, "parking_spaces"] == 0).mean())
many = df[df["parking_spaces"] > 10]
print("rows with parking_spaces above 10, by type:")
print(many.groupby("property_type").size().to_string())
print("those values:", sorted(many["parking_spaces"].unique()))

# F. What is the 'other' type? Keyword counts in title only, no titles printed
print("\n=== F. WHAT IS OTHER? ===")
other_titles = df.loc[df["property_type"] == "other", "title"].str.lower()
print("total other rows:", len(other_titles))
for word in ["shop", "office", "commercial", "warehouse", "factory", "farm", "penthouse", "room", "building", "hostel", "studio", "basement", "showroom", "land", "villa", "bungalow", "apartment", "flat", "house", "plot", "portion"]:
    print(word, other_titles.str.contains(word, regex=False).sum())

# G. Near duplicates (same property posted more than once)
print("\n=== G. NEAR DUPLICATES ===")
print("rows sharing a description with another row:", df["description"].duplicated(keep=False).sum())
key_columns = ["purpose", "property_type", "society", "phase_block", "price_pkr", "area_sq_yd", "bedrooms"]
print("key columns:", key_columns)
print("rows sharing the same key with another row:", df.duplicated(subset=key_columns, keep=False).sum())
print("rows removed if we keep the first of each key:", df.duplicated(subset=key_columns, keep="first").sum())

# H. Outlier candidates (counts only)
print("\n=== H. OUTLIER CANDIDATES ===")
sale = df[df["purpose"] == "sale"]
rent = df[df["purpose"] == "rent"]
print("sale price below 1 million:", (sale["price_pkr"] < 1_000_000).sum())
print("sale price below 2 million:", (sale["price_pkr"] < 2_000_000).sum())
print("sale price above 1 billion:", (sale["price_pkr"] > 1_000_000_000).sum())
print("rent below 10,000:", (rent["price_pkr"] < 10_000).sum())
print("rent above 1.5 million:", (rent["price_pkr"] > 1_500_000).sum())
print("area below 30 sq yd:", (df["area_sq_yd"] < 30).sum())
print("area above 2,000 sq yd:", (df["area_sq_yd"] > 2000).sum())
print("area above 5,000 sq yd:", (df["area_sq_yd"] > 5000).sum())
print("\nSale price per sq yd percentiles by type (1%, 5%, 50%, 95%, 99%):")
print(sale.groupby("property_type")["price_per_sq_yd"].quantile([0.01, 0.05, 0.5, 0.95, 0.99]).unstack().round(0).to_string())

# I. Society vs location text (for standardisation)
print("\n=== I. SOCIETY vs LOCATION (top 15 pairs) ===")
pairs = df.groupby(["society", "location"]).size().sort_values(ascending=False).head(15)
print(pairs.to_string())
print("\nunique location values inside the top 6 societies:")
for name in df["society"].value_counts().head(6).index:
    print(name, df.loc[df["society"] == name, "location"].nunique())

# J. Coordinate detail: one point per society or per listing?
print("\n=== J. COORDINATES (top 8 societies) ===")
rounded = df.assign(lat4=df["latitude"].round(4), lon4=df["longitude"].round(4))
for name in df["society"].value_counts().head(8).index:
    group = rounded[rounded["society"] == name]
    unique_points = group[["lat4", "lon4"]].drop_duplicates().shape[0]
    print(name, "| listings", len(group), "| unique coordinate points", unique_points)
