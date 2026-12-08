-- =============================================================================
-- CFO DASHBOARD - FACT BUDGET TABLE (Budget Cube)
-- Simplified schema matching data generation scripts and Cube.js
-- =============================================================================

CREATE TABLE fact_budget (
    -- Surrogate Key
    budget_key              BIGSERIAL PRIMARY KEY,

    -- Dimension Foreign Keys (using _key suffix to match data generation)
    policy_key              BIGINT NOT NULL REFERENCES dim_policy(policy_id),
    customer_key            INT NOT NULL REFERENCES dim_customer(customer_id),
    product_key             INT NOT NULL REFERENCES dim_product(product_id),
    business_line_key       INT NOT NULL REFERENCES dim_business_line(bl_id),
    country_key             INT NOT NULL REFERENCES dim_country(country_id),
    channel_key             INT NOT NULL REFERENCES dim_distribution_channel(channel_id),
    time_key                INT NOT NULL REFERENCES dim_date(date_id),
    currency_key            INT NOT NULL REFERENCES dim_currency(currency_id),
    reinsurance_key         INT REFERENCES dim_reinsurance(reinsurance_id),

    -- Budget Measures (Underwriting & Full P&L)
    budget_premium          DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_claims           DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_expenses         DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_profit           DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_ceded_premium    DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_net_premium      DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_ceded_claims     DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_net_claims       DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_investment_income DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_tax_expense      DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_net_income       DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Time Metadata
    fiscal_year             INT NOT NULL,
    fiscal_quarter          INT NOT NULL,

    -- ETL Metadata
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    batch_id                VARCHAR(50) NOT NULL,
    source_system           VARCHAR(50) DEFAULT 'BUDGET_SYSTEM',
    load_type               VARCHAR(20) DEFAULT 'INCREMENTAL'
);

-- =============================================================================
-- INDEXES FOR PERFORMANCE
-- =============================================================================

CREATE INDEX idx_fact_budget_time ON fact_budget(time_key);
CREATE INDEX idx_fact_budget_fy ON fact_budget(fiscal_year);
CREATE INDEX idx_fact_budget_bl ON fact_budget(business_line_key);
CREATE INDEX idx_fact_budget_country ON fact_budget(country_key);
CREATE INDEX idx_fact_budget_customer ON fact_budget(customer_key);
CREATE INDEX idx_fact_budget_policy ON fact_budget(policy_key);
CREATE INDEX idx_fact_budget_channel ON fact_budget(channel_key);
CREATE INDEX idx_fact_budget_currency ON fact_budget(currency_key);
CREATE INDEX idx_fact_budget_reinsurance ON fact_budget(reinsurance_key);

-- Composite indexes for common query patterns
CREATE INDEX idx_fact_budget_fy_bl ON fact_budget(fiscal_year, business_line_key);
CREATE INDEX idx_fact_budget_fy_country ON fact_budget(fiscal_year, country_key);
CREATE INDEX idx_fact_budget_customer_fy ON fact_budget(customer_key, fiscal_year);
CREATE INDEX idx_fact_budget_time_bl ON fact_budget(time_key, business_line_key);

-- =============================================================================
-- CONSTRAINTS & VALIDATIONS
-- =============================================================================

-- Profit = Premium - Claims - Expenses
ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_profit
    CHECK (budget_profit = budget_premium - budget_claims - budget_expenses);

-- Net P&L Identities
ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_net_premium
    CHECK (budget_net_premium = budget_premium - budget_ceded_premium);
ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_net_claims
    CHECK (budget_net_claims = budget_claims - budget_ceded_claims);
ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_net_income
    CHECK (budget_net_income = budget_net_premium - budget_net_claims - budget_expenses + budget_investment_income - budget_tax_expense);

-- Positive amounts
ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_positive_premium
    CHECK (budget_premium >= 0);

ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_positive_claims
    CHECK (budget_claims >= 0);

ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_positive_expenses
    CHECK (budget_expenses >= 0);

