"""Offline evaluation of the area recommender (step 6.5b).

Idea: hide 20 percent of the usable 2026 listings and rebuild the area price table from the
other 80 percent. Each hidden listing becomes a search (its price as the budget, with or
without its size). The right answer is the listing's own area. We look at where the
recommender puts that area, and compare it with simple orderings of the same areas that
fit the budget: most listings first (popularity) and lowest price per sq yd first (cheapest).

This is a proxy. It tests whether budgets, sizes and the area price table agree with each
other. It does not measure what a person likes.
The ranker called recommender here is the ranking of step 6.5b (OLD_WEIGHTS), so that
these tables can be produced again after the default changed in step 6.6b.
"""

import json
from pathlib import Path

import pandas as pd

from area_profile_utils import build_area_profiles, profile_problems
from format_utils import round_half_up
from recommender import OLD_WEIGHTS, recommend_areas
from recommender_eval_utils import (
    bootstrap_gap,
    compare_price_stats,
    hit_flags,
    price_stats,
    random_metrics,
    rank_metrics,
    rank_of,
    sort_areas,
    split_train_test,
    usable_listings,
    verdict_from_interval,
)

STAGE4_FILE = "data/interim/karachi_2026_stage4.csv"
PRICE_FILE = "data/processed/area_price_stats_2026.csv"
YIELD_FILE = "data/processed/area_yield_2026.csv"
GROWTH_FILE = "data/processed/growth_by_place.csv"
PINS_FILE = "data/interim/area_centroids_2026.csv"
CONFIG_FILE = "models/feature_config.json"
OUTPUT_FILE = "reports/recommender_eval.csv"
GAP_FILE = "reports/recommender_eval_gaps.csv"
REPORT_FILE = ".notes/step_6_5b_report.txt"

SEED = 42
TEST_SHARE = 0.2
MAX_QUERIES_PER_GROUP = 400
MIN_QUERIES = 30  # groups with fewer searches are listed but not averaged or compared
BOOTSTRAP_DRAWS = 2000
SETTINGS = [
    {"name": "size given, budget 1.2 x price", "use_size": True, "slack": 1.2},
    {"name": "size given, budget 1.0 x price", "use_size": True, "slack": 1.0},
    {"name": "no size, budget 1.2 x price", "use_size": False, "slack": 1.2},
]
HEADLINE = SETTINGS[0]["name"]
# Budget and size only: the budget fit alone (ties are broken by listing count)
BUDGET_ONLY_CHOICES = [
    {
        "availability": 0.0,
        "budget_fit": 1.0,
        "low_price": 0.0,
        "yield": 0.0,
        "growth": 0.0,
        "central": 0.0,
        "data": 0.0,
    },
]
RANKERS = ["random", "popularity", "cheapest", "budget_only", "recommender"]
BASELINES = ["popularity", "cheapest", "budget_only"]
METRICS = ["hit_at_1", "hit_at_3", "hit_at_10", "mrr"]
METRIC_LABELS = {
    "hit_at_1": "hit@1 %",
    "hit_at_3": "hit@3 %",
    "hit_at_10": "hit@10 %",
    "mrr": "mrr",
}
VERDICTS = ["better", "worse", "no clear gap"]
LIMITS = [
    "Proxy only: tests budget, size and price table agreement, not what a person likes.",
    "The only right answer is the listing's own area. A neighbour area with similar prices",
    "counts as a miss, so hit rates are conservative.",
    "Yield and growth tables come from all data (not rebuilt from train). They only affect",
    "the default recommender ranking.",
    "One random split. Repeated listings can sit in train and test.",
    "At most 400 searches per group, one search per listing, no real user searches.",
]


def pct(value):
    """A fraction as a percent, rounded half up to 1 decimal."""
    return float(round_half_up(float(value) * 100, 1))


def build_queries(test, profiles):
    """Take up to MAX_QUERIES_PER_GROUP test listings per group, in profiled areas only."""
    parts = []
    shares = {}
    for (purpose, type_group), group_profile in profiles.groupby(["purpose", "type_group"]):
        in_group = test[(test["purpose"] == purpose) & (test["type_group"] == type_group)]
        pool = in_group[in_group["area"].isin(set(group_profile["area"]))]
        shares[(purpose, type_group)] = len(pool) / max(len(in_group), 1)
        take = min(len(pool), MAX_QUERIES_PER_GROUP)
        parts.append(pool.sample(n=take, random_state=SEED))
    return pd.concat(parts, ignore_index=True), shares


