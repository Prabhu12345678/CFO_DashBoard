-- =============================================================================
-- CFO DASHBOARD - DATA WAREHOUSE DIMENSION TABLES (Simplified)
-- Insurance Company: Health, Motor & Fleet, Travel across USA & Europe
-- Matches data generation scripts and Cube.js schemas
-- =============================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "btree_gin";

-- =============================================================================
-- CORE DIMENSIONS (Used by all 3 cubes - Budget, Forecast, Variance)
-- =============================================================================

-- Country Dimension
CREATE TABLE dim_country (
    country_id          SERIAL PRIMARY KEY,
    country_code        VARCHAR(10) NOT NULL UNIQUE,      -- 'US', 'GB', 'DE', 'FR', etc.
    country_name        VARCHAR(100) NOT NULL,
    region              VARCHAR(50) NOT NULL,             -- 'North America', 'Europe'
    sub_region          VARCHAR(50),                      -- 'Western Europe', 'Northern America'
    currency_code       CHAR(3) NOT NULL,                 -- 'USD', 'EUR', 'GBP'
    currency_symbol     VARCHAR(5),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_country_region ON dim_country(region);
CREATE INDEX idx_dim_country_active ON dim_country(is_active);

-- Customer Dimension
CREATE TABLE dim_customer (
    customer_id         SERIAL PRIMARY KEY,
    customer_code       VARCHAR(30) NOT NULL UNIQUE,
    customer_name       VARCHAR(200) NOT NULL,
    customer_type       VARCHAR(50),                      -- 'Individual', 'Corporate', 'SME', 'Enterprise', 'Public Sector'
    industry            VARCHAR(100),
    annual_premium      DECIMAL(18,2),
    risk_profile        VARCHAR(20),                      -- 'Low', 'Medium', 'High', 'Very High'
    inception_date      DATE,
    country_id          INT NOT NULL REFERENCES dim_country(country_id),
    segment_id          INT,                              -- For future segment dimension
    account_manager_id  INT,                              -- For future account manager dimension
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_customer_country ON dim_customer(country_id);
CREATE INDEX idx_dim_customer_active ON dim_customer(is_active);
CREATE INDEX idx_dim_customer_type ON dim_customer(customer_type);
CREATE INDEX idx_dim_customer_risk ON dim_customer(risk_profile);

-- Business Line Dimension (Health, Motor & Fleet, Travel)
CREATE TABLE dim_business_line (
    bl_id               SERIAL PRIMARY KEY,
    bl_code             VARCHAR(20) NOT NULL UNIQUE,
    bl_name             VARCHAR(100) NOT NULL,            -- 'Health', 'Motor & Fleet', 'Travel'
    bl_category         VARCHAR(50),                      -- 'Personal', 'Commercial'
    description         TEXT,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_bl_active ON dim_business_line(is_active);

-- Policy Dimension
CREATE TABLE dim_policy (
    policy_id           BIGSERIAL PRIMARY KEY,
    policy_number       VARCHAR(50) NOT NULL UNIQUE,
    policy_type         VARCHAR(50),                      -- 'Health', 'Motor', 'Fleet', 'Travel'
    customer_id         INT NOT NULL REFERENCES dim_customer(customer_id),
    business_line_id    INT NOT NULL REFERENCES dim_business_line(bl_id),
    inception_date      DATE NOT NULL,
    expiry_date         DATE,
    renewal_date        DATE,
    premium_amount      DECIMAL(18,2),
    sum_insured         DECIMAL(18,2),
    currency_code       CHAR(3),
    status              VARCHAR(30),                      -- 'Active', 'Lapsed', 'Cancelled', 'Expired', 'Pending'
    distribution_channel VARCHAR(50),                     -- 'DIR', 'BRK', 'AGT', 'BNC', 'DGT', 'AFN'
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_policy_customer ON dim_policy(customer_id);
CREATE INDEX idx_dim_policy_bl ON dim_policy(business_line_id);
CREATE INDEX idx_dim_policy_dates ON dim_policy(inception_date, expiry_date);
CREATE INDEX idx_dim_policy_status ON dim_policy(status);
CREATE INDEX idx_dim_policy_active ON dim_policy(is_active);

-- Product Dimension
CREATE TABLE dim_product (
    product_id          SERIAL PRIMARY KEY,
    product_code        VARCHAR(20) NOT NULL UNIQUE,
    product_name        VARCHAR(150) NOT NULL,
    business_line_id    INT NOT NULL REFERENCES dim_business_line(bl_id),
    specialty_id        INT,                              -- For future specialty dimension
    coverage_type       VARCHAR(50),                      -- 'Indemnity', 'Fixed Benefit', 'Reimbursement'
    min_sum_insured     DECIMAL(18,2),
    max_sum_insured     DECIMAL(18,2),
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_product_bl ON dim_product(business_line_id);
CREATE INDEX idx_dim_product_active ON dim_product(is_active);

-- Distribution Channel Dimension
CREATE TABLE dim_distribution_channel (
    channel_id          SERIAL PRIMARY KEY,
    channel_code        VARCHAR(20) NOT NULL UNIQUE,      -- 'DIR', 'BRK', 'AGT', 'BNC', 'DGT', 'AFN'
    channel_name        VARCHAR(100) NOT NULL,            -- 'Direct', 'Broker', 'Agent', 'Bancassurance', 'Digital', 'Affinity'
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
    currency_code       CHAR(3) NOT NULL UNIQUE,          -- 'USD', 'EUR', 'GBP', 'CHF', 'CAD', 'AUD'
    currency_name       VARCHAR(50) NOT NULL,
    symbol              VARCHAR(5),
    is_base             BOOLEAN DEFAULT FALSE,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_currency_active ON dim_currency(is_active);

-- =============================================================================
-- TIME DIMENSIONS
-- =============================================================================

-- Date Dimension (Comprehensive - used as Time dimension in Cube.js)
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
    quarter_number      INT NOT NULL,                     -- 1-4 (Calendar)
    quarter_name        VARCHAR(10) NOT NULL,             -- 'Q1', 'Q2', 'Q3', 'Q4'
    half_year_number    INT NOT NULL DEFAULT 1,           -- 1-2 (Calendar H1/H2)
    year_number         INT NOT NULL,
    year_quarter        VARCHAR(10) NOT NULL,             -- '2024-Q1'
    year_half           VARCHAR(10) NOT NULL DEFAULT '2024-H1', -- '2024-H1'
    year_month          VARCHAR(10) NOT NULL,             -- '2024-01'
    fiscal_year         INT NOT NULL,                     -- Fiscal year (Oct-Sep)
    fiscal_quarter      INT NOT NULL,                     -- 1-4 (Fiscal)
    fiscal_half_year    INT NOT NULL DEFAULT 1,           -- 1-2 (Fiscal H1=Q1-Q2, H2=Q3-Q4)
    fiscal_month        INT NOT NULL,                     -- 1-12 (Fiscal)
    fiscal_year_quarter VARCHAR(15) NOT NULL,             -- 'FY2024-Q1'
    fiscal_year_half    VARCHAR(15) NOT NULL DEFAULT 'FY2024-H1', -- 'FY2024-H1'
    is_weekend          BOOLEAN NOT NULL,
    is_business_day     BOOLEAN NOT NULL,
    is_holiday          BOOLEAN DEFAULT FALSE,
    holiday_name        VARCHAR(100),
    season              VARCHAR(20),                      -- 'Spring', 'Summer', 'Autumn', 'Winter'
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_date_full ON dim_date(full_date);
CREATE INDEX idx_dim_date_fy_fq ON dim_date(fiscal_year, fiscal_quarter);
CREATE INDEX idx_dim_date_fy_fh ON dim_date(fiscal_year, fiscal_half_year);
CREATE INDEX idx_dim_date_ym ON dim_date(year_number, month_number);

-- =============================================================================
-- VERSION DIMENSIONS (Simplified - single version tracking)
-- =============================================================================

-- Budget Version Dimension (simplified)
CREATE TABLE dim_budget_version (
    version_id          SERIAL PRIMARY KEY,
    version_code        VARCHAR(30) NOT NULL UNIQUE,      -- 'BUD-2024-APPROVED'
    version_name        VARCHAR(100) NOT NULL,
    fiscal_year         INT NOT NULL,
    version_type        VARCHAR(30) NOT NULL,             -- 'Approved', 'Revised'
    status              VARCHAR(30) NOT NULL DEFAULT 'Active', -- 'Active', 'Archived'
    approved_by         INT,                              -- Reference to future account manager
    approved_date       DATE,
    effective_from      DATE,
    effective_to        DATE,
    description         TEXT,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_dim_budget_ver_fy ON dim_budget_version(fiscal_year);
CREATE INDEX idx_dim_budget_ver_status ON dim_budget_version(status);

-- Forecast Version Dimension (simplified)
CREATE TABLE dim_forecast_version (
    version_id          SERIAL PRIMARY KEY,
    version_code        VARCHAR(30) NOT NULL UNIQUE,      -- 'FCST-2024-M06'
    version_name        VARCHAR(100) NOT NULL,
    fiscal_year         INT NOT NULL,
    forecast_month      INT NOT NULL,                     -- 1-12 (month of forecast)
    version_type        VARCHAR(30) NOT NULL,             -- 'Monthly Re-forecast', 'Quarterly Re-forecast', 'Year-End'
    status              VARCHAR(30) NOT NULL DEFAULT 'Active', -- 'Active', 'Archived'
    approved_by         INT,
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

-- =============================================================================
-- UPDATED_AT TRIGGERS FOR ALL TABLES
-- =============================================================================

CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Apply triggers to all tables with updated_at
CREATE TRIGGER trigger_dim_country_updated_at     BEFORE UPDATE ON dim_country          FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_customer_updated_at    BEFORE UPDATE ON dim_customer         FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_business_line_updated_at BEFORE UPDATE ON dim_business_line    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_policy_updated_at      BEFORE UPDATE ON dim_policy           FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_product_updated_at     BEFORE UPDATE ON dim_product          FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_channel_updated_at     BEFORE UPDATE ON dim_distribution_channel FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_reinsurance_updated_at BEFORE UPDATE ON dim_reinsurance      FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_currency_updated_at    BEFORE UPDATE ON dim_currency         FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_budget_version_updated_at BEFORE UPDATE ON dim_budget_version FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trigger_dim_forecast_version_updated_at BEFORE UPDATE ON dim_forecast_version FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();