-- Fiscal quarter validation
ALTER TABLE fact_budget ADD CONSTRAINT chk_budget_fiscal_quarter
    CHECK (fiscal_quarter BETWEEN 1 AND 4);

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

COMMENT ON TABLE fact_budget IS 'Budget Cube Fact Table - Annual budget by policy, customer, business line, country, channel';
COMMENT ON COLUMN fact_budget.budget_premium IS 'Budgeted premium amount';
COMMENT ON COLUMN fact_budget.budget_claims IS 'Budgeted claims amount';
COMMENT ON COLUMN fact_budget.budget_expenses IS 'Budgeted expenses amount';
COMMENT ON COLUMN fact_budget.budget_profit IS 'Budgeted profit (Premium - Claims - Expenses)';
COMMENT ON COLUMN fact_budget.fiscal_year IS 'Fiscal year (Oct-Sep)';
COMMENT ON COLUMN fact_budget.fiscal_quarter IS 'Fiscal quarter (1-4)';


-- =============================================================================
-- CFO DASHBOARD - FACT FORECAST TABLE (Forecast Cube)
-- =============================================================================

CREATE TABLE fact_forecast (
    -- Surrogate Key
    forecast_key            BIGSERIAL PRIMARY KEY,

    -- Dimension Foreign Keys
    policy_key              BIGINT NOT NULL REFERENCES dim_policy(policy_id),
    customer_key            INT NOT NULL REFERENCES dim_customer(customer_id),
    product_key             INT NOT NULL REFERENCES dim_product(product_id),
    business_line_key       INT NOT NULL REFERENCES dim_business_line(bl_id),
    country_key             INT NOT NULL REFERENCES dim_country(country_id),
    channel_key             INT NOT NULL REFERENCES dim_distribution_channel(channel_id),
    time_key                INT NOT NULL REFERENCES dim_date(date_id),
    currency_key            INT NOT NULL REFERENCES dim_currency(currency_id),
    reinsurance_key         INT REFERENCES dim_reinsurance(reinsurance_id),

    -- Forecast Measures (Underwriting & Full P&L)
    forecast_premium        DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_claims         DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_expenses       DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_profit         DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_ceded_premium  DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_net_premium    DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_ceded_claims   DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_net_claims     DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_investment_income DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_tax_expense    DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_net_income     DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Time Metadata
    fiscal_year             INT NOT NULL,
    fiscal_quarter          INT NOT NULL,
    forecast_version        VARCHAR(20) NOT NULL DEFAULT 'F01',

    -- ETL Metadata
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    batch_id                VARCHAR(50) NOT NULL,
    source_system           VARCHAR(50) DEFAULT 'FORECAST_SYSTEM',
    load_type               VARCHAR(20) DEFAULT 'INCREMENTAL'
);

-- =============================================================================
-- INDEXES FOR PERFORMANCE
-- =============================================================================

CREATE INDEX idx_fact_forecast_time ON fact_forecast(time_key);
CREATE INDEX idx_fact_forecast_fy ON fact_forecast(fiscal_year);
CREATE INDEX idx_fact_forecast_version ON fact_forecast(forecast_version);
CREATE INDEX idx_fact_forecast_bl ON fact_forecast(business_line_key);
CREATE INDEX idx_fact_forecast_country ON fact_forecast(country_key);
CREATE INDEX idx_fact_forecast_customer ON fact_forecast(customer_key);
CREATE INDEX idx_fact_forecast_policy ON fact_forecast(policy_key);
CREATE INDEX idx_fact_forecast_channel ON fact_forecast(channel_key);
CREATE INDEX idx_fact_forecast_currency ON fact_forecast(currency_key);
CREATE INDEX idx_fact_forecast_reinsurance ON fact_forecast(reinsurance_key);