def group_lookup(profiles, purpose, type_group):
    """Profile rows of one group and the two lookups the baselines need."""
    rows = profiles[(profiles["purpose"] == purpose) & (profiles["type_group"] == type_group)]
    rows = rows.reset_index(drop=True)
    listings = dict(zip(rows["area"], rows["listings"]))
    price = dict(zip(rows["area"], rows["median_price_per_sq_yd"]))
    return rows, listings, price


def ask(setting, row, group_profile, weights=None):
    """Run the recommender for one test listing; returns the ordered area names."""
    size = float(row.area_sq_yd) if setting["use_size"] else None
    budget = float(row.price_pkr) * setting["slack"]
    ranked = recommend_areas(
        group_profile,
        row.purpose,
        row.type_group,
        budget,
        size_sq_yd=size,
        weights=weights,
        top_n=len(group_profile),
    )
    return list(ranked["area"])


def choose_budget_only_weights(setting, row, group_profile):
    """First weight set in BUDGET_ONLY_CHOICES that the recommender accepts."""
    for weights in BUDGET_ONLY_CHOICES:
        try:
            ask(setting, row, group_profile, weights)
        except ValueError as problem:
            print("weights " + str(weights) + " refused: " + str(problem))
            continue
        return weights
    raise SystemExit("STOP: the recommender refuses every budget only weight set")


def run_setting(setting, queries, profiles, budget_only_weights):
    """Run every search of one setting. Returns one row per search and two counters."""
    records = []
    skipped = 0
    set_mismatch = 0
    cache = {}
    for row in queries.itertuples():
        key = (row.purpose, row.type_group)
        if key not in cache:
            cache[key] = group_lookup(profiles, row.purpose, row.type_group)
        group_profile, listings_by_area, price_by_area = cache[key]
        try:
            recommended = ask(setting, row, group_profile, OLD_WEIGHTS)
            budget_only = ask(setting, row, group_profile, budget_only_weights)
        except ValueError:
            skipped += 1
            continue
        # The budget filter is shared: both lists hold the same areas
        if set(recommended) != set(budget_only):
            set_mismatch += 1
        popularity = sort_areas(recommended, listings_by_area, True)
        cheapest = sort_areas(recommended, price_by_area, False)
        records.append(
            {
                "purpose": row.purpose,
                "type_group": row.type_group,
                "candidates": len(recommended),
                "found": row.area in recommended,
                "rank_popularity": rank_of(popularity, row.area),
                "rank_cheapest": rank_of(cheapest, row.area),
                "rank_budget_only": rank_of(budget_only, row.area),
                "rank_recommender": rank_of(recommended, row.area),
            }
        )
    return pd.DataFrame(records), skipped, set_mismatch


def metric_rows(setting_name, results):
    """Metrics per group and ranker, plus a macro average over groups with enough searches."""
    rows = []
    for (purpose, type_group), part in results.groupby(["purpose", "type_group"]):
        for ranker in RANKERS:
            if ranker == "random":
                values = random_metrics(list(part["candidates"]), list(part["found"]))
            else:
                values = rank_metrics(part["rank_" + ranker])
            row = {
                "setting": setting_name,
                "purpose": purpose,
                "type_group": type_group,
                "ranker": ranker,
                "queries": len(part),
                "coverage": float(part["found"].mean()),
                "mean_candidates": float(part["candidates"].mean()),
            }
            row.update(values)
            rows.append(row)
    table = pd.DataFrame(rows)
    enough = table[table["queries"] >= MIN_QUERIES]
    for ranker in RANKERS:
        part = enough[enough["ranker"] == ranker]
        row = {
            "setting": setting_name,
            "purpose": "all",
            "type_group": "macro average",
            "ranker": ranker,
            "queries": int(part["queries"].sum()),
            "coverage": float(part["coverage"].mean()),
            "mean_candidates": float(part["mean_candidates"].mean()),
        }
        for name in METRICS:
            row[name] = float(part[name].mean())
        rows.append(row)
    return pd.DataFrame(rows)


