-- =============================================================================
-- CFO DASHBOARD - FACT VARIANCE TABLE (Variance Analysis Cube)
-- =============================================================================

CREATE TABLE fact_variance (
    -- Surrogate Key
    variance_key            BIGSERIAL PRIMARY KEY,

    -- Dimension Foreign Keys
    date_id                 INT NOT NULL REFERENCES dim_date(date_id),
    close_period_id         INT NOT NULL REFERENCES dim_close_period(period_id),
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
    frequency_id            INT NOT NULL REFERENCES dim_frequency(frequency_id),
    adjustment_id           INT REFERENCES dim_adjustment(adjustment_id),
    reference_id            INT REFERENCES dim_variance_reference(ref_id),
    settled_id              INT REFERENCES dim_settled(settled_id),
    active_close_id         INT REFERENCES dim_active_close(active_close_id),
    entity_id               INT NOT NULL REFERENCES dim_entity(entity_id),

    -- =========================================================================
    -- BASE MEASURES
    -- =========================================================================
    amount                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Amount
    transactions            BIGINT NOT NULL DEFAULT 0,                  -- Transactions (count)
    last_receipt            DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Last Receipt
    last_record             DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Last Record

    -- =========================================================================
    -- FINANCIAL MEASURES
    -- =========================================================================
    actual                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Actual
    prior_year              DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Prior Year
    budget                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Budget (from Budget Cube)
    total_budget            DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Total Budget
    forecast                DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Forecast (from Forecast Cube)
    total_forecast          DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Total Forecast

    -- =========================================================================
    -- REVENUE COMPONENTS
    -- =========================================================================
    invoiced                DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Invoiced
    provisions              DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Provisions
    issued                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Issued
    period_revenue          DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Period
    ad_hoc                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Ad Hoc
    cessions                DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Cessions
    received                DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Received
    ceded                   DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Ceded
    deferrals               DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Deferrals
    allocation              DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Allocation
    outstanding             DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Outstanding
    provision_reversal      DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Provision Reversal
    net_cancellation        DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Net Cancellation

    -- =========================================================================
    -- VARIANCE MEASURES
    -- =========================================================================
    budget_variance         DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Budget Variance
    forecast_variance       DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Forecast Variance
    prior_year_variance     DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Prior Year Variance
    actual_vs_budget        DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Actual vs Budget
    actual_vs_forecast      DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Actual vs Forecast
    actual_vs_prior_year    DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Actual vs Prior Year
    pct_real_vs_budget      DECIMAL(10,4) NOT NULL DEFAULT 0,           -- %Real vs Budget
    pct_real_vs_forecast    DECIMAL(10,4) NOT NULL DEFAULT 0,           -- %Real vs Forecast
    pct_real_vs_prior_year  DECIMAL(10,4) NOT NULL DEFAULT 0,           -- %Real vs Prior Year
    total_budget_variance   DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Total Budget Variance
    total_forecast_variance DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Total Forecast Variance

    -- =========================================================================
    -- ETL METADATA
    -- =========================================================================
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    batch_id                VARCHAR(50) NOT NULL,
    source_system           VARCHAR(50) DEFAULT 'VARIANCE_SYSTEM',
    load_type               VARCHAR(20) DEFAULT 'INCREMENTAL'           -- 'FULL', 'INCREMENTAL'
);

-- =============================================================================
-- INDEXES FOR PERFORMANCE
-- =============================================================================

CREATE INDEX idx_fact_variance_date ON fact_variance(date_id);
CREATE INDEX idx_fact_variance_close_period ON fact_variance(close_period_id);
CREATE INDEX idx_fact_variance_country ON fact_variance(country_id);
CREATE INDEX idx_fact_variance_company ON fact_variance(company_id);
CREATE INDEX idx_fact_variance_customer ON fact_variance(customer_id);
CREATE INDEX idx_fact_variance_bl ON fact_variance(business_line_id);
CREATE INDEX idx_fact_variance_bu ON fact_variance(business_unit_id);
CREATE INDEX idx_fact_variance_policy ON fact_variance(policy_id);
CREATE INDEX idx_fact_variance_rev_type ON fact_variance(revenue_type_id);
CREATE INDEX idx_fact_variance_bus_type ON fact_variance(business_type_id);
CREATE INDEX idx_fact_variance_batch ON fact_variance(batch_id);
CREATE INDEX idx_fact_variance_adjustment ON fact_variance(adjustment_id);
CREATE INDEX idx_fact_variance_settled ON fact_variance(settled_id);

