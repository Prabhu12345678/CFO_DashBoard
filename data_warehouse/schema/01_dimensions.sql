-- =============================================================================
-- CFO DASHBOARD - DATA WAREHOUSE DIMENSION TABLES
-- Insurance Company: Health, Motor & Fleet, Travel across USA & Europe
-- =============================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "btree_gin";

-- =============================================================================
-- CORE DIMENSIONS (Used by all 3 cubes)
-- =============================================================================

-- Country Dimension
CREATE TABLE dim_country (
    country_id          SERIAL PRIMARY KEY,
    country_code        VARCHAR(10) NOT NULL UNIQUE,      -- USA, GBR, DEU, FRA, etc.
    country_name        VARCHAR(100) NOT NULL,
    region              VARCHAR(20) NOT NULL,             -- 'USA', 'Europe'
    sub_region          VARCHAR(50),                      -- 'North America', 'Western Europe'
    currency_code       CHAR(3) NOT NULL,                 -- USD, EUR, GBP
    currency_symbol     VARCHAR(5),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_country_region ON dim_country(region);
CREATE INDEX idx_dim_country_active ON dim_country(is_active);

-- Company Dimension
CREATE TABLE dim_company (
    company_id          SERIAL PRIMARY KEY,
    company_code        VARCHAR(20) NOT NULL UNIQUE,
    company_name        VARCHAR(200) NOT NULL,
    legal_entity        VARCHAR(200),
    country_id          INT NOT NULL REFERENCES dim_country(country_id),
    company_type        VARCHAR(50),                      -- 'Insurance', 'Reinsurance', 'Broker'
    regulatory_body     VARCHAR(100),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_company_country ON dim_company(country_id);
CREATE INDEX idx_dim_company_active ON dim_company(is_active);

-- Customer Dimension
CREATE TABLE dim_customer (
    customer_id         SERIAL PRIMARY KEY,
    customer_code       VARCHAR(30) NOT NULL UNIQUE,
    customer_name       VARCHAR(200) NOT NULL,
    segment_id          INT REFERENCES dim_segment(segment_id),
    account_manager_id  INT REFERENCES dim_account_manager(am_id),
    country_id          INT NOT NULL REFERENCES dim_country(country_id),
    customer_type       VARCHAR(50),                      -- 'Individual', 'Corporate', 'SME'
    industry            VARCHAR(100),
    annual_premium      DECIMAL(18,2),
    risk_profile        VARCHAR(20),                      -- 'Low', 'Medium', 'High'
    inception_date      DATE,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_customer_segment ON dim_customer(segment_id);
CREATE INDEX idx_dim_customer_am ON dim_customer(account_manager_id);
CREATE INDEX idx_dim_customer_country ON dim_customer(country_id);
CREATE INDEX idx_dim_customer_active ON dim_customer(is_active);

-- Account Manager Dimension
CREATE TABLE dim_account_manager (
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

CREATE INDEX idx_dim_am_bu ON dim_account_manager(business_unit_id);
CREATE INDEX idx_dim_am_active ON dim_account_manager(is_active);

-- Business Unit Dimension
CREATE TABLE dim_business_unit (
    bu_id               SERIAL PRIMARY KEY,
    bu_code             VARCHAR(20) NOT NULL UNIQUE,
    bu_name             VARCHAR(150) NOT NULL,
    business_line_id    INT NOT NULL REFERENCES dim_business_line(bl_id),
    bu_head_id          INT REFERENCES dim_account_manager(am_id),
    region              VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_bu_bl ON dim_business_unit(business_line_id);
CREATE INDEX idx_dim_bu_active ON dim_business_unit(is_active);

-- Business Line Dimension (Health, Motor & Fleet, Travel)
CREATE TABLE dim_business_line (
    bl_id               SERIAL PRIMARY KEY,
    bl_code             VARCHAR(20) NOT NULL UNIQUE,
    bl_name             VARCHAR(100) NOT NULL,            -- 'Health', 'Motor & Fleet', 'Travel'
    bl_category         VARCHAR(50),                      -- 'Personal', 'Commercial'
    description         TEXT,
    regulatory_class    VARCHAR(100),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_bl_active ON dim_business_line(is_active);

-- Office Dimension
CREATE TABLE dim_office (
    office_id           SERIAL PRIMARY KEY,
    office_code         VARCHAR(20) NOT NULL UNIQUE,
    office_name         VARCHAR(150) NOT NULL,
    city                VARCHAR(100),
    state_province      VARCHAR(100),
    country_id          INT NOT NULL REFERENCES dim_country(country_id),
    office_type         VARCHAR(50),                      -- 'Head Office', 'Branch', 'Service Center'
    timezone            VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_office_country ON dim_office(country_id);
CREATE INDEX idx_dim_office_active ON dim_office(is_active);

-- Policy Dimension
CREATE TABLE dim_policy (
    policy_id           BIGSERIAL PRIMARY KEY,
    policy_number       VARCHAR(50) NOT NULL UNIQUE,
    policy_type         VARCHAR(50),                      -- 'Health', 'Motor', 'Fleet', 'Travel'
    customer_id         INT NOT NULL REFERENCES dim_customer(customer_id),
    business_line_id    INT NOT NULL REFERENCES dim_business_line(bl_id),
    business_unit_id    INT REFERENCES dim_business_unit(bu_id),
    office_id           INT REFERENCES dim_office(office_id),
    inception_date      DATE NOT NULL,
    expiry_date         DATE,
    renewal_date        DATE,
    premium_amount      DECIMAL(18,2),
    sum_insured         DECIMAL(18,2),
    currency_code       CHAR(3),
    status              VARCHAR(30),                      -- 'Active', 'Lapsed', 'Cancelled', 'Expired'
    distribution_channel VARCHAR(50),                     -- 'Direct', 'Broker', 'Agent', 'Digital'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_policy_customer ON dim_policy(customer_id);
CREATE INDEX idx_dim_policy_bl ON dim_policy(business_line_id);
CREATE INDEX idx_dim_policy_bu ON dim_policy(business_unit_id);
CREATE INDEX idx_dim_policy_dates ON dim_policy(inception_date, expiry_date);
CREATE INDEX idx_dim_policy_status ON dim_policy(status);
CREATE INDEX idx_dim_policy_active ON dim_policy(is_active);

-- Revenue Type Dimension
CREATE TABLE dim_revenue_type (
    revenue_type_id     SERIAL PRIMARY KEY,
    revenue_type_code   VARCHAR(20) NOT NULL UNIQUE,
    revenue_type_name   VARCHAR(100) NOT NULL,            -- 'Premium', 'Commission', 'Fee', 'Investment Income'
    revenue_category    VARCHAR(50),                      -- 'Earned', 'Unearned', 'Other'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Business Type Dimension
CREATE TABLE dim_business_type (
    business_type_id    SERIAL PRIMARY KEY,
    business_type_code  VARCHAR(20) NOT NULL UNIQUE,
    business_type_name  VARCHAR(100) NOT NULL,            -- 'New Business', 'Renewal', 'Endorsement', 'Cancellation'
    business_type_group VARCHAR(50),                      -- 'Origination', 'Retention', 'Modification'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Specialty Dimension
CREATE TABLE dim_specialty (
    specialty_id        SERIAL PRIMARY KEY,
    specialty_code      VARCHAR(20) NOT NULL UNIQUE,
    specialty_name      VARCHAR(100) NOT NULL,
    business_line_id    INT REFERENCES dim_business_line(bl_id),
    description         TEXT,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_specialty_bl ON dim_specialty(business_line_id);

-- Product Specialty Dimension
CREATE TABLE dim_product_specialty (
    ps_id               SERIAL PRIMARY KEY,
    ps_code             VARCHAR(20) NOT NULL UNIQUE,
    ps_name             VARCHAR(100) NOT NULL,
    specialty_id        INT REFERENCES dim_specialty(specialty_id),
    product_line        VARCHAR(100),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_ps_specialty ON dim_product_specialty(specialty_id);

-- Market Specialty Dimension
CREATE TABLE dim_market_specialty (
    ms_id               SERIAL PRIMARY KEY,
    ms_code             VARCHAR(20) NOT NULL UNIQUE,
    ms_name             VARCHAR(100) NOT NULL,
    market_segment      VARCHAR(50),                      -- 'Retail', 'Corporate', 'SME', 'Affinity'
    geography           VARCHAR(50),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Segment Dimension
CREATE TABLE dim_segment (
    segment_id          SERIAL PRIMARY KEY,
    segment_code        VARCHAR(20) NOT NULL UNIQUE,
    segment_name        VARCHAR(100) NOT NULL,            -- 'Retail', 'Corporate', 'SME', 'Affinity'
    segment_tier        VARCHAR(20),                      -- 'Tier 1', 'Tier 2', 'Tier 3'
    min_premium         DECIMAL(18,2),
    max_premium         DECIMAL(18,2),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Loss Reason Dimension (Budget Cube)
CREATE TABLE dim_loss_reason (
    loss_reason_id      SERIAL PRIMARY KEY,
    loss_reason_code    VARCHAR(20) NOT NULL UNIQUE,
    loss_reason_name    VARCHAR(100) NOT NULL,            -- 'Price', 'Coverage', 'Service', 'Claims', 'Competition'
    loss_category       VARCHAR(50),                      -- 'Voluntary', 'Involuntary', 'Regulatory'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Frequency Dimension
CREATE TABLE dim_frequency (
    frequency_id        SERIAL PRIMARY KEY,
    frequency_code      VARCHAR(20) NOT NULL UNIQUE,
    frequency_name      VARCHAR(50) NOT NULL,             -- 'Monthly', 'Quarterly', 'Semi-Annual', 'Annual'
    periods_per_year    INT NOT NULL,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Distribution Channel Dimension
CREATE TABLE dim_distribution_channel (
    channel_id          SERIAL PRIMARY KEY,
    channel_code        VARCHAR(20) NOT NULL UNIQUE,
    channel_name        VARCHAR(100) NOT NULL,            -- 'Direct', 'Broker', 'Agent', 'Digital', 'Bancassurance'
    channel_type        VARCHAR(50),                      -- 'Owned', 'Third Party', 'Partner'
    commission_rate     DECIMAL(5,4),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_channel_active ON dim_distribution_channel(is_active);

-- Reinsurance Dimension
CREATE TABLE dim_reinsurance (
    reinsurance_id      SERIAL PRIMARY KEY,
    reinsurance_code    VARCHAR(20) NOT NULL UNIQUE,
    reinsurer_name      VARCHAR(150) NOT NULL,
    treaty_type         VARCHAR(50),                      -- 'Proportional', 'Non-Proportional', 'Facultative'
    treaty_name         VARCHAR(100),
    attachment_point    DECIMAL(18,2),
    limit_amount        DECIMAL(18,2),
    commission_rate     DECIMAL(5,4),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_reinsurance_active ON dim_reinsurance(is_active);

-- Currency Dimension
CREATE TABLE dim_currency (
    currency_id         SERIAL PRIMARY KEY,
    currency_code       CHAR(3) NOT NULL UNIQUE,          -- USD, EUR, GBP, CHF, PLN
    currency_name       VARCHAR(50) NOT NULL,
    symbol              VARCHAR(5),
    is_base             BOOLEAN DEFAULT FALSE,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_currency_active ON dim_currency(is_active);

-- Product Dimension
CREATE TABLE dim_product (
    product_id          SERIAL PRIMARY KEY,
    product_code        VARCHAR(20) NOT NULL UNIQUE,
    product_name        VARCHAR(150) NOT NULL,
    business_line_id    INT NOT NULL REFERENCES dim_business_line(bl_id),
    specialty_id        INT REFERENCES dim_specialty(specialty_id),
    coverage_type       VARCHAR(50),                      -- 'Indemnity', 'Fixed Benefit', 'Reimbursement'
    min_sum_insured     DECIMAL(18,2),
    max_sum_insured     DECIMAL(18,2),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_product_bl ON dim_product(business_line_id);
CREATE INDEX idx_dim_product_specialty ON dim_product(specialty_id);
CREATE INDEX idx_dim_product_active ON dim_product(is_active);

-- =============================================================================
-- TIME DIMENSIONS
-- =============================================================================

-- Date Dimension (Comprehensive)
CREATE TABLE dim_date (
    date_id             INT PRIMARY KEY,                  -- YYYYMMDD format
    full_date           DATE NOT NULL UNIQUE,
    day_of_week         INT NOT NULL,                     -- 1=Sunday ... 7=Saturday
    day_name            VARCHAR(20) NOT NULL,
    day_of_month        INT NOT NULL,
    day_of_year         INT NOT NULL,
    week_of_year        INT NOT NULL,
    week_of_month       INT NOT NULL,
    month_number        INT NOT NULL,                     -- 1-12
    month_name          VARCHAR(20) NOT NULL,
    month_short_name    VARCHAR(10) NOT NULL,
    quarter_number      INT NOT NULL,                     -- 1-4
    quarter_name        VARCHAR(10) NOT NULL,             -- 'Q1', 'Q2', 'Q3', 'Q4'
    year_number         INT NOT NULL,
    year_quarter        VARCHAR(10) NOT NULL,             -- '2024-Q1'
    year_month          VARCHAR(10) NOT NULL,             -- '2024-01'
    fiscal_year         INT NOT NULL,
    fiscal_quarter      INT NOT NULL,                     -- 1-4
    fiscal_month        INT NOT NULL,                     -- 1-12
    fiscal_year_quarter VARCHAR(15) NOT NULL,             -- 'FY2024-Q1'
    is_weekend          BOOLEAN NOT NULL,
    is_business_day     BOOLEAN NOT NULL,
    is_holiday          BOOLEAN DEFAULT FALSE,
    holiday_name        VARCHAR(100),
    season              VARCHAR(20),                      -- 'Spring', 'Summer', 'Autumn', 'Winter'
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_date_full ON dim_date(full_date);
CREATE INDEX idx_dim_date_fy_fq ON dim_date(fiscal_year, fiscal_quarter);
CREATE INDEX idx_dim_date_ym ON dim_date(year_number, month_number);

-- Allocation Date Dimension
CREATE TABLE dim_allocation_date (
    alloc_date_id       SERIAL PRIMARY KEY,
    date_id             INT NOT NULL REFERENCES dim_date(date_id),
    allocation_type     VARCHAR(30) NOT NULL,             -- 'Accrual', 'Cash', 'Provision', 'Deferral'
    allocation_period   VARCHAR(20),                      -- 'Monthly', 'Quarterly', 'Annual'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_alloc_date ON dim_allocation_date(date_id);
CREATE INDEX idx_dim_alloc_type ON dim_allocation_date(allocation_type);

-- Close Period Dimension (Variance Cube)
CREATE TABLE dim_close_period (
    period_id           SERIAL PRIMARY KEY,
    period_code         VARCHAR(20) NOT NULL UNIQUE,      -- '2024M01', '2024Q1', '2024A'
    period_name         VARCHAR(50) NOT NULL,
    year_number         INT NOT NULL,
    month_number        INT,
    quarter_number      INT,
    period_type         VARCHAR(20) NOT NULL,             -- 'Monthly', 'Quarterly', 'Annual'
    status              VARCHAR(30) NOT NULL,             -- 'Open', 'Closed', 'Locked'
    close_date          DATE,
    lock_date           DATE,
    is_current          BOOLEAN DEFAULT FALSE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_close_period_ym ON dim_close_period(year_number, month_number);
CREATE INDEX idx_dim_close_period_status ON dim_close_period(status);
CREATE INDEX idx_dim_close_period_current ON dim_close_period(is_current);

-- =============================================================================
-- VERSION & REFERENCE DIMENSIONS
-- =============================================================================

-- Budget Version Dimension
CREATE TABLE dim_budget_version (
    version_id          SERIAL PRIMARY KEY,
    version_code        VARCHAR(30) NOT NULL UNIQUE,      -- 'BUD-2024-DRAFT', 'BUD-2024-APPROVED', 'BUD-2024-FINAL'
    version_name        VARCHAR(100) NOT NULL,
    fiscal_year         INT NOT NULL,
    version_type        VARCHAR(30) NOT NULL,             -- 'Draft', 'Approved', 'Final', 'Revised'
    status              VARCHAR(30) NOT NULL,             -- 'Active', 'Archived', 'Superseded'
    approved_by         INT REFERENCES dim_account_manager(am_id),
    approved_date       DATE,
    effective_from      DATE,
    effective_to        DATE,
    description         TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_budget_ver_fy ON dim_budget_version(fiscal_year);
CREATE INDEX idx_dim_budget_ver_status ON dim_budget_version(status);

-- Budget Reference Dimension
CREATE TABLE dim_budget_reference (
    ref_id              SERIAL PRIMARY KEY,
    ref_code            VARCHAR(30) NOT NULL UNIQUE,
    ref_description     VARCHAR(200),
    ref_category        VARCHAR(50),                      -- 'Baseline', 'Adjustment', 'Scenario'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Forecast Version Dimension
CREATE TABLE dim_forecast_version (
    version_id          SERIAL PRIMARY KEY,
    version_code        VARCHAR(30) NOT NULL UNIQUE,      -- 'FCST-2024-M01', 'FCST-2024-M06', 'FCST-2024-YE'
    version_name        VARCHAR(100) NOT NULL,
    fiscal_year         INT NOT NULL,
    forecast_month      INT NOT NULL,                     -- 1-12 (month of forecast)
    version_type        VARCHAR(30) NOT NULL,             -- 'Monthly Re-forecast', 'Quarterly Re-forecast', 'Year-End'
    status              VARCHAR(30) NOT NULL,             -- 'Active', 'Archived', 'Superseded'
    approved_by         INT REFERENCES dim_account_manager(am_id),
    approved_date       DATE,
    effective_from      DATE,
    effective_to        DATE,
    description         TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_fcst_ver_fy ON dim_forecast_version(fiscal_year);
CREATE INDEX idx_dim_fcst_ver_month ON dim_forecast_version(forecast_month);
CREATE INDEX idx_dim_fcst_ver_status ON dim_forecast_version(status);

-- Forecast Reference Dimension
CREATE TABLE dim_forecast_reference (
    ref_id              SERIAL PRIMARY KEY,
    ref_code            VARCHAR(30) NOT NULL UNIQUE,
    ref_description     VARCHAR(200),
    ref_category        VARCHAR(50),                      -- 'Baseline', 'Best Case', 'Worst Case', 'Scenario'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Variance Reference Dimension
CREATE TABLE dim_variance_reference (
    ref_id              SERIAL PRIMARY KEY,
    ref_code            VARCHAR(30) NOT NULL UNIQUE,
    ref_description     VARCHAR(200),
    ref_category        VARCHAR(50),                      -- 'Actuals', 'Provisions', 'Adjustments', 'Reclassification'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- VARIANCE-SPECIFIC DIMENSIONS
-- =============================================================================

-- Adjustment Dimension
CREATE TABLE dim_adjustment (
    adjustment_id       SERIAL PRIMARY KEY,
    adjustment_code     VARCHAR(30) NOT NULL UNIQUE,
    adjustment_name     VARCHAR(100) NOT NULL,            -- 'IBNR', 'Premium Deficiency', 'Reinsurance Recovery', 'Commission Adjustment'
    adjustment_type     VARCHAR(50),                      -- 'Reserve', 'Premium', 'Commission', 'Claim', 'Expense'
    impact_direction    VARCHAR(20),                      -- 'Positive', 'Negative', 'Neutral'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Settled Dimension
CREATE TABLE dim_settled (
    settled_id          SERIAL PRIMARY KEY,
    settled_flag        BOOLEAN NOT NULL,
    settled_name        VARCHAR(30) NOT NULL,             -- 'Settled', 'Unsettled'
    settled_date        DATE,
    settlement_type     VARCHAR(50),                      -- 'Full', 'Partial', 'Disputed'
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Active Close Dimension
CREATE TABLE dim_active_close (
    active_close_id     SERIAL PRIMARY KEY,
    active_close_flag   BOOLEAN NOT NULL,
    active_close_name   VARCHAR(30) NOT NULL,             -- 'Active', 'Closed'
    description         VARCHAR(200),
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Entity Dimension
CREATE TABLE dim_entity (
    entity_id           SERIAL PRIMARY KEY,
    entity_code         VARCHAR(30) NOT NULL UNIQUE,
    entity_name         VARCHAR(150) NOT NULL,
    entity_type         VARCHAR(50),                      -- 'Legal Entity', 'Branch', 'Division', 'Profit Center'
    parent_entity_id    INT REFERENCES dim_entity(entity_id),
    country_id          INT REFERENCES dim_country(country_id),
    consolidation_flag  BOOLEAN DEFAULT TRUE,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_entity_parent ON dim_entity(parent_entity_id);
CREATE INDEX idx_dim_entity_country ON dim_entity(country_id);
CREATE INDEX idx_dim_entity_active ON dim_entity(is_active);

-- =============================================================================
-- AUDIT / ETL TRACKING
-- =============================================================================

CREATE TABLE etl_batch_log (
    batch_id            VARCHAR(50) PRIMARY KEY,
    batch_type          VARCHAR(50) NOT NULL,             -- 'DIMENSION', 'BUDGET', 'FORECAST', 'VARIANCE', 'FULL_REFRESH'
    status              VARCHAR(30) NOT NULL,             -- 'STARTED', 'RUNNING', 'COMPLETED', 'FAILED'
    start_time          TIMESTAMP NOT NULL,
    end_time            TIMESTAMP,
    records_processed   BIGINT DEFAULT 0,
    records_inserted    BIGINT DEFAULT 0,
    records_updated     BIGINT DEFAULT 0,
    records_deleted     BIGINT DEFAULT 0,
    error_message       TEXT,
    triggered_by        VARCHAR(100),                     -- 'SCHEDULER', 'MANUAL', 'API'
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_etl_batch_status ON etl_batch_log(status);
CREATE INDEX idx_etl_batch_type ON etl_batch_log(batch_type);
CREATE INDEX idx_etl_batch_time ON etl_batch_log(start_time);