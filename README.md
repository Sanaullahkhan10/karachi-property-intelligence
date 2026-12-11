# Karachi Property Intelligence

End-to-end data analytics and machine learning project on Karachi real estate listings:
data cleaning, exploratory analysis, SQL insights, price prediction, a similar-property
recommender and a Streamlit web app.

## Status
Work in progress. Setup, data audit and cleaning of the 2026 snapshot are done. Next: tests, then analysis and SQL insights, feature engineering, modeling, a recommender and a Streamlit app.

## Planned contents
- Data cleaning (PKR prices, Marla / Kanal / sq yd area units)
- Exploratory data analysis and market insights
- SQL business questions (for example rental yield by area)
- Price prediction model with explainability (SHAP)
- Similar-property recommender
- Streamlit app

## Tech stack
Python, pandas, scikit-learn, SQL, Streamlit (more will be added)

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
