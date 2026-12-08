# Karachi Property Intelligence

End-to-end data analytics and machine learning project on Karachi real estate listings:
data cleaning, exploratory analysis, SQL insights, price prediction, a similar-property
recommender and a Streamlit web app.

## Status
Work in progress. Project setup is done; data collection is next.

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
- Property Data for Pakistan (Zameen listings with prices, area and coordinates), Open Data Pakistan, organization CHISEL, licensed CC BY. Listings were added between Aug 2018 and Jul 2019 (dataset published May 2020). https://opendata.com.pk/dataset/property-data-for-pakistan
- Raw data files are not stored in this repository.
