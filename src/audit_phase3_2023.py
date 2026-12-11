"""Read-only audit of the 2023 Karachi file: area text, dates, place names and keywords.

Nothing is changed. Listing text (title, description, url, keyword text) is never printed.
The summary goes to the terminal, the full output goes to .notes.
"""
import re

import pandas as pd

FILE_2023 = "data/raw/karachi_2023.csv"
FILE_2026 = "data/interim/karachi_2026_stage4.csv"
REPORT_FILE = ".notes/audit_phase3_2023_output.txt"
MIN_TOKEN_COUNT = 50  # a keyword token is shown only if it appears at least this often

all_lines = []


def say(text=""):
    """Print a line and keep it for the report file."""
    print(text)
    all_lines.append(str(text))


def note(text=""):
    """Keep a line for the report file only."""
    all_lines.append(str(text))


def pattern_of(text):
    """Replace every number by # so that only the format is visible."""
    return re.sub(r"\d[\d,]*(?:\.\d+)?", "#", str(text).strip())


def first_number(text):
    """First number inside a text as a float, or None."""
    found = re.search(r"\d[\d,]*(?:\.\d+)?", str(text))
    if found is None:
        return None
    return float(found.group(0).replace(",", ""))


def split_place(text):
    """Split a place text at commas into lower case parts."""
    parts = []
    for item in str(text).split(","):
        parts.append(item.strip().lower())
    return parts


def share_first_part_in(part_lists, names):
    """Share of rows whose first part is one of the names."""
    hits = 0
    for items in part_lists:
        if items[0] in names:
            hits += 1
    return hits / len(part_lists)


def share_any_part_in(part_lists, names):
    """Share of rows where at least one part is one of the names."""
    hits = 0
    for items in part_lists:
        for item in items:
            if item in names:
                hits += 1
                break
    return hits / len(part_lists)


try:
    d = pd.read_csv(FILE_2023, low_memory=False)
except UnicodeDecodeError:
    d = pd.read_csv(FILE_2023, low_memory=False, encoding="latin-1")
ref = pd.read_csv(FILE_2026, usecols=["area", "area_leaf", "area_root"])
say(f"2023 AUDIT | rows {len(d)}")

# ---------- A. area text ----------
area_text = d["area"].dropna().astype(str)
area_patterns = area_text.map(pattern_of)
pattern_counts = area_patterns.value_counts()
say("")
say(f"A. area text: missing {int(d['area'].isna().sum())} | patterns (number replaced by #)")
for pattern, count in pattern_counts.head(6).items():
    numbers = area_text[area_patterns == pattern].map(first_number).dropna()
    say(f"  {pattern} | rows {count} | number p1 {numbers.quantile(0.01):.0f} "
        f"| p50 {numbers.quantile(0.5):.0f} | p99 {numbers.quantile(0.99):.0f}")
note(pattern_counts.to_string())
missing_by_type = d.groupby(d["type"].fillna("no type"))["area"].agg(
    rows="size", area_missing=lambda s: int(s.isna().sum()))
say("  area missing by type:")
say(missing_by_type.to_string())

# ---------- B. relative dates ----------
date_text = d["date added"].dropna().astype(str).str.strip().str.lower()
parts = date_text.str.extract(r"^(\d+)\s+([a-z]+?)s?\s+ago$")
parts.columns = ["number", "unit"]
parts["number"] = pd.to_numeric(parts["number"])
say("")
say(f"B. date added: missing {int(d['date added'].isna().sum())} | "
    f"not in the form number unit ago: {int(parts['unit'].isna().sum())}")
say(parts.groupby("unit")["number"].agg(["size", "min", "max"]).to_string())
days_per_unit = {"hour": 1 / 24, "day": 1, "week": 7, "month": 30}
age_days = parts["number"] * parts["unit"].map(days_per_unit)
say(f"  approximate age in days: p50 {age_days.median():.0f} | max {age_days.max():.0f}")
no_date = d["date added"].isna()
say(f"  rows without date: {int(no_date.sum())} | also without location: "
    f"{int((no_date & d['location'].isna()).sum())} | with a complete location: "
    f"{int((no_date & d['complete location'].notna()).sum())}")

# ---------- C. complete location ----------
place_text = d["complete location"].dropna().astype(str).str.strip()
part_lists = [split_place(text) for text in place_text]
place_counts = place_text.value_counts()
note(place_counts.to_string())
say("")
say(f"C. complete location: unique {place_text.nunique()}")
parts_per_row = pd.Series([len(items) for items in part_lists]).value_counts().sort_index()
say("  comma parts per row: " + str(parts_per_row.to_dict()))
say("  top places:")
say(place_counts.head(8).to_string())
all_names = set()
say("  share of rows that match a 2026 name (case ignored): first part | any part")
for column in ["area_leaf", "area", "area_root"]:
    names = set(ref[column].dropna().str.lower().str.strip())
    all_names = all_names | names
    say(f"  {column}: {share_first_part_in(part_lists, names):.1%} | "
        f"{share_any_part_in(part_lists, names):.1%}")
unmatched = []
for items in part_lists:
    if not any(item in all_names for item in items):
        unmatched.append(items[0])
say(f"  rows with no part matching any 2026 name: {len(unmatched)}")
say("  top unmatched first parts: " + str(pd.Series(unmatched).value_counts().head(6).to_dict()))

# ---------- D. location against complete location ----------
by_location = d.groupby(d["location"].fillna("no location")).agg(
    rows=("bedrooms", "size"),
    complete_unique=("complete location", "nunique"),
    complete_missing=("complete location", lambda s: int(s.isna().sum())))
say("")
say("D. location against complete location:")
say(by_location.to_string())
no_location = d.loc[d["location"].isna(), "complete location"].dropna().str.strip()
say("  top places of rows without location: " + str(no_location.value_counts().head(5).to_dict()))

# ---------- E. price text, F. counts ----------
price_patterns = d["price"].dropna().astype(str).map(pattern_of).value_counts()
say("")
say(f"E. price text patterns: {price_patterns.head(6).to_dict()}")
say(f"F. bedrooms 0: {int((d['bedrooms'] == 0).sum())} | above 10: {int((d['bedrooms'] > 10).sum())}"
    f" | bathrooms 0: {int((d['bathrooms'] == 0).sum())} | above 10: {int((d['bathrooms'] > 10).sum())}")

# ---------- G. keywords (only counts and common tokens) ----------
keyword_text = d["keywords"].dropna().astype(str)
tokens = []
for text in keyword_text:
    for token in text.split(","):
        tokens.append(token.strip().lower())
token_counts = pd.Series(tokens).value_counts()
common = token_counts[token_counts >= MIN_TOKEN_COUNT]
say("")
say(f"G. keywords: missing {int(d['keywords'].isna().sum())} | rows with comma "
    f"{int(keyword_text.str.contains(',', regex=False).sum())} | semicolon "
    f"{int(keyword_text.str.contains(';', regex=False).sum())} | pipe "
    f"{int(keyword_text.str.contains('|', regex=False).sum())}")
say(f"  distinct tokens {len(token_counts)} | tokens in 50 or more places {len(common)}")
say("  most common tokens: " + str(common.head(10).to_dict()))

with open(REPORT_FILE, "w", encoding="utf-8") as report_file:
    report_file.write("\n".join(all_lines))
say(f"saved: {REPORT_FILE}")
