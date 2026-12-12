-- KHI Atlas views for 2026 area price statistics.
-- Source table: listings (built by src/build_database.py from the stage 4 file).
-- For rent rows, price means monthly rent (inferred from yield checks, not confirmed).

-- v_price_listings: rows that may be used for price statistics.
-- model_ready = 1 removes flagged and invalid rows.
-- Wide areas are left out because their area name is too broad for area statistics.
CREATE OR REPLACE VIEW v_price_listings AS
SELECT
    row_id,
    purpose,
    type_group,
    bedrooms,
    price_pkr,
    area_sq_yd,
    price_per_sq_yd,
    area,
    area_root,
    area_quality
FROM listings
WHERE model_ready = 1
  AND area_quality <> 'wide'
  -- commercial plots cost about 4.7 times more per sq yd, so they stay out of plot stats
  AND (type_group <> 'plot' OR is_commercial IS NULL OR is_commercial = 0);

-- v_area_price_stats: price per sq yd by purpose, property type and area.
-- Sale and rent are never mixed. Plots are their own type group.
-- Only groups with 30 or more listings are kept, so no tiny groups appear.
-- Medians are used because prices are skewed.
CREATE OR REPLACE VIEW v_area_price_stats AS
SELECT
    purpose,
    type_group,
    area,
    COUNT(*) AS listings,
    ROUND(MEDIAN(price_per_sq_yd), 2) AS median_price_per_sq_yd,
    ROUND(QUANTILE_CONT(price_per_sq_yd, 0.25), 2) AS p25_price_per_sq_yd,
    ROUND(QUANTILE_CONT(price_per_sq_yd, 0.75), 2) AS p75_price_per_sq_yd,
    ROUND(MEDIAN(price_pkr), 0) AS median_price_pkr,
    ROUND(MEDIAN(area_sq_yd), 1) AS median_area_sq_yd
FROM v_price_listings
GROUP BY purpose, type_group, area
HAVING COUNT(*) >= 30;