-- Composite indexes for common query patterns
CREATE INDEX idx_fact_variance_period_bl ON fact_variance(close_period_id, business_line_id);
CREATE INDEX idx_fact_variance_country_bl ON fact_variance(country_id, business_line_id);
CREATE INDEX idx_fact_variance_customer_period ON fact_variance(customer_id, close_period_id);
CREATE INDEX idx_fact_variance_date_bl ON fact_variance(date_id, business_line_id);

-- =============================================================================
-- CONSTRAINTS & VALIDATIONS
-- =============================================================================

-- Variance measure consistency
ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_budget_var
    CHECK (budget_variance = actual - budget);

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_forecast_var
    CHECK (forecast_variance = actual - forecast);

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_prior_year_var
    CHECK (prior_year_variance = actual - prior_year);

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_actual_vs_budget
    CHECK (actual_vs_budget = actual - budget);

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_actual_vs_forecast
    CHECK (actual_vs_forecast = actual - forecast);

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_actual_vs_prior
    CHECK (actual_vs_prior_year = actual - prior_year);

-- Percentage calculations (avoid division by zero)
ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_pct_budget
    CHECK (
        (budget != 0 AND pct_real_vs_budget = ROUND((actual / budget) * 100, 4))
        OR (budget = 0 AND pct_real_vs_budget = 0)
    );

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_pct_forecast
    CHECK (
        (forecast != 0 AND pct_real_vs_forecast = ROUND((actual / forecast) * 100, 4))
        OR (forecast = 0 AND pct_real_vs_forecast = 0)
    );

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_pct_prior_year
    CHECK (
        (prior_year != 0 AND pct_real_vs_prior_year = ROUND((actual / prior_year) * 100, 4))
        OR (prior_year = 0 AND pct_real_vs_prior_year = 0)
    );

-- Total variance measures
ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_total_budget_var
    CHECK (total_budget_variance = actual - total_budget);

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_total_forecast_var
    CHECK (total_forecast_variance = actual - total_forecast);

-- Revenue components sum validation (optional - components should sum to actual)
-- ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_revenue_sum
--     CHECK (actual = invoiced + provisions + issued + period_revenue + ad_hoc
--                - cessions + received - ceded + deferrals + allocation
--                + outstanding + provision_reversal + net_cancellation);

-- Positive checks
ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_positive_transactions
    CHECK (transactions >= 0);

ALTER TABLE fact_variance ADD CONSTRAINT chk_variance_positive_amount
    CHECK (amount >= 0);

-- =============================================================================
-- TRIGGER FOR UPDATED_AT
-- =============================================================================

CREATE OR REPLACE FUNCTION update_fact_variance_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_fact_variance_updated_at
    BEFORE UPDATE ON fact_variance
    FOR EACH ROW
    EXECUTE FUNCTION update_fact_variance_updated_at();

-- =============================================================================
-- COMMENTS
-- =============================================================================

COMMENT ON TABLE fact_variance IS 'Variance Analysis Cube Fact Table - Actual vs Budget vs Forecast by Customer, Policy, Business Line and Time';
COMMENT ON COLUMN fact_variance.actual IS 'Actual revenue/premium recognized';
COMMENT ON COLUMN fact_variance.budget IS 'Budget amount from Budget Cube';
COMMENT ON COLUMN fact_variance.forecast IS 'Forecast amount from Forecast Cube';
COMMENT ON COLUMN fact_variance.budget_variance IS 'Actual - Budget';
COMMENT ON COLUMN fact_variance.forecast_variance IS 'Actual - Forecast';
COMMENT ON COLUMN fact_variance.prior_year_variance IS 'Actual - Prior Year';
COMMENT ON COLUMN fact_variance.pct_real_vs_budget IS '(Actual / Budget) * 100';
COMMENT ON COLUMN fact_variance.pct_real_vs_forecast IS '(Actual / Forecast) * 100';
COMMENT ON COLUMN fact_variance.pct_real_vs_prior_year IS '(Actual / Prior Year) * 100';
COMMENT ON COLUMN fact_variance.total_budget_variance IS 'Actual - Total Budget';
COMMENT ON COLUMN fact_variance.total_forecast_variance IS 'Actual - Total Forecast';