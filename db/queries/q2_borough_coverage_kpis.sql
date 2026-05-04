-- =============================================================================
-- q2_borough_coverage_kpis.sql
-- Research question: RQ2 (how do inspection coverage and rating outcomes vary
-- across the eight pilot boroughs, and what does that reveal about resourcing).
-- Decision supported: cross-borough comparison strip and the choropleth metric
-- toggle on the dashboard.
-- Joins: local_authority, establishment, inspection (filtered to real rows via
--        a CTE that takes the latest non-synthetic inspection per venue), and
--        risk_score.
-- =============================================================================

WITH latest_real_inspection AS (
    SELECT establishment_id, rating_value, inspection_date
    FROM (
        SELECT
            i.establishment_id,
            i.rating_value,
            i.inspection_date,
            ROW_NUMBER() OVER (
                PARTITION BY i.establishment_id
                ORDER BY i.inspection_date DESC
            ) AS rn
        FROM inspection i
        WHERE i.source_extract_date <> DATE '1900-01-01'
    ) ranked
    WHERE rn = 1
),
borough_aggregates AS (
    SELECT
        la.authority_id,
        la.authority_name,
        COUNT(*) FILTER (WHERE NOT e.is_exempt)                                       AS total_live_establishments,
        COUNT(*) FILTER (WHERE rs.composite_score >= 0.75)                            AS critical_overdue_n,
        COUNT(*) FILTER (WHERE lri.rating_value IN ('0', '1', '2'))                   AS low_rated_n,
        COUNT(*) FILTER (WHERE lri.rating_value ~ '^[0-5]$')                          AS rated_numeric_n,
        AVG((CURRENT_DATE - lri.inspection_date))                                     AS avg_days_since,
        COUNT(*) FILTER (
            WHERE lri.inspection_date >= CURRENT_DATE - INTERVAL '365 days'
        )                                                                             AS inspected_last_12mo_n,
        COUNT(*) FILTER (WHERE lri.inspection_date IS NOT NULL)                       AS ever_inspected_n
    FROM local_authority la
    JOIN establishment   e   ON e.authority_id     = la.authority_id
    LEFT JOIN risk_score rs  ON rs.establishment_id = e.establishment_id
    LEFT JOIN latest_real_inspection lri ON lri.establishment_id = e.establishment_id
    GROUP BY la.authority_id, la.authority_name
)
SELECT
    authority_name,
    total_live_establishments,
    ROUND(100.0 * critical_overdue_n   / NULLIF(total_live_establishments, 0), 2) AS pct_critical_overdue,
    ROUND(100.0 * low_rated_n          / NULLIF(rated_numeric_n, 0),          2) AS pct_low_rated_0_to_2,
    ROUND(avg_days_since,                                                     0) AS avg_days_since_last_inspection,
    ROUND(100.0 * inspected_last_12mo_n / NULLIF(ever_inspected_n, 0),        2) AS pct_inspected_in_last_12_months
FROM borough_aggregates
ORDER BY pct_critical_overdue DESC NULLS LAST,
         pct_low_rated_0_to_2 DESC NULLS LAST;

-- -----------------------------------------------------------------------------
-- Sample output (all 8 boroughs, captured against Supabase on 2026-05-04):
--
-- authority_name          total_live  pct_critical_overdue  pct_low_rated_0_to_2  avg_days_since_last_inspection  pct_inspected_in_last_12_months
-- Hillingdon              2557        0.47                  5.62                  686                             38.79
-- Ealing                  2579        0.47                  5.05                  801                             34.18
-- Westminster             5318        0.41                  6.71                  536                             41.45
-- Hammersmith and Fulham  1851        0.38                  3.10                  886                             51.94
-- Kensington and Chelsea  2575        0.35                  5.87                  772                             42.32
-- Brent                   1757        0.28                  2.87                  687                             35.73
-- Harrow                  2149        0.19                  2.72                  799                             26.33
-- Hounslow                1919        0.05                  0.81                  441                             44.75
--
-- Plausibility: Westminster has the largest live cohort (5318) and the highest
-- share of low-rated venues (6.71%). Hounslow has the lowest critical-overdue
-- rate, consistent with its short avg_days_since_last_inspection (441).
-- -----------------------------------------------------------------------------