-- Composite indexes
CREATE INDEX idx_fact_forecast_fy_bl ON fact_forecast(fiscal_year, business_line_key);
CREATE INDEX idx_fact_forecast_fy_country ON fact_forecast(fiscal_year, country_key);
CREATE INDEX idx_fact_forecast_customer_fy ON fact_forecast(customer_key, fiscal_year);
CREATE INDEX idx_fact_forecast_time_bl ON fact_forecast(time_key, business_line_key);
CREATE INDEX idx_fact_forecast_ver_fy ON fact_forecast(forecast_version, fiscal_year);

-- =============================================================================
-- CONSTRAINTS & VALIDATIONS
-- =============================================================================

-- Profit = Premium - Claims - Expenses
ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_profit
    CHECK (forecast_profit = forecast_premium - forecast_claims - forecast_expenses);

-- Net P&L Identities
ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_net_premium
    CHECK (forecast_net_premium = forecast_premium - forecast_ceded_premium);
ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_net_claims
    CHECK (forecast_net_claims = forecast_claims - forecast_ceded_claims);
ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_net_income
    CHECK (forecast_net_income = forecast_net_premium - forecast_net_claims - forecast_expenses + forecast_investment_income - forecast_tax_expense);

-- Positive amounts
ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_positive_premium
    CHECK (forecast_premium >= 0);

ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_positive_claims
    CHECK (forecast_claims >= 0);

ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_positive_expenses
    CHECK (forecast_expenses >= 0);

-- Fiscal quarter validation
ALTER TABLE fact_forecast ADD CONSTRAINT chk_forecast_fiscal_quarter
    CHECK (fiscal_quarter BETWEEN 1 AND 4);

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

COMMENT ON TABLE fact_forecast IS 'Forecast Cube Fact Table - Updated revenue expectations by policy, customer, business line, country, channel';
COMMENT ON COLUMN fact_forecast.forecast_premium IS 'Forecasted premium amount';
COMMENT ON COLUMN fact_forecast.forecast_claims IS 'Forecasted claims amount';
COMMENT ON COLUMN fact_forecast.forecast_expenses IS 'Forecasted expenses amount';
COMMENT ON COLUMN fact_forecast.forecast_profit IS 'Forecasted profit (Premium - Claims - Expenses)';
COMMENT ON COLUMN fact_forecast.forecast_version IS 'Forecast version identifier (F01, F02, etc.)';


-- =============================================================================
-- CFO DASHBOARD - FACT VARIANCE TABLE (Variance Analysis Cube)
-- =============================================================================

