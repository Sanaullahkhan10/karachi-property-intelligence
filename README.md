# Karachi Property Intelligence

End-to-end data analytics and machine learning project on Karachi real estate listings:
data cleaning, exploratory analysis, SQL insights, price prediction, a similar-property
recommender and a Streamlit web app.

## Status
Work in progress. Done: project setup, data audit and cleaning of three listing snapshots (2018-19, 2023, 2026), a data quality report, a DuckDB SQL layer with aggregated area tables, four analysis notebooks, unit tests and CI. Next: feature engineering, price prediction model, similar-property recommender, Streamlit app and deployment.

## Notebooks

<!-- notebooks:start -->
Four executed notebooks read only the committed aggregate tables (no listing rows). Each one has a jupytext .py source and an executed .ipynb with the outputs.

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

<!-- notebooks:end -->

## Planned contents
- [x] Data cleaning (PKR prices, area in sq yd and sq ft, Marla and Kanal for the 2018-19 file)
- [x] Data quality report (reports/data_quality_report.md)
- [x] SQL layer (DuckDB views) and aggregated area tables
- [x] Exploratory analysis notebooks 01 to 04
- [x] Unit tests, ruff and GitHub Actions CI
- [ ] Feature engineering
- [ ] Price prediction model (grouped cross validation, honest error metrics, prediction intervals, SHAP)
- [ ] Similar-property recommender
- [ ] Streamlit app
- [ ] Deployment

## Tech stack
- Used now: Python, pandas, NumPy, DuckDB (SQL), matplotlib, seaborn, Jupyter notebooks (jupytext), pytest, ruff, GitHub Actions
- Planned for modeling and the app: scikit-learn, SHAP, Streamlit

## Setup

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt

## Data sources
Three listing snapshots are used. Prices from different years are never merged into one price table.
- 2018-19: Property Data for Pakistan (Zameen listings with prices, area and coordinates), Open Data Pakistan, organization CHISEL, licensed CC BY. Listings were added between Aug 2018 and Jul 2019 (dataset published May 2020). https://opendata.com.pk/dataset/property-data-for-pakistan . It has 60,484 Karachi rows (sale and rent). Planned use: price growth and geography. It is not cleaned yet.
- 2023: Karachi property prices 2023 from opendata.com.pk. It has 8,414 rows, almost all sale, price and area are stored as text and there are no coordinates. No license is stated for this dataset, so it is used only for analysis and is never redistributed. Planned use: growth comparison and sanity checks. It is not cleaned yet.
- 2026: a file of Karachi listings collected from Zameen.com on 2026-12-08 by a friend (25,994 raw rows). This is the only snapshot used for the price model. The robots.txt file of the site has an explicit Disallow rule for Karachi pages and its terms of use could not be verified, so the license status is unverified. We did not scrape the site ourselves. The person who collected the file is no longer reachable, so the scraper filters and the rent period could not be confirmed.

Raw data files are not stored in this repository. The public app will show aggregated data and model outputs only, never listing titles, links, descriptions or contact details.

## Data quality and limits
These points describe the 2026 snapshot. Full details: reports/data_quality_report.md
- 25,994 raw rows, 24,692 kept. Removed: 450 rows with status not found (no coordinates), 2 sale prices written in thousands and 850 strong duplicates (same key fields and description).
- 24,447 rows (99.0 percent) are marked model ready. Suspicious prices and areas are flagged, not deleted.
- 5,426 rows share their key fields with an earlier row (for example units in the same project). They are flagged and kept, and their effect will be tested.
- Place names come from the two-part location text (child and parent). Small places are rolled up into their parent area. 812 rows stay in small areas and 367 rows are in 5 wide areas, which are left out of area price statistics.
- Coordinates are area-level pins, not exact addresses. 33 of 246 areas have a single pin (2,576 rows).
- Rent is treated as monthly. This is inferred from a median gross yield of 4.27 percent and is not confirmed.
- Sale and rent are always analysed separately. Areas are in square yards (Karachi convention) and 1 square yard is 9 square feet. Marla and Kanal are never converted by guessing.
- Built year is known for only about 24 percent of rows. Furnished status comes only from the exact tag, so no tag means unknown. Unknown parking stays missing, not zero.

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