def gap_rows(setting_name, results):
    """Gap in hit at 3 (recommender minus each baseline) per group, with a bootstrap interval."""
    rows = []
    for (purpose, type_group), part in results.groupby(["purpose", "type_group"]):
        if len(part) < MIN_QUERIES:
            continue
        recommender_hits = hit_flags(part["rank_recommender"], 3)
        for baseline in BASELINES:
            baseline_hits = hit_flags(part["rank_" + baseline], 3)
            gap, low, high = bootstrap_gap(
                recommender_hits, baseline_hits, BOOTSTRAP_DRAWS, SEED
            )
            rows.append(
                {
                    "setting": setting_name,
                    "purpose": purpose,
                    "type_group": type_group,
                    "baseline": baseline,
                    "queries": len(part),
                    "gap_hit_at_3_points": pct(gap),
                    "ci_low_points": pct(low),
                    "ci_high_points": pct(high),
                    "verdict": verdict_from_interval(low, high),
                }
            )
    return pd.DataFrame(rows)


def pick(table, setting_name, purpose, type_group, ranker):
    """The one metrics row for a setting, group and ranker."""
    match = table[
        (table["setting"] == setting_name)
        & (table["purpose"] == purpose)
        & (table["type_group"] == type_group)
        & (table["ranker"] == ranker)
    ]
    return match.iloc[0]


def setting_lines(table, gaps, setting_name, shares, with_groups):
    """Text lines for one setting."""
    lines = ["Setting: " + setting_name]
    names = "".join(f"{name:>12}" for name in RANKERS)
    if with_groups:
        lines.append(f"{'group':<14}{'n':>5}{'in prof%':>9}{'in set%':>8}{'cands':>6}  hit@3 %:")
        lines.append(" " * 42 + names)
        part = table[(table["setting"] == setting_name) & (table["ranker"] == "recommender")]
        for row in part.itertuples():
            if row.purpose == "all":
                continue
            share = shares.get((row.purpose, row.type_group), 0)
            hits = ""
            for name in RANKERS:
                found = pick(table, setting_name, row.purpose, row.type_group, name)
                hits += f"{pct(found.hit_at_3):>12.1f}"
            label = row.purpose + " " + row.type_group
            lines.append(
                f"{label:<14}{row.queries:>5}{pct(share):>9.1f}{pct(row.coverage):>8.1f}"
                f"{row.mean_candidates:>6.1f}  " + hits
            )
    macro = table[(table["setting"] == setting_name) & (table["purpose"] == "all")]
    first = macro.iloc[0]
    lines.append(
        f"Macro average over groups with {MIN_QUERIES}+ searches "
        f"(searches {first.queries}, budget set holds the true area in {pct(first.coverage)} %):"
    )
    lines.append(f"{'':<12}" + names)
    for metric in METRICS:
        values = ""
        for name in RANKERS:
            value = float(macro[macro["ranker"] == name].iloc[0][metric])
            if metric == "mrr":
                values += f"{float(round_half_up(value, 3)):>12.3f}"
            else:
                values += f"{pct(value):>12.1f}"
        lines.append(f"{METRIC_LABELS[metric]:<12}" + values)
    part = gaps[gaps["setting"] == setting_name]
    for baseline in BASELINES:
        verdicts = part[part["baseline"] == baseline]["verdict"]
        counts = {name: int((verdicts == name).sum()) for name in VERDICTS}
        lines.append(
            f"hit@3 recommender vs {baseline}: better in {counts['better']}, "
            f"worse in {counts['worse']}, no clear gap in {counts['no clear gap']} "
            f"of {len(verdicts)} groups"
        )
    return lines


