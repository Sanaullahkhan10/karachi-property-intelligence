"""Read-only inspection of the 2018-19 and 2023 raw files (phase 3, step 3.1).

For each file it prints a SHORT summary and saves the full report in .notes.
Columns that may hold links, agents, titles, descriptions or contacts are never
shown as values. Nothing is changed. Only the two report files are written.
"""
import os
import re

import pandas as pd

FILES = [
    ("2018_2019", "data/raw/zameen_2018_2019.csv"),
    ("2023", "data/raw/karachi_2023.csv"),
]
REPORT_FOLDER = ".notes"
PRIVATE_PATTERN = "url|link|href|agent|agency|phone|mobile|contact|email|title|descr|whatsapp"
PLACE_PATTERN = "location|city|society|province|district|town|region|neighbo|sector|block|phase"
UNIT_PATTERN = "price|area|size|cost|rent|total"
DATE_PATTERN = "date|added|time"
MAX_LOW_CARD = 15            # a column with at most this many values gets value counts
KARACHI_LAT = (24.7, 25.6)   # rough box around Karachi, only used for counting
KARACHI_LON = (66.6, 67.6)
SHORT_LIMIT = 3              # how many columns of one kind go into the short summary

full_lines = []


def short(text=""):
    """Print one line and keep it for the full report."""
    print(text)
    full_lines.append(str(text))


def full(text=""):
    """Keep one line for the full report only."""
    full_lines.append(str(text))


def matches(name, pattern):
    """True if the column name contains one of the words in the pattern."""
    return re.search(pattern, name.lower()) is not None


def is_text(series):
    """True for text columns (not numbers, not true or false)."""
    return not pd.api.types.is_numeric_dtype(series)


