"""Part 2 of the 2026 audit: units, sale vs rent and suspicious derived columns.

Read-only. Never prints title, url or description.
"""
import pandas as pd

FILE_PATH = "data/raw/karachi_2026.csv"
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)

df = pd.read_csv(FILE_PATH, low_memory=False)

# A. Medians by purpose and property type (shows if flat areas look like sq yd or sq ft)
print("=== A. MEDIANS BY PURPOSE AND TYPE ===")
summary = df.groupby(["purpose", "property_type"]).agg(
    rows=("price_pkr", "size"),
    median_price=("price_pkr", "median"),
    median_sq_yd=("area_sq_yd", "median"),
    median_price_per_sq_yd=("price_per_sq_yd", "median"),
)
print(summary.round(0).to_string())

# B. Price percentiles, sale and rent separately
print("\n=== B. PRICE PERCENTILES BY PURPOSE (0.1%, 1%, 50%, 99%, 99.9%) ===")
for purpose in ["sale", "rent"]:
    subset = df[df["purpose"] == purpose]
    print(purpose)
    print(subset["price_pkr"].quantile([0.001, 0.01, 0.5, 0.99, 0.999]).round(0).to_string())

# C. Last word of area_text and price_text = the unit used by the source
print("\n=== C. UNIT WORDS ===")
area_unit = df["area_text"].str.findall(r"[A-Za-z]+").str[-1].str.lower()
price_unit = df["price_text"].str.findall(r"[A-Za-z]+").str[-1].str.lower()
print("area_text units:")
print(area_unit.value_counts(dropna=False).head(10).to_string())
print("price_text units:")
print(price_unit.value_counts(dropna=False).head(10).to_string())

# D. Example rows: original text next to the parsed numbers
print("\n=== D. AREA EXAMPLES BY TYPE ===")
unique_areas = df.drop_duplicates("area_text")
for prop_type in unique_areas["property_type"].unique():
    group = unique_areas[unique_areas["property_type"] == prop_type]
    sample = group.sample(min(6, len(group)), random_state=42)
    print("\n" + prop_type)
    print(sample[["area_text", "area_sq_yd", "area_sq_ft"]].to_string(index=False))

print("\n=== E. PRICE EXAMPLES BY PURPOSE ===")
unique_prices = df.drop_duplicates("price_text")
for purpose in ["sale", "rent"]:
    group = unique_prices[unique_prices["purpose"] == purpose]
    sample = group.sample(min(6, len(group)), random_state=42)
    print("\n" + purpose)
    print(sample[["price_text", "price_pkr"]].to_string(index=False))

# F. Furnished and parking: raw text next to the derived number
print("\n=== F. FURNISHED TEXT vs is_furnished (top 12) ===")
furnished_key = df["furnished"].astype(str).str[:30]
print(df.groupby(furnished_key)["is_furnished"].agg(["size", "mean"]).sort_values("size", ascending=False).head(12).to_string())
print("\n=== PARKING TEXT vs parking_spaces (top 10) ===")
parking_key = df["parking"].astype(str).str[:30]
print(df.groupby(parking_key)["parking_spaces"].agg(["size", "median", "max"]).sort_values("size", ascending=False).head(10).to_string())

# G. Is amenities_count capped? Compare with the real number of items in the text
print("\n=== G. AMENITIES: real item count vs amenities_count ===")
real_items = df["amenities"].str.count(",") + 1
print("real items per listing:")
print(real_items.describe().round(1).to_string())
print("amenities_count values:")
print(df["amenities_count"].value_counts().sort_index().to_string())

# H. Missing values by property type (plots have no bedrooms, so some missing is normal)
print("\n=== H. MISSING % BY TYPE ===")
check_columns = ["bedrooms", "bathrooms", "floor_num", "property_age"]
missing_by_type = df.groupby("property_type")[check_columns].apply(lambda g: g.isna().mean() * 100)
print(missing_by_type.round(0).to_string())

# I. Societies: size of the biggest and how many are tiny
print("\n=== I. SOCIETIES ===")
society_counts = df["society"].value_counts()
print(society_counts.head(12).to_string())
print("societies with fewer than 30 listings:", (society_counts < 30).sum(), "of", len(society_counts))
