"""Build the feature table for the price models (step 4.2).

Reads the stage 4 file, keeps model_ready rows and adds features that do not use
the price. Saves data/interim/features_2026.csv (git-ignored, listing rows) and
models/feature_config.json (feature lists and centre point, no listing data).
Short summary on screen, full copy in .notes/check_features_build.txt.
"""

import json
import os

import numpy as np
import pandas as pd

from feature_utils import (
    FEATURES_BY_FAMILY,
    build_feature_table,
    check_no_leakage,
    find_centre,
)
from format_utils import format_half_up
from report_utils import num, pct

STAGE4_FILE = "data/interim/karachi_2026_stage4.csv"
FEATURE_FILE = "data/interim/features_2026.csv"
CONFIG_FILE = "models/feature_config.json"
LOG_FILE = ".notes/check_features_build.txt"

log = []


def say(text=""):
    log.append(str(text))
    print(text)


# ---------- 1. Leakage guard, load, build ----------
leaky = check_no_leakage(FEATURES_BY_FAMILY)
if leaky:
    raise SystemExit("Price based features are not allowed: " + ", ".join(leaky))

df = pd.read_csv(STAGE4_FILE)
ready = df[df["model_ready"] == 1]
centre_lat, centre_lon = find_centre(ready)
table = build_feature_table(df, centre_lat, centre_lon)
dropped = len(ready) - len(table)
rent_plot_rows = int(((ready["purpose"] == "rent") & (ready["type_group"] == "plot")).sum())

# ---------- 2. Checks (nothing is saved if one fails) ----------
checks = [
    ("row_id is unique", bool(table["row_id"].is_unique)),
    ("log_price and log_area_sq_yd are finite", bool(np.isfinite(table[["log_price", "log_area_sq_yd"]]).all().all())),
    ("no missing in target, family, area, purpose", bool(table[["log_price", "model_family", "area", "purpose"]].notna().all().all())),
    ("distance is missing only where coordinates are missing",
     bool(table["dist_centre_km"].isna().equals(table["latitude"].isna() | table["longitude"].isna()))),
    ("only the model families remain", set(table["model_family"]) == set(FEATURES_BY_FAMILY)),
    ("dropped rows = rent plot rows", dropped == rent_plot_rows),
    ("every feature column exists", all(name in table.columns for names in FEATURES_BY_FAMILY.values() for name in names)),
]
failed = [name for name, ok in checks if not ok]

# ---------- 3. Short summary ----------
say("=== FEATURE TABLE SUMMARY ===")
say("model_ready rows " + num(len(ready)) + " | kept " + num(len(table)) + " | dropped " + num(dropped) + " (rent plot, no model)")
say("centre point (median pin): " + format_half_up(centre_lat, 4) + ", " + format_half_up(centre_lon, 4))
for family, features in FEATURES_BY_FAMILY.items():
    part = table[table["model_family"] == family]
    dist = part["dist_centre_km"].dropna()
    say("")
    say(family + " | rows " + num(len(part)) + " | areas " + num(part["area"].nunique())
        + " | checked rows " + pct(int((part["price_check"] == "ok").sum()), len(part)))
    say("  distance km: median " + format_half_up(dist.median(), 1) + " | p95 " + format_half_up(dist.quantile(0.95), 1)
        + " | max " + format_half_up(dist.max(), 1))
    missing = []
    for name in features:
        n_missing = int(part[name].isna().sum())
        if n_missing > 0:
            missing.append(name + " " + pct(n_missing, len(part)))
    say("  missing: " + (", ".join(missing) if missing else "none"))
say("")
say("checks passed: " + str(len(checks) - len(failed)) + " of " + str(len(checks)))
for name in failed:
    say("FAILED: " + name)

# ---------- 4. Save ----------
if not failed:
    table.to_csv(FEATURE_FILE, index=False)
    config = {
        "target": "log_price",
        "centre_latitude": centre_lat,
        "centre_longitude": centre_lon,
        "features": FEATURES_BY_FAMILY,
    }
    os.makedirs("models", exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
        f.write("\n")
    say("saved: " + FEATURE_FILE + " (" + num(len(table)) + " rows, " + num(len(table.columns)) + " columns), " + CONFIG_FILE)

with open(LOG_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(log))
if failed:
    raise SystemExit(1)
