-- =============================================================================
-- CFO DASHBOARD - FACT FORECAST TABLE (Forecast Cube)
-- =============================================================================

CREATE TABLE fact_forecast (
    -- Surrogate Key
    forecast_key            BIGSERIAL PRIMARY KEY,

    -- Dimension Foreign Keys
    date_id                 INT NOT NULL REFERENCES dim_date(date_id),
    allocation_date_id      INT NOT NULL REFERENCES dim_allocation_date(alloc_date_id),
    country_id              INT NOT NULL REFERENCES dim_country(country_id),
    company_id              INT NOT NULL REFERENCES dim_company(company_id),
    customer_id             INT NOT NULL REFERENCES dim_customer(customer_id),
    account_manager_id      INT NOT NULL REFERENCES dim_account_manager(am_id),
    business_unit_id        INT NOT NULL REFERENCES dim_business_unit(bu_id),
    business_line_id        INT NOT NULL REFERENCES dim_business_line(bl_id),
    office_id               INT NOT NULL REFERENCES dim_office(office_id),
    policy_id               BIGINT NOT NULL REFERENCES dim_policy(policy_id),
    revenue_type_id         INT NOT NULL REFERENCES dim_revenue_type(revenue_type_id),
    business_type_id        INT NOT NULL REFERENCES dim_business_type(business_type_id),
    specialty_id            INT NOT NULL REFERENCES dim_specialty(specialty_id),
    product_specialty_id    INT NOT NULL REFERENCES dim_product_specialty(ps_id),
    market_specialty_id     INT NOT NULL REFERENCES dim_market_specialty(ms_id),
    segment_id              INT NOT NULL REFERENCES dim_segment(segment_id),
    frequency_id            INT NOT NULL REFERENCES dim_frequency(frequency_id),
    forecast_version_id     INT NOT NULL REFERENCES dim_forecast_version(version_id),
    forecast_reference_id   INT NOT NULL REFERENCES dim_forecast_reference(ref_id),
    entity_id               INT NOT NULL REFERENCES dim_entity(entity_id),

    -- =========================================================================
    -- BASE MEASURES
    -- =========================================================================
    amount                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Base amount
    last_record             DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Last Record

    -- =========================================================================
    -- BUSINESS MEASURES
    -- =========================================================================
    forecast                DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Forecast
    total_budget            DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Total Budget (from Budget Cube)
    budget_variance         DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Budget Variance (Forecast - Total Budget)

    -- =========================================================================
    -- ETL METADATA
    -- =========================================================================
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    batch_id                VARCHAR(50) NOT NULL,
    source_system           VARCHAR(50) DEFAULT 'FORECAST_SYSTEM',
    load_type               VARCHAR(20) DEFAULT 'INCREMENTAL'           -- 'FULL', 'INCREMENTAL'
);

-- =============================================================================
-- INDEXES FOR PERFORMANCE
-- =============================================================================

CREATE INDEX idx_fact_forecast_date ON fact_forecast(date_id);
CREATE INDEX idx_fact_forecast_version ON fact_forecast(forecast_version_id);
CREATE INDEX idx_fact_forecast_country ON fact_forecast(country_id);
CREATE INDEX idx_fact_forecast_company ON fact_forecast(company_id);
CREATE INDEX idx_fact_forecast_customer ON fact_forecast(customer_id);
CREATE INDEX idx_fact_forecast_bl ON fact_forecast(business_line_id);
CREATE INDEX idx_fact_forecast_bu ON fact_forecast(business_unit_id);
CREATE INDEX idx_fact_forecast_policy ON fact_forecast(policy_id);
CREATE INDEX idx_fact_forecast_rev_type ON fact_forecast(revenue_type_id);
CREATE INDEX idx_fact_forecast_bus_type ON fact_forecast(business_type_id);
CREATE INDEX idx_fact_forecast_batch ON fact_forecast(batch_id);

-- Composite indexes
CREATE INDEX idx_fact_forecast_ver_date ON fact_forecast(forecast_version_id, date_id);
CREATE INDEX idx_fact_forecast_bl_date ON fact_forecast(business_line_id, date_id);
CREATE INDEX idx_fact_forecast_country_bl ON fact_forecast(country_id, business_line_id);
CREATE INDEX idx_fact_forecast_customer_date ON fact_forecast(customer_id, date_id);

-- =============================================================================
-- CONSTRAINTS & VALIDATIONS
-- =============================================================================

-- Budget variance consistency
ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_budget_variance
    CHECK (budget_variance = forecast - total_budget);

-- Positive amounts
ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_positive_amount
    CHECK (amount >= 0);

ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_positive_forecast
    CHECK (forecast >= 0);

-- =============================================================================
-- TRIGGER FOR UPDATED_AT
-- =============================================================================

CREATE OR REPLACE FUNCTION update_fact_forecast_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_fact_forecast_updated_at
    BEFORE UPDATE ON fact_forecast
    FOR EACH ROW
    EXECUTE FUNCTION update_fact_forecast_updated_at();

-- =============================================================================
-- COMMENTS
-- =============================================================================

COMMENT ON TABLE fact_forecast IS 'Forecast Cube Fact Table - Updated revenue expectations vs budget targets';
COMMENT ON COLUMN fact_forecast.forecast IS 'Current forecast amount';
COMMENT ON COLUMN fact_forecast.total_budget IS 'Total budget from Budget Cube (linked via version/date)';
COMMENT ON COLUMN fact_forecast.budget_variance IS 'Forecast - Total Budget';