def is_number(series):
    """True for number columns."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def number(value):
    """Format a number for one line."""
    return format(value, ",.8g")


def top_values(series, how_many):
    """Return the most common values as one line, long values are cut."""
    counts = series.value_counts(dropna=False).head(how_many)
    parts = []
    for key, count in counts.items():
        parts.append(str(key)[:30] + " " + str(count))
    return ", ".join(parts)


def read_file(path):
    """Read a csv file. Try utf-8 first, then latin-1."""
    for encoding in ["utf-8-sig", "latin-1"]:
        try:
            return pd.read_csv(path, low_memory=False, encoding=encoding), encoding
        except UnicodeDecodeError:
            continue
    raise SystemExit("cannot read " + path)


def column_line(frame, name):
    """One line per column: type, missing, unique and the range of numbers."""
    series = frame[name]
    text = (
        name + " | " + str(series.dtype)
        + " | missing " + format(series.isna().mean() * 100, ".1f") + "%"
        + " | unique " + str(series.nunique())
    )
    if matches(name, PRIVATE_PATTERN):
        text += " | PRIVATE, values never shown"
    elif is_number(series) and series.notna().any():
        text += (
            " | min " + number(series.min())
            + " | p50 " + number(series.median())
            + " | max " + number(series.max())
        )
    return text


def show_ids(frame):
    """For id columns: how many values are unique."""
    for name in frame.columns:
        if matches(name, r"(^|_)id($|_)"):
            short(
                "id column " + name + ": unique " + str(frame[name].nunique())
                + " of " + str(len(frame)) + " rows"
            )


def show_value_counts(frame):
    """Value counts of columns with few values (private and place columns are skipped)."""
    shown = 0
    for name in frame.columns:
        series = frame[name]
        if matches(name, PRIVATE_PATTERN):
            continue
        if is_text(series) and matches(name, PLACE_PATTERN):
            continue  # place columns have their own section
        if series.nunique() > MAX_LOW_CARD:
            continue
        line = "values of " + name + ": " + top_values(series, MAX_LOW_CARD)
        if is_text(series) and shown < SHORT_LIMIT + 1:
            short(line)
            shown += 1
        else:
            full(line)


def show_places(frame):
    """Place columns: how many values, top places and how many rows say karachi."""
    shown = 0
    for name in frame.columns:
        series = frame[name]
        if matches(name, PRIVATE_PATTERN) or not is_text(series):
            continue
        if not matches(name, PLACE_PATTERN):
            continue
        karachi = int(series.astype(str).str.lower().str.contains("karachi").sum())
        line = (
            "place column " + name + ": unique " + str(series.nunique())
            + " | rows containing karachi " + str(karachi)
            + " | top: " + top_values(series, 6)
        )
        if shown < SHORT_LIMIT:
            short(line)
            shown += 1
        else:
            full(line)
        full("top 25 of " + name + ": " + top_values(series, 25))


def show_units(frame):
    """Price and area stored as text: show only the letters (units) without the digits."""
    shown = 0
    for name in frame.columns:
        series = frame[name]
        if matches(name, PRIVATE_PATTERN) or not is_text(series):
            continue
        if not matches(name, UNIT_PATTERN):
            continue
        words = series.dropna().astype(str).str.replace(r"[\d.,\s]+", " ", regex=True).str.strip()
        words = words.replace("", "(digits only)")
        line = "text units in " + name + ": " + top_values(words, 8)
        if shown < SHORT_LIMIT:
            short(line)
            shown += 1
        else:
            full(line)


def show_numbers(frame):
    """Full report only: quantiles of every number column."""
    for name in frame.columns:
        series = frame[name]
        if matches(name, PRIVATE_PATTERN) or not is_number(series) or series.notna().sum() == 0:
            continue
        parts = []
        for q in [0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99]:
            parts.append("p" + format(q * 100, "g") + " " + number(series.quantile(q)))
        full("numbers in " + name + ": " + " | ".join(parts))


def show_coordinates(frame):
    """Latitude and longitude: present, inside a rough Karachi box, distinct pairs."""
    lat_names = [n for n in frame.columns if matches(n, "latitude|^lat$")]
    lon_names = [n for n in frame.columns if matches(n, "longitude|^lon$|^lng$|^long$")]
    if not lat_names or not lon_names:
        short("coordinates: no latitude and longitude columns found")
        return
    lat = pd.to_numeric(frame[lat_names[0]], errors="coerce")
    lon = pd.to_numeric(frame[lon_names[0]], errors="coerce")
    inside = lat.between(*KARACHI_LAT) & lon.between(*KARACHI_LON)
    pairs = pd.DataFrame({"lat": lat, "lon": lon}).dropna().drop_duplicates()
    short(
        "coordinates " + lat_names[0] + " and " + lon_names[0]
        + ": present " + str(int((lat.notna() & lon.notna()).sum()))
        + " | inside Karachi box " + str(int(inside.sum()))
        + " | exactly 0 " + str(int(((lat == 0) | (lon == 0)).sum()))
        + " | distinct pairs " + str(len(pairs))
    )


def show_dates(frame):
    """Text columns that look like dates: how many can be read, earliest and latest."""
    for name in frame.columns:
        series = frame[name]
        if matches(name, PRIVATE_PATTERN) or not matches(name, DATE_PATTERN):
            continue
        if not is_text(series):
            continue
        try:
            parsed = pd.to_datetime(series, errors="coerce", format="mixed")
        except (ValueError, TypeError):
            short("date column " + name + ": could not be parsed")
            continue
        readable = int(parsed.notna().sum())
        if readable == 0:
            example = str(series.dropna().astype(str).head(1).tolist())[:40]
            short("date column " + name + ": no value readable as a date | first value " + example)
        else:
            short(
                "date column " + name + ": readable " + str(readable) + " of " + str(len(series))
                + " | earliest " + str(parsed.min().date()) + " | latest " + str(parsed.max().date())
            )


def inspect_file(label, path):
    """Inspect one file, print the short summary and save the full report."""
    full_lines.clear()
    frame, encoding = read_file(path)
    size_mb = round(os.path.getsize(path) / 1024 / 1024, 1)
    short("=" * 50)
    short("FILE " + label + " | " + path + " | " + str(size_mb) + " MB | encoding " + encoding)
    short(
        "rows " + str(len(frame)) + " | columns " + str(frame.shape[1])
        + " | full-row duplicates " + str(int(frame.duplicated().sum()))
    )
    short("columns:")
    for name in frame.columns:
        short("  " + column_line(frame, name))
    show_ids(frame)
    show_value_counts(frame)
    show_places(frame)
    show_units(frame)
    show_coordinates(frame)
    show_dates(frame)
    show_numbers(frame)
    out_path = os.path.join(REPORT_FOLDER, "phase3_inspect_" + label + ".txt")
    with open(out_path, "w", encoding="utf-8") as report_file:
        report_file.write("\n".join(full_lines) + "\n")
    print("full report: " + out_path)
    return list(frame.columns)


def main():
    """Inspect both files and compare their column names."""
    for _label, path in FILES:
        if not os.path.exists(path):
            raise SystemExit("missing file: " + path)
    names = {}
    for label, path in FILES:
        names[label] = inspect_file(label, path)
    first = {name.lower() for name in names[FILES[0][0]]}
    second = {name.lower() for name in names[FILES[1][0]]}
    print("=" * 50)
    print("column names in both files (lower case): " + ", ".join(sorted(first & second)))
    print("only in " + FILES[0][0] + ": " + ", ".join(sorted(first - second)))
    print("only in " + FILES[1][0] + ": " + ", ".join(sorted(second - first)))


if __name__ == "__main__":
    main()