CREATE TABLE fact_variance (
    -- Surrogate Key
    variance_key            BIGSERIAL PRIMARY KEY,

    -- Dimension Foreign Keys
    policy_key              BIGINT NOT NULL REFERENCES dim_policy(policy_id),
    customer_key            INT NOT NULL REFERENCES dim_customer(customer_id),
    product_key             INT NOT NULL REFERENCES dim_product(product_id),
    business_line_key       INT NOT NULL REFERENCES dim_business_line(bl_id),
    country_key             INT NOT NULL REFERENCES dim_country(country_id),
    channel_key             INT NOT NULL REFERENCES dim_distribution_channel(channel_id),
    time_key                INT NOT NULL REFERENCES dim_date(date_id),
    currency_key            INT NOT NULL REFERENCES dim_currency(currency_id),
    reinsurance_key         INT REFERENCES dim_reinsurance(reinsurance_id),

    -- Actual Measures (Underwriting & Full P&L)
    actual_premium          DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_claims           DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_expenses         DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_profit           DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_ceded_premium    DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_net_premium      DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_ceded_claims     DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_net_claims       DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_investment_income DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_tax_expense      DECIMAL(18,4) NOT NULL DEFAULT 0,
    actual_net_income       DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Budget Measures (Underwriting & Full P&L)
    budget_premium          DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_claims           DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_expenses         DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_profit           DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_ceded_premium    DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_net_premium      DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_ceded_claims     DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_net_claims       DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_investment_income DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_tax_expense      DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_net_income       DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Forecast Measures (Underwriting & Full P&L)
    forecast_premium        DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_claims         DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_expenses       DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_profit         DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_ceded_premium  DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_net_premium    DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_ceded_claims   DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_net_claims     DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_investment_income DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_tax_expense    DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_net_income     DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Budget Variance (Actual - Budget)
    budget_var_premium      DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_var_claims       DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_var_expenses     DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_var_profit       DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_var_net_income   DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Budget Variance %
    budget_var_premium_pct  DECIMAL(16,4) NOT NULL DEFAULT 0,
    budget_var_claims_pct   DECIMAL(16,4) NOT NULL DEFAULT 0,
    budget_var_expenses_pct DECIMAL(16,4) NOT NULL DEFAULT 0,
    budget_var_profit_pct   DECIMAL(16,4) NOT NULL DEFAULT 0,

    -- Forecast Variance (Actual - Forecast)
    forecast_var_premium    DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_var_claims     DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_var_expenses   DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_var_profit     DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_var_net_income DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Forecast Variance %
    forecast_var_premium_pct DECIMAL(16,4) NOT NULL DEFAULT 0,
    forecast_var_claims_pct  DECIMAL(16,4) NOT NULL DEFAULT 0,
    forecast_var_expenses_pct DECIMAL(16,4) NOT NULL DEFAULT 0,
    forecast_var_profit_pct  DECIMAL(16,4) NOT NULL DEFAULT 0,

    -- Variance Bridge Components (Premium)
    price_variance          DECIMAL(18,4) NOT NULL DEFAULT 0,
    volume_variance         DECIMAL(18,4) NOT NULL DEFAULT 0,
    mix_variance            DECIMAL(18,4) NOT NULL DEFAULT 0,
    fx_variance             DECIMAL(18,4) NOT NULL DEFAULT 0,
    other_variance          DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Time Metadata
    fiscal_year             INT NOT NULL,
    fiscal_quarter          INT NOT NULL,

    -- ETL Metadata
    created_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    batch_id                VARCHAR(50) NOT NULL,
    source_system           VARCHAR(50) DEFAULT 'VARIANCE_SYSTEM',
    load_type               VARCHAR(20) DEFAULT 'INCREMENTAL'
);

-- =============================================================================
-- INDEXES FOR PERFORMANCE
-- =============================================================================

CREATE INDEX idx_fact_variance_time ON fact_variance(time_key);
CREATE INDEX idx_fact_variance_fy ON fact_variance(fiscal_year);
CREATE INDEX idx_fact_variance_bl ON fact_variance(business_line_key);
CREATE INDEX idx_fact_variance_country ON fact_variance(country_key);
CREATE INDEX idx_fact_variance_customer ON fact_variance(customer_key);
CREATE INDEX idx_fact_variance_policy ON fact_variance(policy_key);
CREATE INDEX idx_fact_variance_channel ON fact_variance(channel_key);
CREATE INDEX idx_fact_variance_currency ON fact_variance(currency_key);
CREATE INDEX idx_fact_variance_reinsurance ON fact_variance(reinsurance_key);

-- Composite indexes for common query patterns
CREATE INDEX idx_fact_variance_fy_bl ON fact_variance(fiscal_year, business_line_key);
CREATE INDEX idx_fact_variance_fy_country ON fact_variance(fiscal_year, country_key);
CREATE INDEX idx_fact_variance_customer_fy ON fact_variance(customer_key, fiscal_year);
CREATE INDEX idx_fact_variance_time_bl ON fact_variance(time_key, business_line_key);
CREATE INDEX idx_fact_variance_fy_channel ON fact_variance(fiscal_year, channel_key);

-- =============================================================================
-- CONSTRAINTS & VALIDATIONS
-- =============================================================================

-- Actual Profit = Actual Premium - Actual Claims - Actual Expenses
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_actual_profit
    CHECK (actual_profit = actual_premium - actual_claims - actual_expenses);

-- Budget Profit = Budget Premium - Budget Claims - Budget Expenses
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_profit
    CHECK (budget_profit = budget_premium - budget_claims - budget_expenses);

