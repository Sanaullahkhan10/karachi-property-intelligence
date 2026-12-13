"""Step 6.6a: test a new default order for the area recommender.

Step 6.5b showed that the default ranking finds a listing's own area less often than the
most-listings order. Here "listings near your budget" is compared with that order on a new
random split of the same data. The adoption rule below was fixed before the first run.
"""
import json
from pathlib import Path

import pandas as pd

from area_profile_utils import build_area_profiles
from availability import matching_listings
from recommender import OLD_WEIGHTS
from recommender_eval_utils import (
    bootstrap_gap,
    compare_price_stats,
    hit_flags,
    price_stats,
    rank_metrics,
    rank_of,
    sort_areas,
    split_train_test,
    usable_listings,
    verdict_from_interval,
)
from run_recommender_eval import (
    CONFIG_FILE,
    GROWTH_FILE,
    HEADLINE,
    MIN_QUERIES,
    PINS_FILE,
    PRICE_FILE,
    SETTINGS,
    STAGE4_FILE,
    TEST_SHARE,
    YIELD_FILE,
    ask,
    build_queries,
    group_lookup,
    pct,
)

SPLIT_SEED = 7  # step 6.5b used 42
# Rule: adopt the new order only if it beats popularity by this many hit@3 points in the
# headline setting and is clearly worse in no group.
MIN_GAIN_POINTS = 2.0
OUTPUT_FILE = "reports/availability_eval.csv"
REPORT_FILE = ".notes/step_6_6a_report.txt"
RANKERS = ["recommender", "no_low_price", "popularity", "matching"]


def adopt_matching(gain_points, worse_groups):
    """Apply the adoption rule."""
    return gain_points >= MIN_GAIN_POINTS and worse_groups == 0


def order_by_matching(areas, matching, listings):
    """Most listings near the budget first; then most listings, then area name."""
    return sorted(areas, key=lambda name: (-matching[name], -listings[name], name))


def run_setting(setting, queries, profiles):
    """One row per search: the rank of the true area under every order."""
    records = []
    cache = {}
    for row in queries.itertuples():
        key = (row.purpose, row.type_group)
        if key not in cache:
            cache[key] = group_lookup(profiles, row.purpose, row.type_group)
        group_profile, listings_by_area, _ = cache[key]
        current = ask(setting, row, group_profile, OLD_WEIGHTS)
        no_low_price = ask(setting, row, group_profile, dict(OLD_WEIGHTS, low_price=0.0))
        shipped = ask(setting, row, group_profile)
        size = float(row.area_sq_yd) if setting["use_size"] else None
        budget = float(row.price_pkr) * setting["slack"]
        matching = matching_listings(group_profile, budget, size)
        orders = {
            "recommender": current,
            "no_low_price": no_low_price,
            "popularity": sort_areas(current, listings_by_area, True),
            "matching": order_by_matching(current, matching, listings_by_area),
        }
        # The default ranking in use must be the order that was tested
        if shipped != orders["matching"]:
            raise SystemExit("STOP: the default ranking differs from the tested order")
        record = {"purpose": row.purpose, "type_group": row.type_group}
        for ranker in RANKERS:
            record["rank_" + ranker] = rank_of(orders[ranker], row.area)
        records.append(record)
    return pd.DataFrame(records)


def summarise(setting_name, results):
    """Metrics per group, and the matching minus popularity gap in hit@3 per group."""
    rows = []
    gaps = []
    for (purpose, type_group), part in results.groupby(["purpose", "type_group"]):
        if len(part) < MIN_QUERIES:
            continue
        for ranker in RANKERS:
            row = {"setting": setting_name, "group": purpose + " " + type_group}
            row.update({"ranker": ranker, "queries": len(part)})
            row.update(rank_metrics(part["rank_" + ranker]))
            rows.append(row)
        gap, low, high = bootstrap_gap(
            hit_flags(part["rank_matching"], 3), hit_flags(part["rank_popularity"], 3)
        )
        gaps.append(
            {
                "group": purpose + " " + type_group,
                "gap": pct(gap),
                "low": pct(low),
                "high": pct(high),
                "verdict": verdict_from_interval(low, high),
            }
        )
    return pd.DataFrame(rows), gaps


def main():
    usable = usable_listings(pd.read_csv(STAGE4_FILE, low_memory=False))
    saved = pd.read_csv(PRICE_FILE, keep_default_na=False)
    problems = compare_price_stats(price_stats(usable), saved)
    if problems:
        raise SystemExit("STOP: rebuilt price table differs: " + "; ".join(problems))

    train, test = split_train_test(usable, TEST_SHARE, SPLIT_SEED)
    with open(CONFIG_FILE, encoding="utf-8") as handle:
        config = json.load(handle)
    profiles = build_area_profiles(
        price_stats(train),
        pd.read_csv(YIELD_FILE),
        pd.read_csv(GROWTH_FILE),
        pd.read_csv(PINS_FILE),
        config["centre_latitude"],
        config["centre_longitude"],
    )
    queries, _ = build_queries(test, profiles)

    lines = [f"Split seed {SPLIT_SEED}: {len(queries)} searches. Values are macro averages."]
    tables = []
    decision = ""
    for setting in SETTINGS:
        name = setting["name"]
        table, gaps = summarise(name, run_setting(setting, queries, profiles))
        print(".", end="", flush=True)
        tables.append(table)
        macro = table.groupby("ranker")[["hit_at_1", "hit_at_3", "hit_at_10", "mrr"]].mean()
        lines += ["", "Setting: " + name, f"{'':<14}{'hit@1':>7}{'hit@3':>7}{'hit@10':>8}{'mrr':>7}"]
        for ranker in RANKERS:
            values = macro.loc[ranker]
            lines.append(
                f"{ranker:<14}{pct(values.hit_at_1):>7.1f}{pct(values.hit_at_3):>7.1f}"
                f"{pct(values.hit_at_10):>8.1f}{values.mrr:>7.3f}"
            )
        worse = sum(1 for gap in gaps if gap["verdict"] == "worse")
        better = sum(1 for gap in gaps if gap["verdict"] == "better")
        lines.append(
            f"matching vs popularity (hit@3): better in {better}, worse in {worse} "
            f"of {len(gaps)} groups"
        )
        if name == HEADLINE:
            for gap in gaps:
                lines.append(
                    f"  {gap['group']:<12}{gap['gap']:>7.1f} points "
                    f"({gap['low']:.1f} to {gap['high']:.1f}) {gap['verdict']}"
                )
            gain = pct(macro.loc["matching", "hit_at_3"] - macro.loc["popularity", "hit_at_3"])
            verdict = "ADOPT matching" if adopt_matching(gain, worse) else "KEEP popularity"
            decision = (
                f"RULE (gain {MIN_GAIN_POINTS}+ points, worse in 0 groups): "
                f"gain {gain:.1f}, worse in {worse}: {verdict}"
            )
    print()
    lines += ["", decision, "Limit: new split of the same data, not an independent test."]
    lines.append("Check passed: default ranking equals the tested order in every search.")

    Path("reports").mkdir(exist_ok=True)
    out = pd.concat(tables, ignore_index=True)
    for column in ["hit_at_1", "hit_at_3", "hit_at_10"]:
        out[column] = [pct(value) for value in out[column]]
    out["mrr"] = out["mrr"].round(3)
    out.to_csv(OUTPUT_FILE, index=False)
    Path(".notes").mkdir(exist_ok=True)
    Path(REPORT_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("=== SUMMARY ===")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
