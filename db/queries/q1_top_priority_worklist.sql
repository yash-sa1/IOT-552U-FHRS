-- =============================================================================
-- q1_top_priority_worklist.sql
-- Research question: RQ1 (which establishments present the highest inspection
-- priority right now, given rating, recency, trajectory, and business type).
-- Decision supported: Officer worklist for the next inspection round.
-- Joins: risk_score, establishment, business_type, local_authority, address,
--        and a correlated subquery on inspection for the latest real visit date.
-- =============================================================================

SELECT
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
WHERE e.is_exempt = FALSE
ORDER BY rs.composite_score DESC,
         e.business_name ASC
LIMIT 50;

-- -----------------------------------------------------------------------------
-- Sample output (top 5 of 50, captured against Supabase on 2026-05-04):
--
-- fhrs_id  business_name        type_name                  risk_class authority_name postcode last_real_inspection_date composite_score rating_component recency_component trajectory_delta type_risk_weight priority_band
-- 727062   Ark Atwood Primary   School/college/university  5          Westminster    W9 2JY   2025-12-01                0.9604          1.0000           0.8415            1.0000           1.0000           Critical Overdue
-- 1576952  Big Mama              Mobile caterer            4          Ealing         E8 2NP   2024-08-07                0.8775          0.8500           1.0000            0.8500           0.8000           Critical Overdue
-- 1456338  Eddie's Bakery        Takeaway/sandwich shop    4          Hillingdon     N4 2AL   2025-09-23                0.8775          0.8500           1.0000            0.8500           0.8000           Critical Overdue
-- 854235   Caves Wagon           Takeaway/sandwich shop    4          Westminster    SW1V 2QP 2024-09-05                0.8550          0.8500           1.0000            0.7000           0.8000           Critical Overdue
-- 470180   100 Hoxton            Restaurant/Cafe/Canteen   3          Ealing         N1 6SG   2025-02-20                0.8375          0.8500           1.0000            0.8500           0.6000           Critical Overdue
--
-- Plausibility: a primary school in Westminster (risk_class 5) with a worsening
-- trajectory tops the worklist, followed by mobile caterers and takeaways at
-- rating 1. All sit in the Critical Overdue band (composite >= 0.75).
-- -----------------------------------------------------------------------------