-- Forecast Profit = Forecast Premium - Forecast Claims - Forecast Expenses
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_profit
    CHECK (forecast_profit = forecast_premium - forecast_claims - forecast_expenses);

-- Budget Variance = Actual - Budget
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_premium
    CHECK (budget_var_premium = actual_premium - budget_premium);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_claims
    CHECK (budget_var_claims = actual_claims - budget_claims);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_expenses
    CHECK (budget_var_expenses = actual_expenses - budget_expenses);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_profit
    CHECK (budget_var_profit = actual_profit - budget_profit);

-- Budget Variance % = (Actual - Budget) / Budget * 100
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_premium_pct
    CHECK (
        (budget_premium != 0 AND budget_var_premium_pct = ROUND((actual_premium - budget_premium) / budget_premium * 100, 4))
        OR (budget_premium = 0 AND budget_var_premium_pct = 0)
    );
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_claims_pct
    CHECK (
        (budget_claims != 0 AND budget_var_claims_pct = ROUND((actual_claims - budget_claims) / budget_claims * 100, 4))
        OR (budget_claims = 0 AND budget_var_claims_pct = 0)
    );
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_expenses_pct
    CHECK (
        (budget_expenses != 0 AND budget_var_expenses_pct = ROUND((actual_expenses - budget_expenses) / budget_expenses * 100, 4))
        OR (budget_expenses = 0 AND budget_var_expenses_pct = 0)
    );
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_profit_pct
    CHECK (
        (budget_profit != 0 AND budget_var_profit_pct = ROUND((actual_profit - budget_profit) / budget_profit * 100, 4))
        OR (budget_profit = 0 AND budget_var_profit_pct = 0)
    );

-- Forecast Variance = Actual - Forecast
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_premium
    CHECK (forecast_var_premium = actual_premium - forecast_premium);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_claims
    CHECK (forecast_var_claims = actual_claims - forecast_claims);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_expenses
    CHECK (forecast_var_expenses = actual_expenses - forecast_expenses);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_profit
    CHECK (forecast_var_profit = actual_profit - forecast_profit);

-- Forecast Variance % = (Actual - Forecast) / Forecast * 100
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_premium_pct
    CHECK (
        (forecast_premium != 0 AND forecast_var_premium_pct = ROUND((actual_premium - forecast_premium) / forecast_premium * 100, 4))
        OR (forecast_premium = 0 AND forecast_var_premium_pct = 0)
    );
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_claims_pct
    CHECK (
        (forecast_claims != 0 AND forecast_var_claims_pct = ROUND((actual_claims - forecast_claims) / forecast_claims * 100, 4))
        OR (forecast_claims = 0 AND forecast_var_claims_pct = 0)
    );
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_expenses_pct
    CHECK (
        (forecast_expenses != 0 AND forecast_var_expenses_pct = ROUND((actual_expenses - forecast_expenses) / forecast_expenses * 100, 4))
        OR (forecast_expenses = 0 AND forecast_var_expenses_pct = 0)
    );
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_profit_pct
    CHECK (
        (forecast_profit != 0 AND forecast_var_profit_pct = ROUND((actual_profit - forecast_profit) / forecast_profit * 100, 4))
        OR (forecast_profit = 0 AND forecast_var_profit_pct = 0)
    );

-- Variance Bridge Sum = Budget Variance Premium
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_bridge_sum
    CHECK (price_variance + volume_variance + mix_variance + fx_variance + other_variance = budget_var_premium);

-- Fiscal quarter validation
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_fiscal_quarter
    CHECK (fiscal_quarter BETWEEN 1 AND 4);

-- Positive amounts for actuals
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_positive_actual_premium
    CHECK (actual_premium >= 0);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_positive_actual_claims
    CHECK (actual_claims >= 0);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_positive_actual_expenses
    CHECK (actual_expenses >= 0);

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

