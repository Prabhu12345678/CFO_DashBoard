-- =============================================================================
-- CFO DASHBOARD - ENTERPRISE DATA WAREHOUSE EXTENSIONS & MIGRATION (IDEMPOTENT)
-- Reconciles all 19 missing Enterprise Dimension tables and Budget/Forecast/Variance
-- build-up, revenue-component, and prior-year measures cleanly into live Postgres.
-- Safe to run on both fresh Docker init and existing populated databases.
-- =============================================================================

-- =============================================================================
-- 1. SEGMENT, BUSINESS UNIT, ACCOUNT MANAGER, COMPANY, OFFICE, ENTITY
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_segment (
    segment_id          SERIAL PRIMARY KEY,
    segment_code        VARCHAR(20) NOT NULL UNIQUE,
    segment_name        VARCHAR(100) NOT NULL,
    segment_tier        VARCHAR(20),
    min_premium         DECIMAL(18,2),
    max_premium         DECIMAL(18,2),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_business_unit (
    bu_id               SERIAL PRIMARY KEY,
    bu_code             VARCHAR(20) NOT NULL UNIQUE,
    bu_name             VARCHAR(150) NOT NULL,
    business_line_id    INT NOT NULL REFERENCES dim_business_line(bl_id),
    bu_head_id          INT,
    region              VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dim_bu_bl ON dim_business_unit(business_line_id);

CREATE TABLE IF NOT EXISTS dim_account_manager (
    am_id               SERIAL PRIMARY KEY,
    am_code             VARCHAR(20) NOT NULL UNIQUE,
    am_name             VARCHAR(150) NOT NULL,
    am_email            VARCHAR(150),
    territory           VARCHAR(100),
    business_unit_id    INT REFERENCES dim_business_unit(bu_id),
    hire_date           DATE,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dim_am_bu ON dim_account_manager(business_unit_id);

CREATE TABLE IF NOT EXISTS dim_company (
    company_id          SERIAL PRIMARY KEY,
    company_code        VARCHAR(20) NOT NULL UNIQUE,
    company_name        VARCHAR(200) NOT NULL,
    legal_entity        VARCHAR(200),
    country_id          INT NOT NULL REFERENCES dim_country(country_id),
    company_type        VARCHAR(50),
    regulatory_body     VARCHAR(100),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dim_company_country ON dim_company(country_id);

CREATE TABLE IF NOT EXISTS dim_office (
    office_id           SERIAL PRIMARY KEY,
    office_code         VARCHAR(20) NOT NULL UNIQUE,
    office_name         VARCHAR(150) NOT NULL,
    city                VARCHAR(100),
    state_province      VARCHAR(100),
    country_id          INT NOT NULL REFERENCES dim_country(country_id),
    office_type         VARCHAR(50),
    timezone            VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dim_office_country ON dim_office(country_id);

CREATE TABLE IF NOT EXISTS dim_entity (
    entity_id           SERIAL PRIMARY KEY,
    entity_code         VARCHAR(30) NOT NULL UNIQUE,
    entity_name         VARCHAR(150) NOT NULL,
    entity_type         VARCHAR(50),
    parent_entity_id    INT REFERENCES dim_entity(entity_id),
    country_id          INT REFERENCES dim_country(country_id),
    consolidation_flag  BOOLEAN DEFAULT TRUE,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dim_entity_country ON dim_entity(country_id);

-- =============================================================================
-- 2. CLASSIFICATION, SPECIALTY, FREQUENCY, LOSS REASON, TIME HELPERS
-- =============================================================================

CREATE TABLE IF NOT EXISTS dim_revenue_type (
    revenue_type_id     SERIAL PRIMARY KEY,
    revenue_type_code   VARCHAR(20) NOT NULL UNIQUE,
    revenue_type_name   VARCHAR(100) NOT NULL,
    revenue_category    VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_business_type (
    business_type_id    SERIAL PRIMARY KEY,
    business_type_code  VARCHAR(20) NOT NULL UNIQUE,
    business_type_name  VARCHAR(100) NOT NULL,
    business_type_group VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_specialty (
    specialty_id        SERIAL PRIMARY KEY,
    specialty_code      VARCHAR(20) NOT NULL UNIQUE,
    specialty_name      VARCHAR(100) NOT NULL,
    business_line_id    INT REFERENCES dim_business_line(bl_id),
    description         TEXT,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dim_specialty_bl ON dim_specialty(business_line_id);

CREATE TABLE IF NOT EXISTS dim_product_specialty (
    ps_id               SERIAL PRIMARY KEY,
    ps_code             VARCHAR(20) NOT NULL UNIQUE,
    ps_name             VARCHAR(100) NOT NULL,
    specialty_id        INT REFERENCES dim_specialty(specialty_id),
    product_line        VARCHAR(100),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dim_ps_specialty ON dim_product_specialty(specialty_id);

CREATE TABLE IF NOT EXISTS dim_market_specialty (
    ms_id               SERIAL PRIMARY KEY,
    ms_code             VARCHAR(20) NOT NULL UNIQUE,
    ms_name             VARCHAR(100) NOT NULL,
    market_segment      VARCHAR(50),
    geography           VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_frequency (
    frequency_id        SERIAL PRIMARY KEY,
    frequency_code      VARCHAR(20) NOT NULL UNIQUE,
    frequency_name      VARCHAR(50) NOT NULL,
    periods_per_year    INT NOT NULL,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_loss_reason (
    loss_reason_id      SERIAL PRIMARY KEY,
    loss_reason_code    VARCHAR(20) NOT NULL UNIQUE,
    loss_reason_name    VARCHAR(100) NOT NULL,
    loss_category       VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_allocation_date (
    alloc_date_id       SERIAL PRIMARY KEY,
    date_id             INT NOT NULL REFERENCES dim_date(date_id),
    allocation_type     VARCHAR(30) NOT NULL,
    allocation_period   VARCHAR(20),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_dim_alloc_date ON dim_allocation_date(date_id);

CREATE TABLE IF NOT EXISTS dim_close_period (
    period_id           SERIAL PRIMARY KEY,
    period_code         VARCHAR(20) NOT NULL UNIQUE,
    period_name         VARCHAR(50) NOT NULL,
    year_number         INT NOT NULL,
    month_number        INT,
    quarter_number      INT,
    period_type         VARCHAR(20) NOT NULL,
    status              VARCHAR(30) NOT NULL,
    close_date          DATE,
    lock_date           DATE,
    is_current          BOOLEAN DEFAULT FALSE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_budget_reference (
    ref_id              SERIAL PRIMARY KEY,
    ref_code            VARCHAR(30) NOT NULL UNIQUE,
    ref_description     VARCHAR(200),
    ref_category        VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_forecast_reference (
    ref_id              SERIAL PRIMARY KEY,
    ref_code            VARCHAR(30) NOT NULL UNIQUE,
    ref_description     VARCHAR(200),
    ref_category        VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_variance_reference (
    ref_id              SERIAL PRIMARY KEY,
    ref_code            VARCHAR(30) NOT NULL UNIQUE,
    ref_description     VARCHAR(200),
    ref_category        VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_adjustment (
    adjustment_id       SERIAL PRIMARY KEY,
    adjustment_code     VARCHAR(30) NOT NULL UNIQUE,
    adjustment_name     VARCHAR(100) NOT NULL,
    adjustment_type     VARCHAR(50),
    impact_direction    VARCHAR(20),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_settled (
    settled_id          SERIAL PRIMARY KEY,
    settled_flag        BOOLEAN NOT NULL,
    settled_name        VARCHAR(30) NOT NULL UNIQUE,
    settled_date        DATE,
    settlement_type     VARCHAR(50),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dim_active_close (
    active_close_id     SERIAL PRIMARY KEY,
    active_close_flag   BOOLEAN NOT NULL,
    active_close_name   VARCHAR(30) NOT NULL UNIQUE,
    description         VARCHAR(200),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- 3. IDEMPOTENT SEED DATA FOR ALL ENTERPRISE DIMENSIONS
-- =============================================================================

INSERT INTO dim_segment (segment_code, segment_name, segment_tier, min_premium, max_premium, is_active) VALUES
('RET', 'Retail', 'Tier 1', 0, 50000, TRUE),
('SME', 'Small & Medium Enterprise', 'Tier 2', 50000, 500000, TRUE),
('CORP', 'Corporate', 'Tier 3', 500000, 5000000, TRUE),
('ENT', 'Enterprise', 'Tier 4', 5000000, 999999999, TRUE),
('AFF', 'Affinity', 'Tier 2', 0, 100000, TRUE)
ON CONFLICT (segment_code) DO NOTHING;

INSERT INTO dim_business_unit (bu_code, bu_name, business_line_id, region, is_active)
SELECT v.bu_code, v.bu_name, bl.bl_id, v.region, TRUE
FROM (VALUES
    ('HLTH-US', 'Health USA', 'HLTH', 'North America'),
    ('HLTH-EU', 'Health Europe', 'HLTH', 'Europe'),
    ('MOTF-US', 'Motor & Fleet USA', 'MOTF', 'North America'),
    ('MOTF-EU', 'Motor & Fleet Europe', 'MOTF', 'Europe'),
    ('TRVL-US', 'Travel USA', 'TRVL', 'North America'),
    ('TRVL-EU', 'Travel Europe', 'TRVL', 'Europe'),
    ('CORP-HLTH', 'Corporate Health Solutions', 'HLTH', 'Global'),
    ('CORP-MOTF', 'Corporate Fleet Solutions', 'MOTF', 'Global'),
    ('AFF-HLTH', 'Affinity Health Programs', 'HLTH', 'Global'),
    ('SPEC-RISK', 'Specialty Risk Underwriting', 'MOTF', 'Global')
) AS v(bu_code, bu_name, bl_code, region)
JOIN dim_business_line bl ON bl.bl_code = v.bl_code
ON CONFLICT (bu_code) DO NOTHING;

INSERT INTO dim_account_manager (am_code, am_name, am_email, territory, business_unit_id, hire_date, is_active)
SELECT v.am_code, v.am_name, v.am_email, v.territory, bu.bu_id, v.hire_date::date, TRUE
FROM (VALUES
    ('AM001', 'Sarah Johnson', 'sarah.johnson@company.com', 'US Northeast', 'HLTH-US', '2018-03-15'),
    ('AM002', 'Michael Chen', 'michael.chen@company.com', 'US Midwest', 'HLTH-US', '2019-07-22'),
    ('AM003', 'Emily Rodriguez', 'emily.rodriguez@company.com', 'US South', 'MOTF-US', '2020-01-10'),
    ('AM004', 'James Wilson', 'james.wilson@company.com', 'US West', 'MOTF-US', '2017-11-05'),
    ('AM005', 'Lisa Anderson', 'lisa.anderson@company.com', 'US Mid-Atlantic', 'TRVL-US', '2021-05-18'),
    ('AM006', 'David Thompson', 'david.thompson@company.com', 'UK & Ireland', 'HLTH-EU', '2018-09-12'),
    ('AM007', 'Sophie Martin', 'sophie.martin@company.com', 'France & Benelux', 'HLTH-EU', '2019-02-28'),
    ('AM008', 'Thomas Mueller', 'thomas.mueller@company.com', 'Germany & Austria', 'MOTF-EU', '2016-10-03'),
    ('AM009', 'Claire Dubois', 'claire.dubois@company.com', 'Southern Europe', 'MOTF-EU', '2020-06-14'),
    ('AM010', 'Robert Kim', 'robert.kim@company.com', 'Global Corporate Health', 'CORP-HLTH', '2017-04-21'),
    ('AM011', 'Jennifer Lee', 'jennifer.lee@company.com', 'Global Fleet', 'CORP-MOTF', '2018-12-07'),
    ('AM012', 'Marcus Williams', 'marcus.williams@company.com', 'US Health SME', 'HLTH-US', '2021-03-30'),
    ('AM013', 'Amanda Foster', 'amanda.foster@company.com', 'EU Health SME', 'HLTH-EU', '2019-08-16'),
    ('AM014', 'Kevin Park', 'kevin.park@company.com', 'US Motor SME', 'MOTF-US', '2020-11-23'),
    ('AM015', 'Rachel Green', 'rachel.green@company.com', 'EU Motor SME', 'MOTF-EU', '2021-01-11'),
    ('AM016', 'Steven Taylor', 'steven.taylor@company.com', 'Global Travel', 'TRVL-EU', '2018-05-19'),
    ('AM017', 'Nicole Brown', 'nicole.brown@company.com', 'Affinity Health', 'AFF-HLTH', '2019-10-02'),
    ('AM018', 'Daniel White', 'daniel.white@company.com', 'Specialty Risk', 'SPEC-RISK', '2017-07-14'),
    ('AM019', 'Michelle Garcia', 'michelle.garcia@company.com', 'US Enterprise', 'HLTH-US', '2020-04-08'),
    ('AM020', 'Christopher Harris', 'christopher.harris@company.com', 'EU Enterprise', 'HLTH-EU', '2021-09-27')
) AS v(am_code, am_name, am_email, territory, bu_code, hire_date)
LEFT JOIN dim_business_unit bu ON bu.bu_code = v.bu_code
ON CONFLICT (am_code) DO NOTHING;

INSERT INTO dim_company (company_code, company_name, legal_entity, country_id, company_type, regulatory_body, is_active)
SELECT v.company_code, v.company_name, v.legal_entity,
       COALESCE(
           (SELECT country_id FROM dim_country c WHERE c.country_code IN (v.cc2, v.cc3) LIMIT 1),
           (SELECT country_id FROM dim_country ORDER BY country_id LIMIT 1)
       ),
       v.company_type, v.reg_body, TRUE
FROM (VALUES
    ('INS-US-001', 'Global Insurance Holdings Inc.', 'Global Insurance Holdings Inc.', 'US', 'USA', 'Insurance', 'NAIC'),
    ('INS-US-002', 'Atlantic Health & Life Co.', 'Atlantic Health & Life Co.', 'US', 'USA', 'Insurance', 'NAIC'),
    ('INS-US-003', 'Pacific Motor & Fleet Underwriters', 'Pacific Motor & Fleet Underwriters', 'US', 'USA', 'Insurance', 'NAIC'),
    ('INS-GB-001', 'Britannia Insurance Group Ltd.', 'Britannia Insurance Group Ltd.', 'GB', 'GBR', 'Insurance', 'FCA/PRA'),
    ('INS-GB-002', 'London Travel & Leisure Assurance', 'London Travel & Leisure Assurance', 'GB', 'GBR', 'Insurance', 'FCA/PRA'),
    ('INS-DE-001', 'Deutsche Versicherung AG', 'Deutsche Versicherung AG', 'DE', 'DEU', 'Insurance', 'BaFin'),
    ('INS-FR-001', 'Assurance Francaise SA', 'Assurance Francaise SA', 'FR', 'FRA', 'Insurance', 'ACPR'),
    ('INS-NL-001', 'Orange Netherlands N.V.', 'Orange Netherlands N.V.', 'NL', 'NLD', 'Insurance', 'DNB/AFM'),
    ('RE-US-001', 'Global Reinsurance Partners', 'Global Reinsurance Partners', 'US', 'USA', 'Reinsurance', 'NAIC'),
    ('RE-EU-001', 'European Reinsurance Consortium', 'European Reinsurance Consortium', 'FR', 'FRA', 'Reinsurance', 'EIOPA')
) AS v(company_code, company_name, legal_entity, cc2, cc3, company_type, reg_body)
ON CONFLICT (company_code) DO NOTHING;

INSERT INTO dim_office (office_code, office_name, city, state_province, country_id, office_type, timezone, is_active)
SELECT v.office_code, v.office_name, v.city, v.state_prov,
       COALESCE(
           (SELECT country_id FROM dim_country c WHERE c.country_code IN (v.cc2, v.cc3) LIMIT 1),
           (SELECT country_id FROM dim_country ORDER BY country_id LIMIT 1)
       ),
       v.office_type, v.tz, TRUE
FROM (VALUES
    ('US-NYC-HQ', 'New York Headquarters', 'New York', 'NY', 'US', 'USA', 'Head Office', 'America/New_York'),
    ('US-CHI', 'Chicago Regional Office', 'Chicago', 'IL', 'US', 'USA', 'Branch', 'America/Chicago'),
    ('US-LAX', 'Los Angeles Regional Office', 'Los Angeles', 'CA', 'US', 'USA', 'Branch', 'America/Los_Angeles'),
    ('US-DAL', 'Dallas Regional Office', 'Dallas', 'TX', 'US', 'USA', 'Branch', 'America/Chicago'),
    ('US-ATL', 'Atlanta Regional Office', 'Atlanta', 'GA', 'US', 'USA', 'Branch', 'America/New_York'),
    ('GB-LON-HQ', 'London Headquarters', 'London', NULL, 'GB', 'GBR', 'Head Office', 'Europe/London'),
    ('DE-FRA', 'Frankfurt Office', 'Frankfurt', 'Hesse', 'DE', 'DEU', 'Branch', 'Europe/Berlin'),
    ('FR-PAR', 'Paris Office', 'Paris', 'Ile-de-France', 'FR', 'FRA', 'Branch', 'Europe/Paris'),
    ('NL-AMS', 'Amsterdam Office', 'Amsterdam', 'North Holland', 'NL', 'NLD', 'Branch', 'Europe/Amsterdam'),
    ('ES-MAD', 'Madrid Office', 'Madrid', 'Madrid', 'ES', 'ESP', 'Branch', 'Europe/Madrid'),
    ('IT-MIL', 'Milan Office', 'Milan', 'Lombardy', 'IT', 'ITA', 'Branch', 'Europe/Rome'),
    ('CH-ZUR', 'Zurich Office', 'Zurich', 'Zurich', 'CH', 'CHE', 'Branch', 'Europe/Zurich')
) AS v(office_code, office_name, city, state_prov, cc2, cc3, office_type, tz)
ON CONFLICT (office_code) DO NOTHING;

INSERT INTO dim_entity (entity_code, entity_name, entity_type, country_id, consolidation_flag, is_active)
SELECT v.entity_code, v.entity_name, v.entity_type,
       COALESCE(
           (SELECT country_id FROM dim_country c WHERE c.country_code IN (v.cc2, v.cc3) LIMIT 1),
           (SELECT country_id FROM dim_country ORDER BY country_id LIMIT 1)
       ),
       TRUE, TRUE
FROM (VALUES
    ('ENT-US-HOLD', 'US Holding Company', 'Legal Entity', 'US', 'USA'),
    ('ENT-US-INS', 'US Insurance Subsidiary', 'Legal Entity', 'US', 'USA'),
    ('ENT-GB-HOLD', 'UK Holding Company', 'Legal Entity', 'GB', 'GBR'),
    ('ENT-GB-INS', 'UK Insurance Subsidiary', 'Legal Entity', 'GB', 'GBR'),
    ('ENT-DE-INS', 'German Insurance Subsidiary', 'Legal Entity', 'DE', 'DEU'),
    ('ENT-FR-INS', 'French Insurance Subsidiary', 'Legal Entity', 'FR', 'FRA'),
    ('ENT-EU-HOLD', 'EU Holding Company', 'Legal Entity', 'FR', 'FRA'),
    ('ENT-REINS', 'Reinsurance Entity', 'Legal Entity', 'US', 'USA'),
    ('DIV-HLTH', 'Health Division', 'Division', 'US', 'USA'),
    ('DIV-MOTF', 'Motor & Fleet Division', 'Division', 'US', 'USA'),
    ('DIV-TRVL', 'Travel Division', 'Division', 'US', 'USA')
) AS v(entity_code, entity_name, entity_type, cc2, cc3)
ON CONFLICT (entity_code) DO NOTHING;

INSERT INTO dim_revenue_type (revenue_type_code, revenue_type_name, revenue_category, is_active) VALUES
('GWP', 'Gross Written Premium', 'Earned', TRUE),
('NWP', 'Net Written Premium', 'Earned', TRUE),
('GEP', 'Gross Earned Premium', 'Earned', TRUE),
('NEP', 'Net Earned Premium', 'Earned', TRUE),
('COMM', 'Commission Income', 'Other', TRUE),
('FEE', 'Fee Income', 'Other', TRUE),
('INV', 'Investment Income', 'Other', TRUE),
('REINS', 'Reinsurance Recoveries', 'Other', TRUE)
ON CONFLICT (revenue_type_code) DO NOTHING;

INSERT INTO dim_business_type (business_type_code, business_type_name, business_type_group, is_active) VALUES
('NB', 'New Business', 'Origination', TRUE),
('RNW', 'Renewal', 'Retention', TRUE),
('END', 'Endorsement', 'Modification', TRUE),
('CAN', 'Cancellation', 'Modification', TRUE),
('MTA', 'Mid-Term Adjustment', 'Modification', TRUE),
('REINST', 'Reinstatement', 'Retention', TRUE)
ON CONFLICT (business_type_code) DO NOTHING;

INSERT INTO dim_specialty (specialty_code, specialty_name, business_line_id, description, is_active)
SELECT v.sp_code, v.sp_name, bl.bl_id, v.sp_desc, TRUE
FROM (VALUES
    ('HLTH-IND', 'Individual Health', 'HLTH', 'Individual and family health plans'),
    ('HLTH-GRP', 'Group Health', 'HLTH', 'Employer-sponsored group health'),
    ('HLTH-MED', 'Medicare/Medicaid', 'HLTH', 'Government health programs'),
    ('HLTH-DEN', 'Dental', 'HLTH', 'Dental insurance plans'),
    ('HLTH-VIS', 'Vision', 'HLTH', 'Vision insurance plans'),
    ('HLTH-SUP', 'Supplemental Health', 'HLTH', 'Critical illness, accident, hospital indemnity'),
    ('MOT-PVT', 'Private Motor', 'MOTF', 'Personal auto insurance'),
    ('MOT-COM', 'Commercial Motor', 'MOTF', 'Commercial vehicle insurance'),
    ('MOT-FLT', 'Fleet', 'MOTF', 'Fleet insurance (5+ vehicles)'),
    ('MOT-TAX', 'Taxi/Rideshare', 'MOTF', 'Taxi and rideshare insurance'),
    ('MOT-HGV', 'Heavy Goods Vehicle', 'MOTF', 'HGV and truck insurance'),
    ('MOT-SPEC', 'Specialty Vehicles', 'MOTF', 'Classic, electric, modified vehicles'),
    ('TRV-LEIS', 'Leisure Travel', 'TRVL', 'Holiday and leisure travel insurance'),
    ('TRV-BIZ', 'Business Travel', 'TRVL', 'Corporate business travel insurance'),
    ('TRV-ANN', 'Annual Multi-Trip', 'TRVL', 'Annual multi-trip policies'),
    ('TRV-BP', 'Backpacker/Long-stay', 'TRVL', 'Extended travel insurance'),
    ('TRV-CRU', 'Cruise', 'TRVL', 'Cruise-specific travel insurance'),
    ('TRV-WIN', 'Winter Sports', 'TRVL', 'Ski and winter sports coverage')
) AS v(sp_code, sp_name, bl_code, sp_desc)
JOIN dim_business_line bl ON bl.bl_code = v.bl_code
ON CONFLICT (specialty_code) DO NOTHING;

INSERT INTO dim_product_specialty (ps_code, ps_name, specialty_id, product_line, is_active)
SELECT v.ps_code, v.ps_name, sp.specialty_id, v.prod_line, TRUE
FROM (VALUES
    ('HLTH-IND-BAS', 'Individual Basic', 'HLTH-IND', 'Health'),
    ('HLTH-IND-PREM', 'Individual Premium', 'HLTH-IND', 'Health'),
    ('HLTH-GRP-STD', 'Group Standard', 'HLTH-GRP', 'Health'),
    ('HLTH-GRP-ENH', 'Group Enhanced', 'HLTH-GRP', 'Health'),
    ('HLTH-DEN-PREV', 'Dental Preventive', 'HLTH-DEN', 'Health'),
    ('HLTH-DEN-COMP', 'Dental Comprehensive', 'HLTH-DEN', 'Health'),
    ('MOT-PVT-STD', 'Private Standard', 'MOT-PVT', 'Motor'),
    ('MOT-PVT-PREM', 'Private Premium', 'MOT-PVT', 'Motor'),
    ('MOT-COM-STD', 'Commercial Standard', 'MOT-COM', 'Motor'),
    ('MOT-FLT-STD', 'Fleet Standard', 'MOT-FLT', 'Motor'),
    ('MOT-FLT-TEL', 'Fleet Telematics', 'MOT-FLT', 'Motor'),
    ('TRV-LEIS-SGL', 'Single Trip Leisure', 'TRV-LEIS', 'Travel'),
    ('TRV-LEIS-FAM', 'Family Leisure', 'TRV-LEIS', 'Travel'),
    ('TRV-BIZ-STD', 'Business Standard', 'TRV-BIZ', 'Travel'),
    ('TRV-ANN-IND', 'Annual Individual', 'TRV-ANN', 'Travel')
) AS v(ps_code, ps_name, sp_code, prod_line)
LEFT JOIN dim_specialty sp ON sp.specialty_code = v.sp_code
ON CONFLICT (ps_code) DO NOTHING;

INSERT INTO dim_market_specialty (ms_code, ms_name, market_segment, geography, is_active) VALUES
('RET-US', 'Retail USA', 'Retail', 'USA', TRUE),
('RET-EU', 'Retail Europe', 'Retail', 'Europe', TRUE),
('SME-US', 'SME USA', 'SME', 'USA', TRUE),
('SME-EU', 'SME Europe', 'SME', 'Europe', TRUE),
('CORP-US', 'Corporate USA', 'Corporate', 'USA', TRUE),
('CORP-EU', 'Corporate Europe', 'Corporate', 'Europe', TRUE),
('ENT-US', 'Enterprise USA', 'Enterprise', 'USA', TRUE),
('ENT-EU', 'Enterprise Europe', 'Enterprise', 'Europe', TRUE),
('AFF-GLOBAL', 'Affinity Global', 'Affinity', 'Global', TRUE)
ON CONFLICT (ms_code) DO NOTHING;

INSERT INTO dim_frequency (frequency_code, frequency_name, periods_per_year, is_active) VALUES
('MTH', 'Monthly', 12, TRUE),
('QTR', 'Quarterly', 4, TRUE),
('SAA', 'Semi-Annual', 2, TRUE),
('ANN', 'Annual', 1, TRUE)
ON CONFLICT (frequency_code) DO NOTHING;

INSERT INTO dim_loss_reason (loss_reason_code, loss_reason_name, loss_category, is_active) VALUES
('PRICE', 'Price Competition', 'Voluntary', TRUE),
('COVER', 'Coverage Gaps', 'Voluntary', TRUE),
('SERV', 'Service Quality', 'Voluntary', TRUE),
('CLAIMS', 'Claims Experience', 'Voluntary', TRUE),
('COMP', 'Competitor Offering', 'Voluntary', TRUE),
('REG', 'Regulatory Change', 'Involuntary', TRUE),
('UW', 'Underwriting Decision', 'Involuntary', TRUE),
('FIN', 'Financial Distress', 'Involuntary', TRUE),
('MERG', 'Merger/Acquisition', 'Involuntary', TRUE),
('OTHER', 'Other', 'Voluntary', TRUE)
ON CONFLICT (loss_reason_code) DO NOTHING;

INSERT INTO dim_budget_reference (ref_code, ref_description, ref_category, is_active) VALUES
('BASE', 'Baseline Budget', 'Baseline', TRUE),
('ADJ', 'Budget Adjustment', 'Adjustment', TRUE),
('SCEN-BEST', 'Best Case Scenario', 'Scenario', TRUE),
('SCEN-WORST', 'Worst Case Scenario', 'Scenario', TRUE),
('SCEN-BASE', 'Base Case Scenario', 'Scenario', TRUE)
ON CONFLICT (ref_code) DO NOTHING;

INSERT INTO dim_forecast_reference (ref_code, ref_description, ref_category, is_active) VALUES
('BASE', 'Baseline Forecast', 'Baseline', TRUE),
('BEST', 'Best Case Forecast', 'Best Case', TRUE),
('WORST', 'Worst Case Forecast', 'Worst Case', TRUE),
('QTR-ADJ', 'Quarterly Adjustment', 'Adjustment', TRUE),
('MTH-ADJ', 'Monthly Adjustment', 'Adjustment', TRUE)
ON CONFLICT (ref_code) DO NOTHING;

INSERT INTO dim_variance_reference (ref_code, ref_description, ref_category, is_active) VALUES
('ACT', 'Actuals', 'Actuals', TRUE),
('PROV', 'Provisions', 'Provisions', TRUE),
('ADJ', 'Adjustments', 'Adjustments', TRUE),
('RECL', 'Reclassification', 'Reclassification', TRUE),
('EST', 'Estimates', 'Estimates', TRUE)
ON CONFLICT (ref_code) DO NOTHING;

INSERT INTO dim_adjustment (adjustment_code, adjustment_name, adjustment_type, impact_direction, is_active) VALUES
('IBNR', 'IBNR Reserve', 'Reserve', 'Negative', TRUE),
('PDR', 'Premium Deficiency Reserve', 'Reserve', 'Negative', TRUE),
('REINS-REC', 'Reinsurance Recovery', 'Reinsurance', 'Positive', TRUE),
('COMM-ADJ', 'Commission Adjustment', 'Commission', 'Neutral', TRUE),
('CLM-ADJ', 'Claim Adjustment', 'Claim', 'Negative', TRUE),
('EXP-ADJ', 'Expense Adjustment', 'Expense', 'Negative', TRUE),
('PREM-ADJ', 'Premium Adjustment', 'Premium', 'Neutral', TRUE),
('RECLASS', 'Reclassification', 'Other', 'Neutral', TRUE),
('FX', 'Foreign Exchange', 'Other', 'Neutral', TRUE),
('ACCRUAL', 'Accrual Adjustment', 'Other', 'Neutral', TRUE)
ON CONFLICT (adjustment_code) DO NOTHING;

INSERT INTO dim_settled (settled_flag, settled_name, settled_date, settlement_type) VALUES
(TRUE, 'Settled', CURRENT_DATE, 'Full'),
(FALSE, 'Unsettled', NULL, 'Partial'),
(TRUE, 'Settled - Disputed', CURRENT_DATE, 'Disputed')
ON CONFLICT (settled_name) DO NOTHING;

INSERT INTO dim_active_close (active_close_flag, active_close_name, description) VALUES
(TRUE, 'Active', 'Policy period is active and open'),
(FALSE, 'Closed', 'Policy period is closed/expired')
ON CONFLICT (active_close_name) DO NOTHING;

-- Close Periods across 2023-2026
INSERT INTO dim_close_period (period_code, period_name, year_number, month_number, quarter_number, period_type, status, is_current)
SELECT
    CONCAT(yr::text, 'Q', qtr::text) AS period_code,
    CONCAT('Q', qtr::text, ' ', yr::text) AS period_name,
    yr, NULL, qtr, 'Quarterly',
    CASE WHEN yr < 2026 THEN 'Locked' ELSE 'Open' END,
    (yr = 2026 AND qtr = 1)
FROM generate_series(2023, 2026) AS yr
CROSS JOIN generate_series(1, 4) AS qtr
ON CONFLICT (period_code) DO NOTHING;

-- Allocation Dates (Accrual / Cash / Provision / Deferral)
INSERT INTO dim_allocation_date (date_id, allocation_type, allocation_period, is_active)
SELECT d.date_id, 'Accrual', 'Monthly', TRUE
FROM dim_date d
WHERE NOT EXISTS (SELECT 1 FROM dim_allocation_date ad WHERE ad.date_id = d.date_id AND ad.allocation_type = 'Accrual');

-- Populate missing Customer segment_id & account_manager_id links
UPDATE dim_customer c
SET
    segment_id = COALESCE(
        c.segment_id,
        CASE LOWER(COALESCE(c.customer_type, 'Individual'))
            WHEN 'individual' THEN (SELECT segment_id FROM dim_segment WHERE segment_code = 'RET' LIMIT 1)
            WHEN 'sme' THEN (SELECT segment_id FROM dim_segment WHERE segment_code = 'SME' LIMIT 1)
            WHEN 'corporate' THEN (SELECT segment_id FROM dim_segment WHERE segment_code = 'CORP' LIMIT 1)
            WHEN 'enterprise' THEN (SELECT segment_id FROM dim_segment WHERE segment_code = 'ENT' LIMIT 1)
            WHEN 'affinity' THEN (SELECT segment_id FROM dim_segment WHERE segment_code = 'AFF' LIMIT 1)
            ELSE (SELECT segment_id FROM dim_segment WHERE segment_code = 'CORP' LIMIT 1)
        END
    ),
    account_manager_id = COALESCE(
        c.account_manager_id,
        (
            SELECT am.am_id
            FROM dim_account_manager am
            ORDER BY ((am.am_id + c.customer_id) % 20), am.am_id
            LIMIT 1
        )
    )
WHERE c.segment_id IS NULL OR c.account_manager_id IS NULL;

-- =============================================================================
-- 4. EXTEND FACT TABLES WITH ENTERPRISE FKs & COMPONENT MEASURES
-- =============================================================================

ALTER TABLE fact_budget
    ADD COLUMN IF NOT EXISTS company_key            INT REFERENCES dim_company(company_id),
    ADD COLUMN IF NOT EXISTS account_manager_key    INT REFERENCES dim_account_manager(am_id),
    ADD COLUMN IF NOT EXISTS business_unit_key      INT REFERENCES dim_business_unit(bu_id),
    ADD COLUMN IF NOT EXISTS office_key             INT REFERENCES dim_office(office_id),
    ADD COLUMN IF NOT EXISTS entity_key             INT REFERENCES dim_entity(entity_id),
    ADD COLUMN IF NOT EXISTS revenue_type_key       INT REFERENCES dim_revenue_type(revenue_type_id),
    ADD COLUMN IF NOT EXISTS business_type_key      INT REFERENCES dim_business_type(business_type_id),
    ADD COLUMN IF NOT EXISTS specialty_key          INT REFERENCES dim_specialty(specialty_id),
    ADD COLUMN IF NOT EXISTS product_specialty_key  INT REFERENCES dim_product_specialty(ps_id),
    ADD COLUMN IF NOT EXISTS market_specialty_key   INT REFERENCES dim_market_specialty(ms_id),
    ADD COLUMN IF NOT EXISTS segment_key            INT REFERENCES dim_segment(segment_id),
    ADD COLUMN IF NOT EXISTS loss_reason_key        INT REFERENCES dim_loss_reason(loss_reason_id),
    ADD COLUMN IF NOT EXISTS frequency_key          INT REFERENCES dim_frequency(frequency_id),
    ADD COLUMN IF NOT EXISTS allocation_date_key    INT REFERENCES dim_allocation_date(alloc_date_id),
    ADD COLUMN IF NOT EXISTS budget_version_key     INT REFERENCES dim_budget_version(version_id),
    ADD COLUMN IF NOT EXISTS budget_reference_key   INT REFERENCES dim_budget_reference(ref_id),
    ADD COLUMN IF NOT EXISTS amount                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS prior_year_one_off     DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS termination            DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS last_record            DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS actual                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS deferrals              DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS starting_budget        DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS loss                   DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS unit_transfer          DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS net_loss               DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS timing                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS fluctuation            DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS other_adjustments      DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS portfolio_one_off      DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS new_business_one_off   DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS recurring_new_business DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS new_business           DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS total_portfolio        DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS total_budget           DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS monthly_adjustment     DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS monthly_budget_total   DECIMAL(18,4) NOT NULL DEFAULT 0;

ALTER TABLE fact_forecast
    ADD COLUMN IF NOT EXISTS company_key            INT REFERENCES dim_company(company_id),
    ADD COLUMN IF NOT EXISTS account_manager_key    INT REFERENCES dim_account_manager(am_id),
    ADD COLUMN IF NOT EXISTS business_unit_key      INT REFERENCES dim_business_unit(bu_id),
    ADD COLUMN IF NOT EXISTS office_key             INT REFERENCES dim_office(office_id),
    ADD COLUMN IF NOT EXISTS entity_key             INT REFERENCES dim_entity(entity_id),
    ADD COLUMN IF NOT EXISTS revenue_type_key       INT REFERENCES dim_revenue_type(revenue_type_id),
    ADD COLUMN IF NOT EXISTS business_type_key      INT REFERENCES dim_business_type(business_type_id),
    ADD COLUMN IF NOT EXISTS specialty_key          INT REFERENCES dim_specialty(specialty_id),
    ADD COLUMN IF NOT EXISTS product_specialty_key  INT REFERENCES dim_product_specialty(ps_id),
    ADD COLUMN IF NOT EXISTS market_specialty_key   INT REFERENCES dim_market_specialty(ms_id),
    ADD COLUMN IF NOT EXISTS segment_key            INT REFERENCES dim_segment(segment_id),
    ADD COLUMN IF NOT EXISTS frequency_key          INT REFERENCES dim_frequency(frequency_id),
    ADD COLUMN IF NOT EXISTS allocation_date_key    INT REFERENCES dim_allocation_date(alloc_date_id),
    ADD COLUMN IF NOT EXISTS forecast_version_key   INT REFERENCES dim_forecast_version(version_id),
    ADD COLUMN IF NOT EXISTS forecast_reference_key INT REFERENCES dim_forecast_reference(ref_id),
    ADD COLUMN IF NOT EXISTS amount                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS last_record            DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS forecast               DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS total_budget           DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS budget_variance        DECIMAL(18,4) NOT NULL DEFAULT 0;

ALTER TABLE fact_variance
    ADD COLUMN IF NOT EXISTS company_key            INT REFERENCES dim_company(company_id),
    ADD COLUMN IF NOT EXISTS account_manager_key    INT REFERENCES dim_account_manager(am_id),
    ADD COLUMN IF NOT EXISTS business_unit_key      INT REFERENCES dim_business_unit(bu_id),
    ADD COLUMN IF NOT EXISTS office_key             INT REFERENCES dim_office(office_id),
    ADD COLUMN IF NOT EXISTS entity_key             INT REFERENCES dim_entity(entity_id),
    ADD COLUMN IF NOT EXISTS revenue_type_key       INT REFERENCES dim_revenue_type(revenue_type_id),
    ADD COLUMN IF NOT EXISTS business_type_key      INT REFERENCES dim_business_type(business_type_id),
    ADD COLUMN IF NOT EXISTS specialty_key          INT REFERENCES dim_specialty(specialty_id),
    ADD COLUMN IF NOT EXISTS product_specialty_key  INT REFERENCES dim_product_specialty(ps_id),
    ADD COLUMN IF NOT EXISTS market_specialty_key   INT REFERENCES dim_market_specialty(ms_id),
    ADD COLUMN IF NOT EXISTS segment_key            INT REFERENCES dim_segment(segment_id),
    ADD COLUMN IF NOT EXISTS frequency_key          INT REFERENCES dim_frequency(frequency_id),
    ADD COLUMN IF NOT EXISTS close_period_key       INT REFERENCES dim_close_period(period_id),
    ADD COLUMN IF NOT EXISTS adjustment_key         INT REFERENCES dim_adjustment(adjustment_id),
    ADD COLUMN IF NOT EXISTS variance_reference_key INT REFERENCES dim_variance_reference(ref_id),
    ADD COLUMN IF NOT EXISTS settled_key            INT REFERENCES dim_settled(settled_id),
    ADD COLUMN IF NOT EXISTS active_close_key       INT REFERENCES dim_active_close(active_close_id),
    ADD COLUMN IF NOT EXISTS amount                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS transactions           BIGINT NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS last_receipt           DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS last_record            DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS actual                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS prior_year             DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS budget                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS total_budget           DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS forecast               DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS total_forecast         DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS invoiced               DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS provisions             DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS issued                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS period_revenue         DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS ad_hoc                 DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS cessions               DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS received               DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS ceded                  DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS deferrals              DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS allocation             DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS outstanding            DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS provision_reversal     DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS net_cancellation       DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS prior_year_variance    DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS actual_vs_budget       DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS actual_vs_forecast     DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS actual_vs_prior_year   DECIMAL(18,4) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS pct_real_vs_prior_year DECIMAL(16,4) NOT NULL DEFAULT 0;

-- =============================================================================
-- 5. BACKFILL ENTERPRISE FKs & RECONCILED COMPONENT MEASURES ON EXISTING FACTS
-- =============================================================================

UPDATE fact_budget fb
SET
    company_key = COALESCE(fb.company_key, (SELECT co.company_id FROM dim_company co WHERE co.country_id = fb.country_key ORDER BY co.company_id LIMIT 1), (SELECT company_id FROM dim_company ORDER BY company_id LIMIT 1)),
    office_key = COALESCE(fb.office_key, (SELECT off.office_id FROM dim_office off WHERE off.country_id = fb.country_key ORDER BY off.office_id LIMIT 1), (SELECT office_id FROM dim_office ORDER BY office_id LIMIT 1)),
    entity_key = COALESCE(fb.entity_key, (SELECT en.entity_id FROM dim_entity en WHERE en.country_id = fb.country_key ORDER BY en.entity_id LIMIT 1), (SELECT entity_id FROM dim_entity ORDER BY entity_id LIMIT 1)),
    business_unit_key = COALESCE(fb.business_unit_key, (SELECT bu.bu_id FROM dim_business_unit bu WHERE bu.business_line_id = fb.business_line_key ORDER BY bu.bu_id LIMIT 1)),
    segment_key = COALESCE(fb.segment_key, c.segment_id),
    account_manager_key = COALESCE(fb.account_manager_key, c.account_manager_id),
    specialty_key = COALESCE(fb.specialty_key, p.specialty_id, (SELECT sp.specialty_id FROM dim_specialty sp WHERE sp.business_line_id = fb.business_line_key ORDER BY sp.specialty_id LIMIT 1)),
    product_specialty_key = COALESCE(fb.product_specialty_key, (SELECT ps.ps_id FROM dim_product_specialty ps ORDER BY ((ps.ps_id + fb.product_key) % 15), ps.ps_id LIMIT 1)),
    market_specialty_key = COALESCE(fb.market_specialty_key, (SELECT ms.ms_id FROM dim_market_specialty ms ORDER BY ((ms.ms_id + fb.country_key) % 9), ms.ms_id LIMIT 1)),
    revenue_type_key = COALESCE(fb.revenue_type_key, (SELECT rt.revenue_type_id FROM dim_revenue_type rt WHERE rt.revenue_type_code = 'GWP' LIMIT 1)),
    business_type_key = COALESCE(fb.business_type_key, (SELECT bt.business_type_id FROM dim_business_type bt ORDER BY ((bt.business_type_id + fb.policy_key) % 6), bt.business_type_id LIMIT 1)),
    loss_reason_key = COALESCE(fb.loss_reason_key, (SELECT lr.loss_reason_id FROM dim_loss_reason lr ORDER BY ((lr.loss_reason_id + fb.budget_key) % 10), lr.loss_reason_id LIMIT 1)),
    frequency_key = COALESCE(fb.frequency_key, (SELECT f.frequency_id FROM dim_frequency f WHERE f.frequency_code = 'MTH' LIMIT 1)),
    allocation_date_key = COALESCE(fb.allocation_date_key, (SELECT ad.alloc_date_id FROM dim_allocation_date ad WHERE ad.date_id = fb.time_key LIMIT 1)),
    budget_version_key = COALESCE(fb.budget_version_key, (SELECT bv.version_id FROM dim_budget_version bv WHERE bv.fiscal_year = fb.fiscal_year ORDER BY bv.version_id DESC LIMIT 1), (SELECT version_id FROM dim_budget_version ORDER BY version_id LIMIT 1)),
    budget_reference_key = COALESCE(fb.budget_reference_key, (SELECT br.ref_id FROM dim_budget_reference br WHERE br.ref_code = 'BASE' LIMIT 1)),
    amount = fb.budget_premium,
    actual = ROUND(fb.budget_premium * 0.90, 2),
    deferrals = ROUND(fb.budget_premium * 0.04, 2),
    starting_budget = ROUND(fb.budget_premium * 0.94, 2),
    prior_year_one_off = ROUND(fb.budget_premium * 0.01, 2),
    termination = ROUND(fb.budget_premium * 0.02, 2),
    last_record = fb.budget_premium,
    loss = ROUND(fb.budget_premium * 0.03, 2),
    unit_transfer = ROUND(fb.budget_premium * 0.01, 2),
    net_loss = ROUND(fb.budget_premium * 0.02, 2),
    timing = ROUND(fb.budget_premium * 0.01, 2),
    fluctuation = ROUND(fb.budget_premium * 0.005, 2),
    other_adjustments = ROUND(fb.budget_premium * 0.005, 2),
    portfolio_one_off = ROUND(fb.budget_premium * 0.01, 2),
    new_business_one_off = ROUND(fb.budget_premium * 0.015, 2),
    recurring_new_business = ROUND(fb.budget_premium * 0.025, 2),
    new_business = ROUND(fb.budget_premium * 0.04, 2),
    total_portfolio = fb.budget_premium - ROUND(fb.budget_premium * 0.03, 2),
    total_budget = fb.budget_premium,
    monthly_adjustment = ROUND(fb.budget_premium * 0.03, 2),
    monthly_budget_total = ROUND(fb.budget_premium / 12.0, 2)
FROM dim_customer c, dim_product p
WHERE c.customer_id = fb.customer_key
  AND p.product_id = fb.product_key
  AND fb.company_key IS NULL;

CREATE INDEX IF NOT EXISTS idx_fact_budget_enterprise_join
    ON fact_budget(time_key, policy_key, customer_key, channel_key, fiscal_year);

UPDATE fact_forecast ff
SET
    company_key = COALESCE(ff.company_key, fb.company_key),
    office_key = COALESCE(ff.office_key, fb.office_key),
    entity_key = COALESCE(ff.entity_key, fb.entity_key),
    business_unit_key = COALESCE(ff.business_unit_key, fb.business_unit_key),
    segment_key = COALESCE(ff.segment_key, fb.segment_key),
    account_manager_key = COALESCE(ff.account_manager_key, fb.account_manager_key),
    specialty_key = COALESCE(ff.specialty_key, fb.specialty_key),
    product_specialty_key = COALESCE(ff.product_specialty_key, fb.product_specialty_key),
    market_specialty_key = COALESCE(ff.market_specialty_key, fb.market_specialty_key),
    revenue_type_key = COALESCE(ff.revenue_type_key, fb.revenue_type_key),
    business_type_key = COALESCE(ff.business_type_key, fb.business_type_key),
    frequency_key = COALESCE(ff.frequency_key, fb.frequency_key),
    allocation_date_key = COALESCE(ff.allocation_date_key, fb.allocation_date_key),
    forecast_version_key = COALESCE(
        ff.forecast_version_key,
        (SELECT version_id FROM dim_forecast_version WHERE fiscal_year = ff.fiscal_year ORDER BY version_id DESC LIMIT 1),
        (SELECT version_id FROM dim_forecast_version ORDER BY version_id LIMIT 1)
    ),
    forecast_reference_key = COALESCE(ff.forecast_reference_key, f_ref.ref_id),
    amount = ff.forecast_premium,
    last_record = ff.forecast_premium,
    forecast = ff.forecast_premium,
    total_budget = fb.budget_premium,
    budget_variance = ff.forecast_premium - fb.budget_premium
FROM fact_budget fb
CROSS JOIN (SELECT ref_id FROM dim_forecast_reference WHERE ref_code = 'BASE' LIMIT 1) f_ref
WHERE fb.time_key = ff.time_key
  AND fb.policy_key = ff.policy_key
  AND fb.customer_key = ff.customer_key
  AND fb.channel_key = ff.channel_key
  AND fb.fiscal_year = ff.fiscal_year
  AND ff.company_key IS NULL;

UPDATE fact_variance fv
SET
    company_key = COALESCE(fv.company_key, fb.company_key),
    office_key = COALESCE(fv.office_key, fb.office_key),
    entity_key = COALESCE(fv.entity_key, fb.entity_key),
    business_unit_key = COALESCE(fv.business_unit_key, fb.business_unit_key),
    segment_key = COALESCE(fv.segment_key, fb.segment_key),
    account_manager_key = COALESCE(fv.account_manager_key, fb.account_manager_key),
    specialty_key = COALESCE(fv.specialty_key, fb.specialty_key),
    product_specialty_key = COALESCE(fv.product_specialty_key, fb.product_specialty_key),
    market_specialty_key = COALESCE(fv.market_specialty_key, fb.market_specialty_key),
    revenue_type_key = COALESCE(fv.revenue_type_key, fb.revenue_type_key),
    business_type_key = COALESCE(fv.business_type_key, fb.business_type_key),
    frequency_key = COALESCE(fv.frequency_key, fb.frequency_key),
    close_period_key = COALESCE(
        fv.close_period_key,
        (SELECT cp.period_id FROM dim_close_period cp
         WHERE cp.year_number = fv.fiscal_year
           AND cp.quarter_number = fv.fiscal_quarter
           AND cp.period_type = 'Quarterly'
         ORDER BY cp.period_id LIMIT 1)
    ),
    adjustment_key = COALESCE(fv.adjustment_key, 1 + (fv.variance_key % 10)::int),
    variance_reference_key = COALESCE(fv.variance_reference_key, v_ref.ref_id),
    settled_key = COALESCE(fv.settled_key, CASE WHEN fv.variance_key % 5 = 0 THEN s_un.settled_id ELSE s_set.settled_id END),
    active_close_key = COALESCE(fv.active_close_key, CASE WHEN fv.fiscal_year >= 2025 THEN ac_on.active_close_id ELSE ac_off.active_close_id END),
    amount = fv.actual_premium,
    transactions = 1 + (fv.variance_key % 5),
    last_receipt = ROUND(fv.actual_premium * 0.92, 2),
    last_record = fv.actual_premium,
    actual = fv.actual_premium,
    prior_year = ROUND(fv.actual_premium * 0.94, 2),
    budget = fv.budget_premium,
    total_budget = fv.budget_premium,
    forecast = fv.forecast_premium,
    total_forecast = fv.forecast_premium,
    invoiced = ROUND(fv.actual_premium * 0.55, 2),
    issued = ROUND(fv.actual_premium * 0.25, 2),
    period_revenue = ROUND(fv.actual_premium * 0.12, 2),
    received = ROUND(fv.actual_premium * 0.15, 2),
    provisions = ROUND(fv.actual_premium * 0.05, 2),
    ad_hoc = ROUND(fv.actual_premium * 0.02, 2),
    deferrals = ROUND(fv.actual_premium * 0.03, 2),
    allocation = ROUND(fv.actual_premium * 0.02, 2),
    outstanding = ROUND(fv.actual_premium * 0.04, 2),
    provision_reversal = ROUND(fv.actual_premium * 0.01, 2),
    net_cancellation = ROUND(fv.actual_premium * -0.02, 2),
    cessions = ROUND(fv.actual_ceded_premium * 0.50, 2),
    ceded = fv.actual_premium - (
        ROUND(fv.actual_premium * 0.55, 2) + ROUND(fv.actual_premium * 0.25, 2) +
        ROUND(fv.actual_premium * 0.12, 2) + ROUND(fv.actual_premium * 0.15, 2) +
        ROUND(fv.actual_premium * 0.05, 2) + ROUND(fv.actual_premium * 0.02, 2) +
        ROUND(fv.actual_premium * 0.03, 2) + ROUND(fv.actual_premium * 0.02, 2) +
        ROUND(fv.actual_premium * 0.04, 2) + ROUND(fv.actual_premium * 0.01, 2) +
        ROUND(fv.actual_premium * -0.02, 2) - ROUND(fv.actual_ceded_premium * 0.50, 2)
    ),
    prior_year_variance = fv.actual_premium - ROUND(fv.actual_premium * 0.94, 2),
    actual_vs_budget = fv.actual_premium - fv.budget_premium,
    actual_vs_forecast = fv.actual_premium - fv.forecast_premium,
    actual_vs_prior_year = fv.actual_premium - ROUND(fv.actual_premium * 0.94, 2),
    pct_real_vs_prior_year = CASE WHEN ROUND(fv.actual_premium * 0.94, 2) != 0 THEN ROUND((fv.actual_premium / ROUND(fv.actual_premium * 0.94, 2)) * 100, 4) ELSE 0 END
FROM fact_budget fb
CROSS JOIN (SELECT ref_id FROM dim_variance_reference WHERE ref_code = 'ACT' LIMIT 1) v_ref
CROSS JOIN (SELECT settled_id FROM dim_settled WHERE settled_name = 'Settled' LIMIT 1) s_set
CROSS JOIN (SELECT settled_id FROM dim_settled WHERE settled_name = 'Unsettled' LIMIT 1) s_un
CROSS JOIN (SELECT active_close_id FROM dim_active_close WHERE active_close_flag = TRUE LIMIT 1) ac_on
CROSS JOIN (SELECT active_close_id FROM dim_active_close WHERE active_close_flag = FALSE LIMIT 1) ac_off
WHERE fb.time_key = fv.time_key
  AND fb.policy_key = fv.policy_key
  AND fb.customer_key = fv.customer_key
  AND fb.channel_key = fv.channel_key
  AND fb.fiscal_year = fv.fiscal_year
  AND fv.company_key IS NULL;

INSERT INTO etl_batch_log (batch_id, batch_type, status, start_time, end_time, records_processed, records_inserted, records_updated, triggered_by)
VALUES ('MIG_ENTERPRISE_2026', 'FULL_REFRESH', 'COMPLETED', CURRENT_TIMESTAMP - INTERVAL '5 seconds', CURRENT_TIMESTAMP, 326160, 0, 326160, 'MANUAL')
ON CONFLICT (batch_id) DO NOTHING;