def main():
    stage4 = pd.read_csv(STAGE4_FILE, low_memory=False)
    usable = usable_listings(stage4)

    # 1. The price table rebuilt here must equal the committed table (same rules as the SQL view)
    saved = pd.read_csv(PRICE_FILE, keep_default_na=False)
    problems = compare_price_stats(price_stats(usable), saved)
    if problems:
        print("STOP: the rebuilt price table differs from " + PRICE_FILE)
        for text in problems:
            print("  " + text)
        raise SystemExit(1)

    # 2. Split, then rebuild the area profile from the training part only
    train, test = split_train_test(usable, TEST_SHARE, SEED)
    yield_table = pd.read_csv(YIELD_FILE)
    growth = pd.read_csv(GROWTH_FILE)
    pins = pd.read_csv(PINS_FILE)
    with open(CONFIG_FILE, encoding="utf-8") as handle:
        config = json.load(handle)
    profiles = build_area_profiles(
        price_stats(train),
        yield_table,
        growth,
        pins,
        config["centre_latitude"],
        config["centre_longitude"],
    )
    profile_notes = list(profile_problems(profiles))

    # 3. Searches from the test listings, then one smoke run without error handling
    queries, shares = build_queries(test, profiles)
    first = next(queries.itertuples())
    first_group = group_lookup(profiles, first.purpose, first.type_group)[0]
    ask(SETTINGS[0], first, first_group)
    budget_only_weights = choose_budget_only_weights(SETTINGS[0], first, first_group)

    # 4. Run the three settings
    all_metrics = []
    all_gaps = []
    notes = []
    for setting in SETTINGS:
        results, skipped, mismatch = run_setting(setting, queries, profiles, budget_only_weights)
        print(".", end="", flush=True)
        notes.append(
            f"{setting['name']}: {len(results)} searches, {skipped} skipped, "
            f"{mismatch} with different budget sets"
        )
        all_metrics.append(metric_rows(setting["name"], results))
        all_gaps.append(gap_rows(setting["name"], results))
    print()
    table = pd.concat(all_metrics, ignore_index=True)
    gaps = pd.concat(all_gaps, ignore_index=True)

    # 5. Save the tables (percent with 1 decimal, mrr with 3, rounded half up)
    out = table.copy()
    for name in ["coverage", "hit_at_1", "hit_at_3", "hit_at_10"]:
        out[name + "_pct"] = [pct(value) for value in out[name]]
    out["mrr"] = [float(round_half_up(float(value), 3)) for value in out["mrr"]]
    out["mean_candidates"] = [float(round_half_up(float(v), 1)) for v in out["mean_candidates"]]
    columns = ["setting", "purpose", "type_group", "ranker", "queries", "mean_candidates"]
    columns += ["coverage_pct", "hit_at_1_pct", "hit_at_3_pct", "hit_at_10_pct", "mrr"]
    Path("reports").mkdir(exist_ok=True)
    out[columns].to_csv(OUTPUT_FILE, index=False)
    gaps.to_csv(GAP_FILE, index=False)

    # 6. Report: full text goes to the file, the summary is printed
    head = [
        (f"Split: random {int((1 - TEST_SHARE) * 100)}/{int(TEST_SHARE * 100)}, seed {SEED}; "
        f"train {len(train)} listings, test {len(test)}."),
        f"Self check passed: price table rebuilt from all usable rows equals {PRICE_FILE}.",
        f"Profile groups: {len(profiles)} from train (committed table: {len(saved)}).",
        (f"Searches: {len(queries)} from the test listings "
        f"(up to {MAX_QUERIES_PER_GROUP} per group)."),
    ]
    head.append("Budget only weights: " + str(budget_only_weights))
    head += notes
    if profile_notes:
        head.append("profile_problems on the train profile: " + "; ".join(profile_notes[:5]))
    summary = list(head)
    full = list(head)
    for setting in SETTINGS:
        is_headline = setting["name"] == HEADLINE
        summary.append("")
        summary += setting_lines(table, gaps, setting["name"], shares, is_headline)
        full.append("")
        full += setting_lines(table, gaps, setting["name"], shares, True)
    full.append("")
    full.append("Limits:")
    full += ["  " + text for text in LIMITS]
    summary.append("")
    summary.append("Limits and per group tables for the other settings: " + REPORT_FILE)
    Path(REPORT_FILE).write_text("\n".join(full) + "\n", encoding="utf-8")
    print("=== SUMMARY ===")
    print("\n".join(summary))


if __name__ == "__main__":
    main()