COMMENT ON TABLE fact_variance IS 'Variance Analysis Cube Fact Table - Actual vs Budget vs Forecast with variance bridge';
COMMENT ON COLUMN fact_variance.actual_premium IS 'Actual premium recognized';
COMMENT ON COLUMN fact_variance.actual_claims IS 'Actual claims incurred';
COMMENT ON COLUMN fact_variance.actual_expenses IS 'Actual expenses incurred';
COMMENT ON COLUMN fact_variance.actual_profit IS 'Actual profit (Premium - Claims - Expenses)';
COMMENT ON COLUMN fact_variance.budget_premium IS 'Budgeted premium from Budget Cube';
COMMENT ON COLUMN fact_variance.budget_claims IS 'Budgeted claims from Budget Cube';
COMMENT ON COLUMN fact_variance.budget_expenses IS 'Budgeted expenses from Budget Cube';
COMMENT ON COLUMN fact_variance.budget_profit IS 'Budgeted profit from Budget Cube';
COMMENT ON COLUMN fact_variance.forecast_premium IS 'Forecasted premium from Forecast Cube';
COMMENT ON COLUMN fact_variance.forecast_claims IS 'Forecasted claims from Forecast Cube';
COMMENT ON COLUMN fact_variance.forecast_expenses IS 'Forecasted expenses from Forecast Cube';
COMMENT ON COLUMN fact_variance.forecast_profit IS 'Forecasted profit from Forecast Cube';
COMMENT ON COLUMN fact_variance.budget_var_premium IS 'Budget Variance Premium (Actual - Budget)';
COMMENT ON COLUMN fact_variance.forecast_var_premium IS 'Forecast Variance Premium (Actual - Forecast)';
COMMENT ON COLUMN fact_variance.price_variance IS 'Price variance component (rate changes)';
COMMENT ON COLUMN fact_variance.volume_variance IS 'Volume variance component (policy count changes)';
COMMENT ON COLUMN fact_variance.mix_variance IS 'Mix variance component (product/customer mix changes)';
COMMENT ON COLUMN fact_variance.fx_variance IS 'FX variance component (currency effects)';
COMMENT ON COLUMN fact_variance.other_variance IS 'Other variance component (residual)';

-- Net P&L identities on fact_variance
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_actual_net_premium
    CHECK (actual_net_premium = actual_premium - actual_ceded_premium);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_actual_net_claims
    CHECK (actual_net_claims = actual_claims - actual_ceded_claims);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_actual_net_income
    CHECK (actual_net_income = actual_net_premium - actual_net_claims - actual_expenses + actual_investment_income - actual_tax_expense);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_budget_var_net_income
    CHECK (budget_var_net_income = actual_net_income - budget_net_income);
ALTER TABLE fact_variance ADD CONSTRAINT chk_var_forecast_var_net_income
    CHECK (forecast_var_net_income = actual_net_income - forecast_net_income);


-- =============================================================================
-- CFO DASHBOARD - FACT BALANCE SHEET TABLE (Balance Sheet Cube)
-- Point-in-time insurance balance sheet positions by Business Line, Country, Date
-- Strictly enforces Total Assets = Total Liabilities + Shareholders Equity
-- =============================================================================

