-- v_area_yield: gross rental yield by area and property type.
-- Built on v_price_listings (model_ready rows, wide areas left out).
-- Plots are left out because there is almost no plot rent data.
-- Sale and rent medians are taken separately, then combined per group, never per listing.
-- Rent is treated as monthly (inferred from yield checks, not confirmed).
-- gross_yield_percent = 12 x median rent per sq yd / median sale price per sq yd.
-- This is a gross yield from asking prices and asking rents. It has no costs and no vacancy.
-- A group needs 10 or more sale listings and 10 or more rent listings.
CREATE OR REPLACE VIEW v_area_yield AS
WITH group_stats AS (
    SELECT
        area,
        type_group,
        purpose,
        COUNT(*) AS listings,
        MEDIAN(price_per_sq_yd) AS median_per_sq_yd
    FROM v_price_listings
    WHERE type_group <> 'plot'
    GROUP BY area, type_group, purpose
),
sale_groups AS (
    SELECT * FROM group_stats WHERE purpose = 'sale'
),
rent_groups AS (
    SELECT * FROM group_stats WHERE purpose = 'rent'
)
SELECT
    s.area,
    s.type_group,
    s.listings AS sale_listings,
    r.listings AS rent_listings,
    ROUND(s.median_per_sq_yd, 2) AS median_sale_per_sq_yd,
    ROUND(r.median_per_sq_yd, 2) AS median_rent_per_sq_yd,
    ROUND(100 * 12 * r.median_per_sq_yd / s.median_per_sq_yd, 2) AS gross_yield_percent
FROM sale_groups AS s
INNER JOIN rent_groups AS r
    ON s.area = r.area AND s.type_group = r.type_group
WHERE s.listings >= 10
  AND r.listings >= 10;
