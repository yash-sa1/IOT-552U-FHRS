-- =============================================================================
-- views.sql
-- Read-only views in the public schema. These give the dashboard a small,
-- stable surface area against the schema in db/schema.sql; the underlying
-- table layout can change without rewriting Supabase queries on the web side.
-- Idempotent: every view is dropped and recreated on apply.
-- =============================================================================

DROP VIEW IF EXISTS v_priority_worklist           CASCADE;
DROP VIEW IF EXISTS v_borough_kpis                CASCADE;
DROP VIEW IF EXISTS v_business_type_concentrations CASCADE;
DROP VIEW IF EXISTS v_borough_rating_distribution CASCADE;
DROP VIEW IF EXISTS v_establishment_points        CASCADE;
DROP VIEW IF EXISTS v_kpi_summary                 CASCADE;

-- ----------------------------------------------------------------------------
-- v_priority_worklist  (RQ1, mirrors db/queries/q1_top_priority_worklist.sql)
-- The view returns every live establishment with a risk score; the dashboard
-- applies its own LIMIT for pagination.
-- ----------------------------------------------------------------------------
CREATE VIEW v_priority_worklist AS
SELECT
    e.establishment_id,
    e.fhrs_id,
    e.business_name,
    bt.type_name,
    bt.risk_class,
    la.authority_name,
    a.postcode,
    a.latitude,
    a.longitude,
    (
        SELECT MAX(i.inspection_date)
        FROM inspection i
        WHERE i.establishment_id = e.establishment_id
          AND i.source_extract_date <> DATE '1900-01-01'
    ) AS last_real_inspection_date,
    rs.composite_score,
    rs.rating_component,
    rs.recency_component,
    rs.trajectory_delta,
    rs.type_risk_weight,
    CASE
        WHEN rs.composite_score >= 0.75 THEN 'Critical Overdue'
        WHEN rs.composite_score >= 0.50 THEN 'Elevated'
        WHEN rs.composite_score >= 0.25 THEN 'Watch'
        ELSE 'Low Priority'
    END AS priority_band
FROM risk_score    rs
JOIN establishment e  ON e.establishment_id  = rs.establishment_id
JOIN business_type bt ON bt.business_type_id = e.business_type_id
JOIN local_authority la ON la.authority_id   = e.authority_id
JOIN address       a  ON a.address_id        = e.address_id
WHERE e.is_exempt = FALSE;

-- ----------------------------------------------------------------------------
-- v_borough_kpis  (RQ2, mirrors db/queries/q2_borough_coverage_kpis.sql)
-- ----------------------------------------------------------------------------
CREATE VIEW v_borough_kpis AS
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
    authority_id,
    authority_name,
    total_live_establishments,
    ROUND(100.0 * critical_overdue_n   / NULLIF(total_live_establishments, 0), 2) AS pct_critical_overdue,
    ROUND(100.0 * low_rated_n          / NULLIF(rated_numeric_n, 0),          2) AS pct_low_rated_0_to_2,
    ROUND(avg_days_since,                                                     0) AS avg_days_since_last_inspection,
    ROUND(100.0 * inspected_last_12mo_n / NULLIF(ever_inspected_n, 0),        2) AS pct_inspected_in_last_12_months
FROM borough_aggregates;

-- ----------------------------------------------------------------------------
-- v_business_type_concentrations  (RQ3, mirrors q3_business_type_concentrations.sql)
-- ----------------------------------------------------------------------------
CREATE VIEW v_business_type_concentrations AS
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
    bt.business_type_id,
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
GROUP BY bt.business_type_id, bt.type_name, bt.risk_class
HAVING COUNT(DISTINCT e.establishment_id) >= 30;

-- ----------------------------------------------------------------------------
-- v_borough_rating_distribution
-- One row per (borough, rating value), counting live establishments. Powers
-- the small-multiples on the boroughs page.
-- ----------------------------------------------------------------------------
CREATE VIEW v_borough_rating_distribution AS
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
    la.authority_id,
    la.authority_name,
    COALESCE(lri.rating_value, 'AwaitingInspection') AS rating_value,
    COUNT(*) AS n_establishments
FROM local_authority la
JOIN establishment  e   ON e.authority_id     = la.authority_id
LEFT JOIN latest_real_inspection lri ON lri.establishment_id = e.establishment_id
WHERE e.is_exempt = FALSE
GROUP BY la.authority_id, la.authority_name, COALESCE(lri.rating_value, 'AwaitingInspection');

-- ----------------------------------------------------------------------------
-- v_establishment_points
-- Lat/lng + composite_score for the optional point overlay on the choropleth.
-- Drops rows without a geocode (the FSA leaves some addresses ungeocoded) and
-- rows without a risk_score (Awaiting establishments).
-- ----------------------------------------------------------------------------
CREATE VIEW v_establishment_points AS
SELECT
    e.establishment_id,
    e.business_name,
    bt.type_name,
    la.authority_name,
    a.latitude,
    a.longitude,
    rs.composite_score
FROM establishment e
JOIN address       a  ON a.address_id        = e.address_id
JOIN business_type bt ON bt.business_type_id = e.business_type_id
JOIN local_authority la ON la.authority_id   = e.authority_id
JOIN risk_score    rs ON rs.establishment_id = e.establishment_id
WHERE e.is_exempt = FALSE
  AND a.latitude  IS NOT NULL
  AND a.longitude IS NOT NULL;

-- ----------------------------------------------------------------------------
-- v_kpi_summary
-- One-row table powering the top KPI strip on the worklist page.
-- ----------------------------------------------------------------------------
CREATE VIEW v_kpi_summary AS
SELECT
    (SELECT COUNT(*) FROM establishment WHERE NOT is_exempt)                     AS total_live_establishments,
    (SELECT COUNT(*) FROM risk_score WHERE composite_score >= 0.75)              AS critical_overdue_count,
    (SELECT ROUND(AVG(composite_score)::numeric, 4) FROM risk_score)             AS avg_composite_score,
    (SELECT COUNT(*) FROM inspection
        WHERE source_extract_date <> DATE '1900-01-01'
          AND inspection_date >= CURRENT_DATE - INTERVAL '30 days')              AS inspections_last_30_days,
    NOW()                                                                        AS computed_at;
