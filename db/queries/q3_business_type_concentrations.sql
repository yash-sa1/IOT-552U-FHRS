-- =============================================================================
-- q3_business_type_concentrations.sql
-- Research question: RQ3 (which business types disproportionately produce
-- low-rated venues, warranting targeted compliance campaigns).
-- Decision supported: the LEHC's annual sector-level intervention plan.
-- Joins: business_type, establishment, inspection (latest real row per venue
--        via CTE) and risk_score.
-- Filter: types with at least 30 establishments to remove long-tail noise.
-- =============================================================================

WITH latest_real_inspection AS (
    SELECT establishment_id, rating_value
    FROM (
        SELECT
            i.establishment_id,
            i.rating_value,
            ROW_NUMBER() OVER (
                PARTITION BY i.establishment_id
                ORDER BY i.inspection_date DESC
            ) AS rn
        FROM inspection i
        WHERE i.source_extract_date <> DATE '1900-01-01'
    ) ranked
    WHERE rn = 1
)
SELECT
    bt.type_name,
    bt.risk_class,
    COUNT(DISTINCT e.establishment_id)                                            AS count_establishments,
    ROUND(
        AVG(CASE WHEN lri.rating_value ~ '^[0-5]$' THEN lri.rating_value::numeric END),
        2
    )                                                                             AS avg_current_rating_numeric,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE lri.rating_value IN ('0', '1', '2'))
              / NULLIF(COUNT(*) FILTER (WHERE lri.rating_value ~ '^[0-5]$'), 0),
        2
    )                                                                             AS pct_low_rated,
    ROUND(AVG(rs.composite_score)::numeric, 4)                                    AS avg_composite_score
FROM business_type bt
JOIN establishment e  ON e.business_type_id  = bt.business_type_id
LEFT JOIN risk_score rs  ON rs.establishment_id = e.establishment_id
LEFT JOIN latest_real_inspection lri ON lri.establishment_id = e.establishment_id
WHERE e.is_exempt = FALSE
GROUP BY bt.type_name, bt.risk_class
HAVING COUNT(DISTINCT e.establishment_id) >= 30
ORDER BY pct_low_rated DESC NULLS LAST,
         avg_composite_score DESC NULLS LAST
LIMIT 15;

-- -----------------------------------------------------------------------------
-- Sample output (top 5 of 13 returned types, captured against Supabase on 2026-05-04):
--
-- type_name                 risk_class  count_establishments  avg_current_rating_numeric  pct_low_rated  avg_composite_score
-- Retailers - other          2           3338                  4.34                        6.82           0.3346
-- Takeaway/sandwich shop     4           2061                  4.35                        5.81           0.4443
-- Restaurant/Cafe/Canteen    3           9442                  4.49                        5.39           0.3625
-- Manufacturers/packers      4            202                  4.62                        4.03           0.4137
-- Distributors/Transporters  1            120                  4.68                        3.90           0.2349
--
-- Plausibility: takeaways and small retailers carry the highest share of
-- ratings 0 to 2, supporting the case for sector-targeted compliance work.
-- The avg_composite_score for takeaways (0.44) outranks restaurants (0.36)
-- once the type_risk_weight is applied, even though their pct_low_rated values
-- are similar. This is the prioritisation signal RQ3 asks for.
-- -----------------------------------------------------------------------------
