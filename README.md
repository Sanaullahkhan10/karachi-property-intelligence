# KHI Atlas - Karachi Property Intelligence

[![CI](https://github.com/Sanaullahkhan10/karachi-property-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/Sanaullahkhan10/karachi-property-intelligence/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-0f5f58.svg)

End-to-end real estate analytics, price estimation, and area intelligence for Karachi: data cleaning across three listing snapshots, DuckDB SQL views, Random Forest and Ridge price models with grouped cross-validation, calibrated prediction intervals, SHAP explanations, regression-controlled feature premiums, an area recommender, a public static showcase (`site/`), and a 6-page Streamlit app (`app/`).

## Live surfaces
- **Public showcase (GitHub Pages):** [sanaullahkhan10.github.io/karachi-property-intelligence](https://sanaullahkhan10.github.io/karachi-property-intelligence/) - Price Map, Budget Explorer, Rent vs Buy & Salary Check, and Area Compare & Share Card.
- **ML Workbench (Streamlit app):** [khi-atlas.streamlit.app](https://khi-atlas.streamlit.app/) (or run it locally with `streamlit run app/streamlit_app.py`) - Overview, Price Estimator (80%/90% ranges + SHAP), Deal Checker, Area Finder, Market Insights (scorecards, KMeans segments, controlled premiums, 2018-19 vs 2026 growth), and Methods & Model Card.

## Screenshots

Pictures of the public showcase page. The live pages are linked above.

| Price map (desktop) | Budget explorer (phone) | Compare two areas (desktop) |
| --- | --- | --- |
| ![Price map of Karachi areas](reports/figures/showcase_map_desktop.png) | ![Budget explorer on a phone](reports/figures/showcase_budget_phone.png) | ![Compare two areas side by side](reports/figures/showcase_compare_desktop.png) |

## Architecture
```mermaid
flowchart LR
    A["Raw Snapshots (2018-19, 2023, 2026)"] --> B["src/ Cleaning & Flags"]
    B --> C["DuckDB SQL Views"]
    C --> D["data/processed/ Aggregates"]
    B --> E["ML Pipeline (RF, Ridge, Intervals, SHAP)"]
    D --> F["Public Showcase (site/ on GitHub Pages)"]
    D --> G["Streamlit App (app/ on Community Cloud)"]
    E --> G
```

## Status
Complete (Phase 8). Implemented: cleaning pipeline for three snapshots (2018-19, 2023, 2026), data quality report, DuckDB SQL layer, 5 executed notebooks, Random Forest + Ridge comparison models with `GroupKFold` unseen-area validation, calibrated 80%/90% intervals, SHAP explanations, area scorecards, KMeans area segments, regression-controlled feature premiums, area recommender with offline evaluation, 4-page public showcase (`site/`), 6-page Streamlit app (`app/`), 476 automated tests (pytest, including Node.js checks of the site logic), and CI.

## Notebooks

<!-- notebooks:start -->
Five executed notebooks read only the committed aggregate tables (no listing rows). Each one has a jupytext .py source and an executed .ipynb with the outputs.

### 01 Market overview
The 2026 asking market on one page: what is listed, price levels by property type, rental yield and growth headlines.

[Open the notebook](notebooks/01_market_overview.ipynb)

![Preview: 01 Market overview](reports/figures/overview_price_levels.png)

### 02 Area prices
Which areas have the highest and the lowest asking prices per sq yd, by property type.

[Open the notebook](notebooks/02_area_prices.ipynb)

![Preview: 02 Area prices](reports/figures/area_prices_sale_house.png)

### 03 Rental yield and value
Which areas give the best gross rental yield, and what you pay per sq yd for it.

[Open the notebook](notebooks/03_yield_value.ipynb)

![Preview: 03 Rental yield and value](reports/figures/yield_top_bottom.png)

### 04 Growth story
How asking prices and rents per sq yd changed since 2018-19, place by place, with uncertainty intervals.

[Open the notebook](notebooks/04_growth_story.ipynb)

![Preview: 04 Growth story](reports/figures/growth_sale_by_place.png)

### 05 Models and explanations
How well the models price a listing in an area they have never seen, how reliable the price ranges are, and what the models use (SHAP).

[Open the notebook](notebooks/05_model_results.ipynb)

![Preview: 05 Models and explanations](reports/figures/model_accuracy_unseen.png)

<!-- notebooks:end -->

## Planned contents
- [x] Data cleaning (PKR prices, area in sq yd and sq ft, Marla and Kanal never guessed)
- [x] Data quality report (reports/data_quality_report.md)
- [x] SQL layer (DuckDB views) and aggregated area tables
- [x] Exploratory analysis notebooks 01 to 04
- [x] Feature engineering (allow list per model family, no price-based features)
- [x] Price prediction models (grouped cross validation on unseen areas, Ridge comparison, honest error metrics, prediction ranges with measured coverage, SHAP explanations), notebook 05
- [x] Area scorecards, KMeans area segments, and regression-controlled feature premiums
- [x] Unit tests (Python + Node JS), ruff, and GitHub Actions CI
- [x] Area recommender (budget and needs search, similar areas, offline evaluation)
- [x] Public static showcase (site/) and 6-page Streamlit app (app/)
- [x] Deployment setup (GitHub Pages workflow, Streamlit config, MIT License, INTERVIEW_QA.md)

## Tech stack
- **Python & ML:** pandas, NumPy, scikit-learn (Random Forest, HistGradientBoosting, Ridge, KMeans), SHAP, DuckDB (SQL), joblib
- **Apps & Viz:** Streamlit, Altair, matplotlib, seaborn, HTML/CSS/JS, MapLibre GL 4.7.1, OpenFreeMap
- **Engineering:** pytest, Node.js test runner, ruff, jupytext, GitHub Actions CI & Pages

## Setup

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    streamlit run app/streamlit_app.py

## Data sources
Three listing snapshots are used. Prices from different years are never merged into one price table.
- **2018-19:** Property Data for Pakistan (Zameen listings with prices, area and coordinates), Open Data Pakistan, organization CHISEL, licensed CC BY. Listings were added between Aug 2018 and Jul 2019 (dataset published May 2020): https://opendata.com.pk/dataset/property-data-for-pakistan . 60,484 Karachi rows (sale and rent); used only for nominal price growth comparison with 2026.
- **2023:** Karachi property prices 2023 from opendata.com.pk (8,414 rows, almost all sale, text price/area, no coordinates, no stated license). Used only as a side note on three areas and never redistributed.
- **2026:** Karachi listings snapshot collected from Zameen.com on 2026-12-08 (25,994 raw rows). Used for the price models and area tables. License is unverified (robots.txt Disallow for Karachi pages); raw data is never committed, and public pages show aggregated statistics and model outputs only.

## Data quality and limits
Full details: `reports/data_quality_report.md` and `INTERVIEW_QA.md`.
- 25,994 raw rows, 24,692 kept (removed 450 not found, 2 prices in thousands, 850 strong duplicates); 24,447 (99.0%) marked `model_ready`.
- 5,426 repeated key rows are flagged and kept; sensitivity is reported separately (`checked_no_repeats` in `reports/tuned_metrics.csv`).
- Coordinates are area-level pins, not exact street addresses.
- Rent is treated as monthly (inferred from 4.27% median gross yield, unconfirmed).
- Sale and rent are always analysed separately. Areas are in sq yd (1 sq yd = 9 sq ft); Marla and Kanal are never converted by guessing.
- Built year is known for ~24% of rows; no furnished tag means unknown; unknown parking stays missing.

<!-- growth:start -->
## Price growth by place (2018-19 to 2026)

How much did asking prices per sq yd change between the 2018-19 snapshot and the 2026 snapshot? The table is built per place, property type and purpose. Only places with at least 30 usable listings in both snapshots are included.

![Sale price growth by place](reports/figures/growth_sale_by_place.png)

![Rent growth by place](reports/figures/growth_rent_by_place.png)

Results (all numbers come from `data/processed/growth_by_place.csv`):

- Sale: 29 place and property type groups, typical ratio 1.98 (median of the place ratios), place ratios from 1.34 to 4.51. Precision labels: 19 high, 8 medium, 2 low.
- Rent: 31 place and property type groups, typical ratio 2.32 (median of the place ratios), place ratios from 1.56 to 3.11. Precision labels: 13 high, 12 medium, 6 low.

How to read the charts: each dot is the ratio 2026 / 2018-19 of the median price per sq yd for one place and property type. The bar is a 95 percent bootstrap interval (2,000 draws, seed 42, each snapshot resampled separately). The marker fill is the precision label: high if the interval width is 15 percent of the ratio or less and both snapshots have 50 or more rows, low if the width is above 25 percent, medium otherwise. The dashed line is the median of the place ratios, not a city ratio.

Limits:

- These are asking prices from listings, not final sale prices, in nominal PKR (no inflation adjustment).
- Only flats, houses and portions are compared, because the 2018-19 file has no plots. Rows flagged by the price and area checks are left out. Wide areas from the cleaning step (for example Gadap Town and University Road) are left out too.
- The intervals and the precision label show sampling noise only. Repeated listings are kept, and the bootstrap treats every listing as independent.
- Rent: the sources do not state the rent period. Rent looks monthly in both files (gross yield check on 40 common places, median yield ratio 1.21), so the rent ratios assume the same period in both files. This is not confirmed.
- 2018-19 areas are given in Marla and Kanal. The factors 1 Marla = 25 sq yd and 1 Kanal = 500 sq yd were tested on the data. This is evidence, not proof.
- The old files have no building age or quality. A size band check changed the place ratios by about 2 to 7 percent at the median, so size mix is not the main driver, but other differences between the snapshots remain.
- The 2023 file was scraped for only Bahria Town Karachi, DHA Defence and Clifton, so it is not citywide and is not part of this table.
<!-- growth:end -->

<!-- sql:start -->
## SQL layer and 2026 area tables

The cleaned 2026 file is loaded into a local DuckDB database. SQL views then calculate the area statistics, and the results are exported as small aggregate tables. The database file stays on the local machine (it holds listing rows and is git-ignored). Only the aggregate tables are committed.

- `listings` table: all 24,692 rows of the stage 4 file, with their flags. No row is deleted; the views decide what is used.
- `v_price_listings` (`sql/01_area_price_views.sql`): rows that are model ready, without wide areas.
- `v_area_price_stats` (`sql/01_area_price_views.sql`): median and quartile price per sq yd by purpose, property type and area, for groups with 30 or more listings.
- `v_area_yield` (`sql/02_area_yield_view.sql`): gross rental yield by area and property type, for groups with 10 or more sale and 10 or more rent listings. Plots are not included.

Rebuild everything in this order:

```
python src/build_database.py
python src/run_sql_views.py
python src/export_area_prices.py
python src/export_area_yield.py
```

Each script checks its result against pandas or against the data before it saves anything. The two committed tables are `data/processed/area_price_stats_2026.csv` and `data/processed/area_yield_2026.csv`.

### Area price table

Median price per sq yd for 210 groups of purpose, property type and area. Sale and rent are never mixed. Together the groups cover 14,321 of 23,422 usable listings (61 percent):

| Purpose | Type | Usable listings | Area groups | Listings covered | Covered |
| --- | --- | ---: | ---: | ---: | ---: |
| rent | flat | 3,359 | 34 | 2,260 | 67% |
| rent | house | 2,240 | 17 | 1,429 | 64% |
| rent | other | 843 | 1 | 50 | 6% |
| rent | plot | 1 | 0 | 0 | 0% |
| rent | portion | 1,693 | 9 | 843 | 50% |
| sale | flat | 3,443 | 31 | 1,920 | 56% |
| sale | house | 3,490 | 27 | 1,973 | 57% |
| sale | other | 848 | 1 | 37 | 4% |
| sale | plot | 7,229 | 89 | 5,743 | 79% |
| sale | portion | 276 | 1 | 66 | 24% |

### Area yield table

Gross yield = 12 x median monthly rent per sq yd / median sale price per sq yd, calculated per area and property type, never per listing. The table has 118 groups (flat 66, house 36, other 11, portion 5). The median group yield is 4.25 percent (10th to 90th percentile: 3.04 to 5.54).

Limits:

- These are asking prices and asking rents from listings, not final prices, in nominal PKR.
- Rent is treated as monthly. This is inferred from the yield checks and not confirmed by the source.
- The yield is a gross figure. It has no costs, no vacancy and no negotiation discount.
- Groups with fewer than 30 listings (10 for the yield) are not shown, so small areas are missing. Coverage differs by type (see the table above), and types spread over many small areas have low coverage.
- 62 of 118 yield groups have only 10 to 19 sale or rent listings and are noisy. Read them together with the listing counts in the table.
- Flagged rows and wide areas are left out. An area name can combine several smaller societies with different price levels, so the median describes the area name, not each society.
<!-- sql:end -->

<!-- model:start -->
## Price models and explanations (2026)

The models learn from the 2026 snapshot only (listings collected on 2026-12-08). Homes for sale, homes for rent and plots for sale each have their own model. Every family is tested on areas the model has never seen: each area is held out once (grouped cross validation), so the numbers show how well a model prices a listing in a new part of Karachi. All prices are asking prices, not sale prices.

### Accuracy on new areas

Median error is the median absolute percentage error between the estimate and the asking price: half of the listings are closer than this number. The baseline is the median price per sq yd of the same area and property type. Listings without a price reference in their area (too few similar listings, or a very wide area) are reported separately as not checked. The table shows checked listings.

| Model family | Listings tested | Baseline | Random forest | Boosting | Forest within 20 percent | Forest, random split |
|---|---|---|---|---|---|---|
| Homes for sale | 7,240 | 37.7 | 17.1 | 16.7 | 56.7 | 10.3 |
| Homes for rent | 7,389 | 30.4 | 14.6 | 16.0 | 62.7 | 11.7 |
| Plots for sale | 6,728 | 66.7 | 22.4 | 24.2 | 44.7 | 9.8 |

Median error in percent on listings from areas the model never saw. The column 'Forest within 20 percent' is the share of listings (in percent) whose estimate is within 20 percent of the asking price. The last column shows the same forest on a random split, where areas are shared between training and test.

Against the baseline, the random forest cuts the median error for homes for sale from 37.7 to 17.1 percent, homes for rent from 30.4 to 14.6 percent and plots for sale from 66.7 to 22.4 percent. Listings that are not checked are harder: the forest has a median error of 21.4, 20.4 and 36.8 percent for the same three families.

The random split looks better than the new-area result because listings from the same area are in both the training and the test data. The new-area numbers are the honest test and the headline.

Boosting is within 1.8 points of the forest in every family. Tuning the boosting model (reports/tuned_metrics.csv) changed its median error by -0.2 to +0.5 points, so tuning gave no reliable gain. A random forest with fixed settings is used for all three families.

![Median error on new areas](reports/figures/model_accuracy_unseen.png)

### Price ranges

Each estimate comes with an 80 percent and a 90 percent range. The ranges are built from the errors the model made on unseen areas, by property segment and by whether the listing is checked. Coverage is how often the asking price fell inside the range, measured on listings from areas the model never saw.

| Model family | Listings | Group | 80 percent range covers | 90 percent range covers |
|---|---|---|---|---|
| Homes for sale | 7,240 | Checked | 79.3 | 89.1 |
| Homes for sale | 909 | Not checked | 80.1 | 88.0 |
| Homes for rent | 7,389 | Checked | 79.7 | 89.3 |
| Homes for rent | 792 | Not checked | 77.0 | 87.6 |
| Plots for sale | 6,728 | Checked | 78.7 | 89.4 |
| Plots for sale | 1,387 | Not checked | 77.6 | 88.8 |

Coverage is in percent of listings. The 80 percent range covered 77.0 to 80.1 percent of the listings and the 90 percent range 87.6 to 89.4 percent: close to the target. Ranges for listings that are not checked are 1.4 to 2.4 times wider than for checked listings. The grouping of the ranges was chosen on the same out-of-fold data, so the measured coverage is slightly optimistic.

![Range coverage](reports/figures/interval_coverage.png)

### What the models use

SHAP splits each estimate into pushes from the features. The table adds the pushes up by feature group (mean absolute push as a share of the total, in percent) on a fixed random sample of up to 1,500 listings per family. SHAP shows how the models use their inputs. It does not show what causes prices.

| Model family | Location (latitude, longitude, distance to the centre) | Area size | Bedrooms and bathrooms | All other features |
|---|---|---|---|---|
| Homes for sale | 33 | 38 | 21 | 9 |
| Homes for rent | 38 | 32 | 21 | 9 |
| Plots for sale | 60 | 33 | - | 7 |

Together, location and area size make up 70 to 93 percent of the importance. Shares are rounded.

A positive push raises the estimated price and a negative push lowers it. The table shows the average push of the smallest and the largest area band.

| Model family | Smallest area band | Largest area band |
|---|---|---|
| Homes for sale | -51.0 percent | +136.4 percent |
| Homes for rent | -44.3 percent | +101.0 percent |
| Plots for sale | -49.8 percent | +237.9 percent |

![Feature importance](reports/figures/shap_importance.png)

### Limits
- The models describe one asking-price snapshot. They do not give valuations or sale prices.
- Estimates for listings without a price reference in their area are less accurate and their ranges are wider.
- Coordinates are area-level pins, so effects of single streets are not captured.
- tuned_metrics.csv rows for homes for rent were computed before one feature was dropped, so they use an earlier feature list.
- No model is deployed yet. The saved models and the Streamlit app come later.

Full tables: reports/model_metrics.csv, reports/tuned_metrics.csv, reports/interval_coverage.csv, reports/shap_importance.csv and reports/shap_direction.csv. Notebook: [05 Models and explanations](notebooks/05_model_results.ipynb).
<!-- model:end -->

<!-- recommender:start -->
## Area recommender

Give it a purpose, a property type and a budget, for example as one plain English sentence, and it returns areas of Karachi that fit. It works only on aggregated area statistics (areas with 30 or more listings), never on single listings.

Try the example searches: `python src/run_search_demo.py`

### How it works
- A rule based parser reads money (lakh, crore), sizes (sq yd, sq ft), purpose, property type, area names and needs. An unclear place or a missing budget stops the search instead of being guessed.
- Areas whose lower quartile price is above the budget are left out.
- The default order is the estimated number of listings priced from 70 to 100 percent of the budget, worked out from each area's price quartiles and listing count.
- A need named in the search (low price, rental yield, price growth, central location) is combined with that order and gets twice its weight.
- A separate function finds similar areas from price per sq yd, typical size and distance to the city centre.

### Offline evaluation
There is no user data, so the test is a proxy. A listing held out from the area table gives the budget and size, and each order is scored by where that listing's own area appears. Hit at 3 means it is in the first three. The table is the average of six purpose and property type groups, with the size given and a budget of 1.2 times the listing price.

| Order | Hit at 1 | Hit at 3 | Hit at 10 | MRR |
|---|---|---|---|---|
| First design: weighted needs score | 7.7 | 20.1 | 58.1 | 0.209 |
| Most listings (popularity) | 23.2 | 49.3 | 77.7 | 0.406 |
| Listings near the budget (default) | 31.1 | 59.9 | 88.1 | 0.494 |

The first design did worse than simply listing the areas with the most listings, so it was replaced. The new order was adopted only after passing a rule fixed before the run: at least 2 points better than that baseline on hit at 3, and clearly worse in no group.

- With the budget equal to the listing price: hit at 3 is 47.0 for the default order and 42.7 for popularity (higher in 5 of 6 groups).
- Without a size: hit at 3 is 54.8 for the default order and 47.9 for popularity (higher in 5 of 6 groups).

### Variety of results
Coverage is the share of areas that appear at least once across nine budgets. Parent mix is the share of different parent societies inside one list. Values are averages over the groups. Rent portion has only 9 areas, so the top 10 columns average five groups, not six.

| Order | Coverage, top 3 | Coverage, top 10 | Parent mix, top 3 | Parent mix, top 10 |
|---|---|---|---|---|
| Default | 51.2 | 90.0 | 71.0 | 54.8 |
| Most listings (popularity) | 36.8 | 65.8 | 76.5 | 58.1 |

The default order shows many more areas than the popularity order, but one list repeats blocks of the same society more often.

### Limits
- The test is built from listings, so an order that counts listings has an advantage. It does not show what a user would choose.
- The new order was tested on a second random split of the same data, not on new data.
- The 70 percent band and the weight of a named need are not tuned, and searches with named needs were not evaluated.
- The score only ranks the areas of one search: a score of 0 does not mean an area is bad.
- Price per sq yd usually falls as size grows, so estimates for unusual sizes are less reliable.
- Similar areas use three numbers and have not been evaluated.
- Listing titles are not used (no text similarity such as TF-IDF): the recommender works only on area aggregates.
- Marla and kanal sizes in a search are not converted, and the number of bedrooms is not used.

Full tables: reports/availability_eval.csv (in it, recommender means the first design and matching means the default), reports/diversity_eval.csv and reports/recommender_eval.csv (first design on an earlier split, so its numbers differ).
<!-- recommender:end -->
