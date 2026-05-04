-- ============================================================================
-- FHRS Inspection Prioritisation Platform - Database Schema
-- Target: PostgreSQL 15+ (Supabase managed)
-- Implements Figure 1 (ERD) from the project report.
-- All tables are 3NF; surrogate single-column PKs; explicit FKs; CHECK constraints
-- on enumerated domains; partial indexes on the hot reads served by the dashboard.
-- ============================================================================

-- Idempotent rebuild for development. In production, schema changes go through
-- the versioned migration pattern described in the Deployment & Maintenance
-- section of the report.
DROP TABLE IF EXISTS risk_score CASCADE;
DROP TABLE IF EXISTS inspection CASCADE;
DROP TABLE IF EXISTS establishment CASCADE;
DROP TABLE IF EXISTS address CASCADE;
DROP TABLE IF EXISTS business_type CASCADE;
DROP TABLE IF EXISTS local_authority CASCADE;
DROP FUNCTION IF EXISTS set_updated_at CASCADE;

-- ----------------------------------------------------------------------------
-- 1. local_authority
-- ----------------------------------------------------------------------------
CREATE TABLE local_authority (
    authority_id        SMALLSERIAL PRIMARY KEY,
    fsa_authority_code  VARCHAR(8)  NOT NULL UNIQUE,
    authority_name      VARCHAR(80) NOT NULL,
    contact_email       VARCHAR(120),
    contact_url         VARCHAR(200),
    scheme_type         VARCHAR(8)  NOT NULL DEFAULT 'FHRS'
                                    CHECK (scheme_type IN ('FHRS', 'FHIS')),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE local_authority IS
    'The 8 pilot West/NW London boroughs plus headroom for pan-London expansion.';

-- ----------------------------------------------------------------------------
-- 2. business_type (look-up table normalised out of the FSA feed)
-- ----------------------------------------------------------------------------
CREATE TABLE business_type (
    business_type_id    SMALLSERIAL PRIMARY KEY,
    fsa_type_id         SMALLINT    NOT NULL UNIQUE,
    type_name           VARCHAR(80) NOT NULL,
    -- risk_class: 1 (low) to 5 (high). Set by the LEHC based on hazard analysis,
    -- consumed by the type_risk_weight component of risk_score.
    risk_class          SMALLINT    NOT NULL DEFAULT 3
                                    CHECK (risk_class BETWEEN 1 AND 5),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE business_type IS
    'FSA business type taxonomy with LEHC-assigned risk classification.';

-- ----------------------------------------------------------------------------
-- 3. address (1:1 with establishment; separated for normalisation and to
--     enable later joins on postcode to ONS deprivation indices without
--     touching the establishment table).
-- ----------------------------------------------------------------------------
CREATE TABLE address (
    address_id  BIGSERIAL    PRIMARY KEY,
    line_1      VARCHAR(120),
    line_2      VARCHAR(120),
    postcode    VARCHAR(10),
    latitude    DECIMAL(9, 6),
    longitude   DECIMAL(9, 6),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    -- Defensive sanity check: London bounding box.
    CONSTRAINT chk_address_in_greater_london CHECK (
        latitude  IS NULL OR latitude  BETWEEN 51.25 AND 51.70
    ),
    CONSTRAINT chk_address_lng_range CHECK (
        longitude IS NULL OR longitude BETWEEN -0.55 AND  0.35
    )
);

CREATE INDEX idx_address_postcode ON address (postcode);

-- ----------------------------------------------------------------------------
-- 4. establishment (the spine entity)
-- ----------------------------------------------------------------------------
CREATE TABLE establishment (
    establishment_id    BIGSERIAL    PRIMARY KEY,
    fhrs_id             BIGINT       NOT NULL UNIQUE,
    business_name       VARCHAR(160) NOT NULL,
    authority_id        SMALLINT     NOT NULL
                                     REFERENCES local_authority(authority_id),
    business_type_id    SMALLINT     NOT NULL
                                     REFERENCES business_type(business_type_id),
    address_id          BIGINT       NOT NULL UNIQUE
                                     REFERENCES address(address_id),
    is_exempt           BOOLEAN      NOT NULL DEFAULT FALSE,
    first_seen_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    last_ingested_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_establishment_authority ON establishment (authority_id);
CREATE INDEX idx_establishment_type      ON establishment (business_type_id);
-- Partial index: only live (non-exempt) establishments hit the worklist.
CREATE INDEX idx_establishment_live
    ON establishment (authority_id) WHERE is_exempt = FALSE;

-- ----------------------------------------------------------------------------
-- 5. inspection (history table; one row per inspection event over time)
-- ----------------------------------------------------------------------------
CREATE TABLE inspection (
    inspection_id              BIGSERIAL    PRIMARY KEY,
    establishment_id           BIGINT       NOT NULL
                                            REFERENCES establishment(establishment_id)
                                            ON DELETE CASCADE,
    inspection_date            DATE         NOT NULL,
    -- rating_value is VARCHAR not SMALLINT because FSA permits 'Exempt' and
    -- 'AwaitingInspection' alongside the numeric 0-5 scale.
    rating_value               VARCHAR(20)  NOT NULL
                                            CHECK (rating_value IN
                                                ('0','1','2','3','4','5',
                                                 'Exempt','AwaitingInspection',
                                                 'AwaitingPublication')),
    -- Component scores: lower is better. NULL where rating is non-numeric.
    hygiene_score              SMALLINT     CHECK (hygiene_score IN (0,5,10,15,20,25)),
    structural_score           SMALLINT     CHECK (structural_score IN (0,5,10,15,20,25)),
    confidence_in_management   SMALLINT     CHECK (confidence_in_management IN (0,5,10,20,30)),
    source_extract_date        DATE         NOT NULL,
    created_at                 TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    -- An establishment can only have one inspection on a given date.
    CONSTRAINT uq_inspection_per_day UNIQUE (establishment_id, inspection_date)
);

CREATE INDEX idx_inspection_establishment_date
    ON inspection (establishment_id, inspection_date DESC);
CREATE INDEX idx_inspection_date ON inspection (inspection_date);

-- ----------------------------------------------------------------------------
-- 6. risk_score (materialised current score; one row per live establishment)
-- ----------------------------------------------------------------------------
CREATE TABLE risk_score (
    risk_score_id      BIGSERIAL    PRIMARY KEY,
    establishment_id   BIGINT       NOT NULL UNIQUE
                                    REFERENCES establishment(establishment_id)
                                    ON DELETE CASCADE,
    -- All components and the composite are normalised to [0, 1].
    composite_score    DECIMAL(6,4) NOT NULL
                                    CHECK (composite_score BETWEEN 0 AND 1),
    rating_component   DECIMAL(6,4) NOT NULL
                                    CHECK (rating_component BETWEEN 0 AND 1),
    recency_component  DECIMAL(6,4) NOT NULL
                                    CHECK (recency_component BETWEEN 0 AND 1),
    -- trajectory_delta in [-1, 1]: positive means rating got worse.
    trajectory_delta   DECIMAL(6,4) NOT NULL
                                    CHECK (trajectory_delta BETWEEN -1 AND 1),
    type_risk_weight   DECIMAL(6,4) NOT NULL
                                    CHECK (type_risk_weight BETWEEN 0 AND 1),
    computed_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- Hot-path index: the "show me the top-N priority worklist" query.
CREATE INDEX idx_risk_score_composite_desc
    ON risk_score (composite_score DESC);

-- ----------------------------------------------------------------------------
-- updated_at trigger (applied to tables that mutate after insert)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_local_authority_updated
    BEFORE UPDATE ON local_authority
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_establishment_updated
    BEFORE UPDATE ON establishment
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ----------------------------------------------------------------------------
-- Reference data: seed the 8 pilot boroughs so the ingest script can lookup
-- by fsa_authority_code on first run.
-- ----------------------------------------------------------------------------
INSERT INTO local_authority (fsa_authority_code, authority_name, contact_email, contact_url, scheme_type) VALUES
    ('508', 'Brent',                      'foodsafety@brent.gov.uk',                'https://www.brent.gov.uk',                  'FHRS'),
    ('512', 'Ealing',                     'foodsafety@ealing.gov.uk',               'https://www.ealing.gov.uk',                 'FHRS'),
    ('516', 'Hammersmith and Fulham',     'foodsafety@lbhf.gov.uk',                 'https://www.lbhf.gov.uk',                   'FHRS'),
    ('518', 'Harrow',                     'environmentalhealth@harrow.gov.uk',      'https://www.harrow.gov.uk',                 'FHRS'),
    ('519', 'Hillingdon',                 'envhealth@hillingdon.gov.uk',            'https://www.hillingdon.gov.uk',             'FHRS'),
    ('520', 'Hounslow',                   'foodsafety@hounslow.gov.uk',             'https://www.hounslow.gov.uk',               'FHRS'),
    ('522', 'Kensington and Chelsea',     'environmentalhealth@rbkc.gov.uk',        'https://www.rbkc.gov.uk',                   'FHRS'),
    ('533', 'Westminster',                'foodsafety@westminster.gov.uk',          'https://www.westminster.gov.uk',            'FHRS');

-- Note: fsa_authority_code values above are placeholders that the ingest script
-- will reconcile against the FSA Authorities API on first run, updating any
-- mismatches. This is the safer pattern than hard-coding stale values.

-- ============================================================================
-- End of schema.sql
-- ============================================================================
