-- =============================================================================
-- CFO DASHBOARD - SEED DATA FOR DIMENSION TABLES (Simplified)
-- Insurance Company: Health, Motor & Fleet, Travel across USA & Europe
-- Matches data generation scripts and Cube.js schemas
-- =============================================================================

-- =============================================================================
-- COUNTRY DIMENSION (USA & Europe)
-- =============================================================================

INSERT INTO dim_country (country_code, country_name, region, sub_region, currency_code, currency_symbol, is_active) VALUES
-- USA
('US', 'United States of America', 'North America', 'Northern America', 'USD', '$', TRUE),
-- Europe
('GB', 'United Kingdom', 'Europe', 'Western Europe', 'GBP', '£', TRUE),
('DE', 'Germany', 'Europe', 'Western Europe', 'EUR', '€', TRUE),
('FR', 'France', 'Europe', 'Western Europe', 'EUR', '€', TRUE),
('IT', 'Italy', 'Europe', 'Southern Europe', 'EUR', '€', TRUE),
('ES', 'Spain', 'Europe', 'Southern Europe', 'EUR', '€', TRUE),
('NL', 'Netherlands', 'Europe', 'Western Europe', 'EUR', '€', TRUE),
('CH', 'Switzerland', 'Europe', 'Western Europe', 'CHF', 'CHF', TRUE);

-- =============================================================================
-- BUSINESS LINE DIMENSION
-- =============================================================================

INSERT INTO dim_business_line (bl_code, bl_name, bl_category, description, is_active) VALUES
('HLTH', 'Health', 'Personal', 'Health insurance including medical, dental, vision', TRUE),
('MOTF', 'Motor & Fleet', 'Commercial', 'Motor insurance for personal and commercial fleets', TRUE),
('TRVL', 'Travel', 'Personal', 'Travel insurance including trip cancellation, medical abroad', TRUE);

-- =============================================================================
-- DISTRIBUTION CHANNEL DIMENSION
-- =============================================================================

INSERT INTO dim_distribution_channel (channel_code, channel_name, channel_type, commission_rate, is_active) VALUES
('DIR', 'Direct', 'Owned', 0.0000, TRUE),
('BRK', 'Broker', 'Third Party', 0.1500, TRUE),
('AGT', 'Agent', 'Third Party', 0.1200, TRUE),
('BNC', 'Bancassurance', 'Partner', 0.1000, TRUE),
('DGT', 'Digital', 'Owned', 0.0500, TRUE),
('AFN', 'Affinity', 'Partner', 0.0800, TRUE);

-- =============================================================================
-- REINSURANCE DIMENSION
-- =============================================================================

INSERT INTO dim_reinsurance (reinsurance_code, reinsurer_name, treaty_type, treaty_name, attachment_point, limit_amount, commission_rate, is_active) VALUES
('MUNRE', 'Munich Re', 'Proportional', 'Quota Share 20%', 0, 0, 0.0500, TRUE),
('SWISSRE', 'Swiss Re', 'Proportional', 'Quota Share 25%', 0, 0, 0.0450, TRUE),
('HANNOVER', 'Hannover Re', 'Non-Proportional', 'Excess of Loss 10M xs 5M', 5000000, 10000000, 0.0200, TRUE),
('SCOR', 'SCOR', 'Non-Proportional', 'Excess of Loss 25M xs 10M', 10000000, 25000000, 0.0150, TRUE),
('LLOYDS', 'Lloyd''s Syndicate', 'Proportional', 'Surplus Share', 0, 0, 0.0300, TRUE),
('BRKH', 'Berkshire Hathaway', 'Non-Proportional', 'Cat XL 100M xs 50M', 50000000, 100000000, 0.0100, TRUE);

-- =============================================================================
-- CURRENCY DIMENSION
-- =============================================================================

INSERT INTO dim_currency (currency_code, currency_name, symbol, is_base, is_active) VALUES
('USD', 'US Dollar', '$', TRUE, TRUE),
('EUR', 'Euro', '€', FALSE, TRUE),
('GBP', 'British Pound', '£', FALSE, TRUE),
('CHF', 'Swiss Franc', 'CHF', FALSE, TRUE),
('CAD', 'Canadian Dollar', 'C$', FALSE, TRUE),
('AUD', 'Australian Dollar', 'A$', FALSE, TRUE);

-- =============================================================================
-- PRODUCT DIMENSION
-- =============================================================================

