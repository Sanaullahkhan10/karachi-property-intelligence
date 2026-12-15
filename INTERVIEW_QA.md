# KHI Atlas â€” Interview Q&A

## 1. Why did you use `GroupKFold` by area instead of only random 5-fold CV?
Random 5-fold CV leaks neighborhood identity when multiple listings from the same society appear in both train and test splits (unseen median APE is 17.1% for `sale_home` vs 10.3% on random folds). `GroupKFold` by `area` measures how well the model generalizes to an area it has never seen.

## 2. Why Random Forest over Ridge or HistGradientBoosting?
- On unseen checked rows (`GroupKFold`), Random Forest achieves **17.1% / 14.6% / 22.4%** median APE (`sale_home` / `rent_home` / `sale_plot`), outperforming both the area-median baseline (**37.7% / 30.4% / 66.7%**) and Ridge linear regression (**20.85% / 19.23% / 29.29%**).
- Tuned HistGradientBoosting showed no reliable gain over Random Forest across folds, while Random Forest natively handles missing values in scikit-learn >= 1.4.

## 3. How did you prevent target leakage?
- Reference medians, `price_ratio`, and `price_check` flags are computed from the target and are strictly excluded from model features (`models/feature_config.json` allow-list + automated test blocking price-derived names).
- `not_checked` rows are never dropped silently; metrics and interval widths are reported separately for `checked` and `not_checked`.

## 4. Why do your feature premiums differ from naive averages?
A naive comparison (e.g., furnished vs non-furnished median price/sq yd) is heavily confounded by area and property sizeâ€”for example, `rent_home` furnished listings show a **+23.9%** raw difference, which drops to **+4.6%** once Ridge regression controls for area, type, size, bedrooms, bathrooms, and distance.

## 5. How are prediction intervals calibrated?
Intervals are built from unseen out-of-fold log errors per `segment_status` (`checked` vs `not_checked`), targeting 80% and 90% coverage (measured coverage: **77.0%â€“79.7%** at 80%, **88.1%â€“89.4%** at 90%). Areas without a price reference (`not_checked`) receive 1.4xâ€“2.4x wider intervals.

## 6. Why did you separate the public showcase (`site/`) from the Streamlit app (`app/`)?
Ordinary Karachi residents want fast, mobile-first tools (map, budget explorer, rent-or-buy check, shareable comparison card) without waiting for a Python server or 34 MB models to cold-start. Static HTML/JS on GitHub Pages handles public discovery, while Streamlit handles interactive ML inference and SHAP explanations.