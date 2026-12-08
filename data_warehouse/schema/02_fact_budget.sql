-- =============================================================================
-- CFO DASHBOARD - FACT BUDGET TABLE (Budget Cube)
-- =============================================================================

CREATE TABLE fact_budget (
    -- Surrogate Key
    budget_key              BIGSERIAL PRIMARY KEY,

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
    loss_reason_id          INT REFERENCES dim_loss_reason(loss_reason_id),
    frequency_id            INT NOT NULL REFERENCES dim_frequency(frequency_id),
    budget_version_id       INT NOT NULL REFERENCES dim_budget_version(version_id),
    budget_reference_id     INT NOT NULL REFERENCES dim_budget_reference(ref_id),
    entity_id               INT NOT NULL REFERENCES dim_entity(entity_id),

    -- =========================================================================
    -- BASE MEASURES
    -- =========================================================================
    amount                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Base amount
    prior_year_one_off      DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Prior Year One-Off
    termination             DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Termination
    last_record             DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Last Record (flag/amount)

    -- =========================================================================
    -- BUDGET BUILD-UP MEASURES
    -- =========================================================================
    actual                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Actual
    deferrals               DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Deferrals
    starting_budget         DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Starting Budget
    -- prior_year_one_off    (already defined above)
    -- termination           (already defined above)

    -- =========================================================================
    -- LOSS ADJUSTMENT MEASURES
    -- =========================================================================
    loss                    DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Loss
    unit_transfer           DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Unit Transfer
    net_loss                DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Net Loss (Loss - Unit Transfer)

    -- =========================================================================
    -- PORTFOLIO ADJUSTMENT MEASURES
    -- =========================================================================
    timing                  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Timing
    fluctuation             DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Fluctuation
    other_adjustments       DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Other Adjustments
    portfolio_one_off       DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Portfolio One-Off

    -- =========================================================================
    -- NEW BUSINESS MEASURES
    -- =========================================================================
    new_business_one_off    DECIMAL(18,4) NOT NULL DEFAULT 0,           -- New Business One-Off
    recurring_new_business  DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Recurring New Business
    new_business            DECIMAL(18,4) NOT NULL DEFAULT 0,           -- New Business Total

    -- =========================================================================
    -- FINAL BUDGET MEASURES
    -- =========================================================================
    total_portfolio         DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Total Portfolio
    total_budget            DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Total Budget
    monthly_adjustment      DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Monthly Adjustment
    monthly_budget_total    DECIMAL(18,4) NOT NULL DEFAULT 0,           -- Monthly Budget Total

    -- =========================================================================
    -- ETL METADATA
    -- =========================================================================
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    batch_id                VARCHAR(50) NOT NULL,
    source_system           VARCHAR(50) DEFAULT 'BUDGET_SYSTEM',
    load_type               VARCHAR(20) DEFAULT 'INCREMENTAL'           -- 'FULL', 'INCREMENTAL'
);

-- =============================================================================
-- INDEXES FOR PERFORMANCE
-- =============================================================================

-- Primary query patterns
CREATE INDEX idx_fact_budget_date ON fact_budget(date_id);
CREATE INDEX idx_fact_budget_version ON fact_budget(budget_version_id);
CREATE INDEX idx_fact_budget_country ON fact_budget(country_id);
CREATE INDEX idx_fact_budget_company ON fact_budget(company_id);
CREATE INDEX idx_fact_budget_customer ON fact_budget(customer_id);
CREATE INDEX idx_fact_budget_bl ON fact_budget(business_line_id);
CREATE INDEX idx_fact_budget_bu ON fact_budget(business_unit_id);
CREATE INDEX idx_fact_budget_policy ON fact_budget(policy_id);
CREATE INDEX idx_fact_budget_rev_type ON fact_budget(revenue_type_id);
CREATE INDEX idx_fact_budget_bus_type ON fact_budget(business_type_id);
CREATE INDEX idx_fact_budget_batch ON fact_budget(batch_id);

-- Composite indexes for common query patterns
CREATE INDEX idx_fact_budget_ver_date ON fact_budget(budget_version_id, date_id);
CREATE INDEX idx_fact_budget_bl_date ON fact_budget(business_line_id, date_id);
CREATE INDEX idx_fact_budget_country_bl ON fact_budget(country_id, business_line_id);
CREATE INDEX idx_fact_budget_customer_date ON fact_budget(customer_id, date_id);

-- =============================================================================
-- PARTITIONING (Optional - for large volumes)
-- =============================================================================
-- ALTER TABLE fact_budget PARTITION BY RANGE (date_id);
-- CREATE TABLE fact_budget_2024 PARTITION OF fact_budget FOR VALUES FROM (20240101) TO (20250101);
-- CREATE TABLE fact_budget_2025 PARTITION OF fact_budget FOR VALUES FROM (20250101) TO (20260101);

-- =============================================================================
-- CONSTRAINTS & VALIDATIONS
-- =============================================================================

-- Ensure calculated measures are consistent
ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_net_loss
    CHECK (net_loss = loss - unit_transfer);

ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_new_business
    CHECK (new_business = new_business_one_off + recurring_new_business);

ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_total_portfolio
    CHECK (total_portfolio = starting_budget + net_loss + timing + fluctuation + other_adjustments + portfolio_one_off + new_business);

ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_total_budget
    CHECK (total_budget = total_portfolio + monthly_adjustment);

ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_monthly_total
    CHECK (monthly_budget_total = total_budget / 12);

-- Positive amounts for key measures
ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_positive_amount
    CHECK (amount >= 0);

ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_positive_total
    CHECK (total_budget >= 0);

-- =============================================================================
-- TRIGGER FOR UPDATED_AT
-- =============================================================================

CREATE OR REPLACE FUNCTION update_fact_budget_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_fact_budget_updated_at
    BEFORE UPDATE ON fact_budget
    FOR EACH ROW
    EXECUTE FUNCTION update_fact_budget_updated_at();

-- =============================================================================
-- COMMENTS
-- =============================================================================

COMMENT ON TABLE fact_budget IS 'Budget Cube Fact Table - Annual budget planning with build-up measures';
COMMENT ON COLUMN fact_budget.amount IS 'Base amount for budget line item';
COMMENT ON COLUMN fact_budget.starting_budget IS 'Actual + Deferrals';
COMMENT ON COLUMN fact_budget.net_loss IS 'Loss - Unit Transfer';
COMMENT ON COLUMN fact_budget.total_portfolio IS 'Starting Budget + Net Loss + Portfolio Adjustments + New Business';
COMMENT ON COLUMN fact_budget.total_budget IS 'Total Portfolio + Monthly Adjustment';
COMMENT ON COLUMN fact_budget.monthly_budget_total IS 'Total Budget / 12';