INSERT INTO dim_product (product_code, product_name, business_line_id, specialty_id, coverage_type, min_sum_insured, max_sum_insured, is_active) VALUES
-- Health Products (business_line_id = 1)
('HLTH-IND-BAS', 'Individual Basic', 1, 1, 'Indemnity', 0, 500000, TRUE),
('HLTH-IND-PREM', 'Individual Premium', 1, 1, 'Indemnity', 0, 2000000, TRUE),
('HLTH-GRP-STD', 'Group Standard', 1, 2, 'Indemnity', 0, 10000000, TRUE),
('HLTH-GRP-ENH', 'Group Enhanced', 1, 2, 'Indemnity', 0, 25000000, TRUE),
('HLTH-DEN-PREV', 'Dental Preventive', 1, 4, 'Fixed Benefit', 0, 50000, TRUE),
('HLTH-DEN-COMP', 'Dental Comprehensive', 1, 4, 'Indemnity', 0, 100000, TRUE),
('HLTH-VIS-BAS', 'Vision Basic', 1, 5, 'Fixed Benefit', 0, 20000, TRUE),
('HLTH-SUP-CI', 'Critical Illness', 1, 6, 'Fixed Benefit', 10000, 500000, TRUE),
('HLTH-SUP-ACC', 'Personal Accident', 1, 6, 'Fixed Benefit', 10000, 1000000, TRUE),
-- Motor & Fleet Products (business_line_id = 2)
('MOT-PVT-STD', 'Private Standard', 2, 7, 'Indemnity', 0, 100000, TRUE),
('MOT-PVT-PREM', 'Private Premium', 2, 7, 'Indemnity', 0, 250000, TRUE),
('MOT-COM-STD', 'Commercial Standard', 2, 8, 'Indemnity', 0, 500000, TRUE),
('MOT-FLT-STD', 'Fleet Standard', 2, 9, 'Indemnity', 0, 5000000, TRUE),
('MOT-FLT-TEL', 'Fleet Telematics', 2, 9, 'Indemnity', 0, 10000000, TRUE),
('MOT-HGV-STD', 'HGV Standard', 2, 11, 'Indemnity', 0, 1000000, TRUE),
('MOT-SPEC-CLS', 'Classic Vehicle', 2, 12, 'Agreed Value', 50000, 5000000, TRUE),
('MOT-SPEC-EV', 'Electric Vehicle', 2, 12, 'Indemnity', 0, 200000, TRUE),
-- Travel Products (business_line_id = 3)
('TRV-LEIS-SGL', 'Single Trip Leisure', 3, 13, 'Reimbursement', 0, 100000, TRUE),
('TRV-LEIS-FAM', 'Family Leisure', 3, 13, 'Reimbursement', 0, 250000, TRUE),
('TRV-BIZ-STD', 'Business Standard', 3, 14, 'Reimbursement', 0, 500000, TRUE),
('TRV-ANN-IND', 'Annual Individual', 3, 15, 'Reimbursement', 0, 100000, TRUE),
('TRV-ANN-FAM', 'Annual Family', 3, 15, 'Reimbursement', 0, 250000, TRUE),
('TRV-BP-STD', 'Backpacker Standard', 3, 16, 'Reimbursement', 0, 200000, TRUE),
('TRV-CRU-STD', 'Cruise Standard', 3, 17, 'Reimbursement', 0, 500000, TRUE),
('TRV-WIN-STD', 'Winter Sports', 3, 18, 'Reimbursement', 0, 100000, TRUE);

-- =============================================================================
-- BUDGET VERSION DIMENSION
-- =============================================================================

INSERT INTO dim_budget_version (version_code, version_name, fiscal_year, version_type, status, effective_from, effective_to, description) VALUES
('BUD-2024-APPROVED', '2024 Budget Approved', 2024, 'Approved', 'Active', '2023-12-01', '2024-12-31', 'Board approved 2024 budget'),
('BUD-2024-FINAL', '2024 Budget Final', 2024, 'Final', 'Active', '2024-01-01', '2024-12-31', 'Final locked budget for 2024'),
('BUD-2025-APPROVED', '2025 Budget Approved', 2025, 'Approved', 'Active', '2024-12-01', '2025-12-31', 'Board approved 2025 budget');

-- =============================================================================
-- FORECAST VERSION DIMENSION
-- =============================================================================

INSERT INTO dim_forecast_version (version_code, version_name, fiscal_year, forecast_month, version_type, status, effective_from, effective_to, description) VALUES
('FCST-2024-M06', 'June 2024 Forecast', 2024, 6, 'Quarterly Re-forecast', 'Active', '2024-06-30', '2024-07-31', 'Q2 re-forecast with H1 actuals'),
('FCST-2024-M09', 'September 2024 Forecast', 2024, 9, 'Quarterly Re-forecast', 'Active', '2024-09-30', '2024-10-31', 'Q3 re-forecast'),
('FCST-2024-M12', 'December 2024 Forecast', 2024, 12, 'Year-End', 'Active', '2024-12-31', '2024-12-31', 'Year-end forecast'),
('FCST-2025-M01', 'January 2025 Forecast', 2025, 1, 'Monthly Re-forecast', 'Active', '2025-01-31', '2025-02-28', 'Initial forecast for 2025');

-- =============================================================================
-- DATE DIMENSION POPULATION (2020-2026)
-- This will be populated by the ETL script
-- =============================================================================

-- The dim_date table will be populated by running:
-- SELECT populate_dim_date('2020-01-01'::date, '2026-12-31'::date);

-- =============================================================================
-- ALLOCATION DATE DIMENSION (populated after dim_date)
-- =============================================================================

-- INSERT INTO dim_allocation_date (date_id, allocation_type, allocation_period, is_active)
-- SELECT date_id, 'Accrual', 'Monthly', TRUE FROM dim_date
-- WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31'
-- UNION ALL
-- SELECT date_id, 'Cash', 'Monthly', TRUE FROM dim_date
-- WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31'
-- UNION ALL
-- SELECT date_id, 'Provision', 'Quarterly', TRUE FROM dim_date
-- WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31'
-- UNION ALL
-- SELECT date_id, 'Deferral', 'Monthly', TRUE FROM dim_date
-- WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31';

COMMIT;