CREATE TABLE fact_balance_sheet (
    balance_sheet_key           BIGSERIAL PRIMARY KEY,

    -- Dimension Foreign Keys
    business_line_key           INT NOT NULL REFERENCES dim_business_line(bl_id),
    country_key                 INT NOT NULL REFERENCES dim_country(country_id),
    time_key                    INT NOT NULL REFERENCES dim_date(date_id),
    currency_key                INT NOT NULL REFERENCES dim_currency(currency_id),

    -- Assets (Actual)
    cash_and_equivalents        DECIMAL(18,4) NOT NULL DEFAULT 0,
    investment_portfolio        DECIMAL(18,4) NOT NULL DEFAULT 0,
    premiums_receivable         DECIMAL(18,4) NOT NULL DEFAULT 0,
    reinsurance_recoverables    DECIMAL(18,4) NOT NULL DEFAULT 0,
    deferred_acquisition_costs  DECIMAL(18,4) NOT NULL DEFAULT 0,
    total_assets                DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Liabilities (Actual)
    claims_reserves             DECIMAL(18,4) NOT NULL DEFAULT 0,
    unearned_premium_reserves   DECIMAL(18,4) NOT NULL DEFAULT 0,
    reinsurance_payables        DECIMAL(18,4) NOT NULL DEFAULT 0,
    other_liabilities           DECIMAL(18,4) NOT NULL DEFAULT 0,
    total_liabilities           DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Equity & Solvency (Actual)
    shareholders_equity         DECIMAL(18,4) NOT NULL DEFAULT 0,
    required_solvency_capital   DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Budget & Forecast Balance Sheet Baselines
    budget_total_assets         DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_claims_reserves      DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_total_liabilities    DECIMAL(18,4) NOT NULL DEFAULT 0,
    budget_equity               DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_total_assets       DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_claims_reserves    DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_total_liabilities  DECIMAL(18,4) NOT NULL DEFAULT 0,
    forecast_equity             DECIMAL(18,4) NOT NULL DEFAULT 0,

    -- Snapshot Rollup Flags (prevent double-counting point-in-time stocks)
    is_month_end                BOOLEAN NOT NULL DEFAULT FALSE,
    is_quarter_end              BOOLEAN NOT NULL DEFAULT FALSE,
    is_half_year_end            BOOLEAN NOT NULL DEFAULT FALSE,
    is_year_end                 BOOLEAN NOT NULL DEFAULT FALSE,
    is_latest_snapshot          BOOLEAN NOT NULL DEFAULT FALSE,

    -- Time Metadata
    fiscal_year                 INT NOT NULL,
    fiscal_quarter              INT NOT NULL,

    -- ETL Metadata
    created_at                  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at                  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    batch_id                    VARCHAR(50) NOT NULL
);

CREATE INDEX idx_fact_bs_time ON fact_balance_sheet(time_key);
CREATE INDEX idx_fact_bs_fy ON fact_balance_sheet(fiscal_year);
CREATE INDEX idx_fact_bs_bl ON fact_balance_sheet(business_line_key);
CREATE INDEX idx_fact_bs_country ON fact_balance_sheet(country_key);
CREATE INDEX idx_fact_bs_latest ON fact_balance_sheet(is_latest_snapshot);
CREATE INDEX idx_fact_bs_flags ON fact_balance_sheet(is_month_end, is_quarter_end, is_half_year_end, is_year_end);

ALTER TABLE fact_balance_sheet ADD CONSTRAINT chk_bs_total_assets
    CHECK (total_assets = cash_and_equivalents + investment_portfolio + premiums_receivable + reinsurance_recoverables + deferred_acquisition_costs);
ALTER TABLE fact_balance_sheet ADD CONSTRAINT chk_bs_total_liabilities
    CHECK (total_liabilities = claims_reserves + unearned_premium_reserves + reinsurance_payables + other_liabilities);
ALTER TABLE fact_balance_sheet ADD CONSTRAINT chk_bs_accounting_identity
    CHECK (total_assets = total_liabilities + shareholders_equity);
ALTER TABLE fact_balance_sheet ADD CONSTRAINT chk_bs_budget_identity
    CHECK (budget_total_assets = budget_total_liabilities + budget_equity);
ALTER TABLE fact_balance_sheet ADD CONSTRAINT chk_bs_forecast_identity
    CHECK (forecast_total_assets = forecast_total_liabilities + forecast_equity);
ALTER TABLE fact_balance_sheet ADD CONSTRAINT chk_bs_fiscal_quarter
    CHECK (fiscal_quarter BETWEEN 1 AND 4);

CREATE OR REPLACE FUNCTION update_fact_bs_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_fact_bs_updated_at
    BEFORE UPDATE ON fact_balance_sheet
    FOR EACH ROW
    EXECUTE FUNCTION update_fact_bs_updated_at();