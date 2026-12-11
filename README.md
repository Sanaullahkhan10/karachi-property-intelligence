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
