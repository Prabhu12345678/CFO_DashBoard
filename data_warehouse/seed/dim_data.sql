-- =============================================================================
-- CFO DASHBOARD - SEED DATA FOR DIMENSION TABLES
-- Insurance Company: Health, Motor & Fleet, Travel across USA & Europe
-- =============================================================================

-- =============================================================================
-- COUNTRY DIMENSION (USA & Europe)
-- =============================================================================

INSERT INTO dim_country (country_code, country_name, region, sub_region, currency_code, currency_symbol, is_active) VALUES
-- USA
('USA', 'United States of America', 'USA', 'North America', 'USD', '$', TRUE),
-- Europe
('GBR', 'United Kingdom', 'Europe', 'Western Europe', 'GBP', '£', TRUE),
('DEU', 'Germany', 'Europe', 'Western Europe', 'EUR', '€', TRUE),
('FRA', 'France', 'Europe', 'Western Europe', 'EUR', '€', TRUE),
('ITA', 'Italy', 'Europe', 'Southern Europe', 'EUR', '€', TRUE),
('ESP', 'Spain', 'Europe', 'Southern Europe', 'EUR', '€', TRUE),
('NLD', 'Netherlands', 'Europe', 'Western Europe', 'EUR', '€', TRUE),
('BEL', 'Belgium', 'Europe', 'Western Europe', 'EUR', '€', TRUE),
('CHE', 'Switzerland', 'Europe', 'Western Europe', 'CHF', 'CHF', TRUE),
('AUT', 'Austria', 'Europe', 'Central Europe', 'EUR', '€', TRUE),
('POL', 'Poland', 'Europe', 'Central Europe', 'PLN', 'zł', TRUE),
('IRL', 'Ireland', 'Europe', 'Western Europe', 'EUR', '€', TRUE);

-- =============================================================================
-- COMPANY DIMENSION
-- =============================================================================

INSERT INTO dim_company (company_code, company_name, legal_entity, country_id, company_type, regulatory_body, is_active) VALUES
('INS-US-001', 'Global Insurance Holdings Inc.', 'Global Insurance Holdings Inc.', 1, 'Insurance', 'NAIC', TRUE),
('INS-US-002', 'Atlantic Health & Life Co.', 'Atlantic Health & Life Co.', 1, 'Insurance', 'NAIC', TRUE),
('INS-US-003', 'Pacific Motor & Fleet Underwriters', 'Pacific Motor & Fleet Underwriters', 1, 'Insurance', 'NAIC', TRUE),
('INS-GB-001', 'Britannia Insurance Group Ltd.', 'Britannia Insurance Group Ltd.', 2, 'Insurance', 'FCA/PRA', TRUE),
('INS-GB-002', 'London Travel & Leisure Assurance', 'London Travel & Leisure Assurance', 2, 'Insurance', 'FCA/PRA', TRUE),
('INS-DE-001', 'Deutsche Versicherung AG', 'Deutsche Versicherung AG', 3, 'Insurance', 'BaFin', TRUE),
('INS-FR-001', 'Assurance Française SA', 'Assurance Française SA', 4, 'Insurance', 'ACPR', TRUE),
('INS-NL-001', 'Orange Netherlands N.V.', 'Orange Netherlands N.V.', 7, 'Insurance', 'DNB/AFM', TRUE),
('RE-US-001', 'Global Reinsurance Partners', 'Global Reinsurance Partners', 1, 'Reinsurance', 'NAIC', TRUE),
('RE-EU-001', 'European Reinsurance Consortium', 'European Reinsurance Consortium', 4, 'Reinsurance', 'EIOPA', TRUE);

-- =============================================================================
-- BUSINESS LINE DIMENSION
-- =============================================================================

INSERT INTO dim_business_line (bl_code, bl_name, bl_category, description, regulatory_class, is_active) VALUES
('HLTH', 'Health', 'Personal', 'Health insurance including medical, dental, vision', 'Health Insurance', TRUE),
('MOTF', 'Motor & Fleet', 'Commercial', 'Motor insurance for personal and commercial fleets', 'Motor Insurance', TRUE),
('TRVL', 'Travel', 'Personal', 'Travel insurance including trip cancellation, medical abroad', 'Travel Insurance', TRUE);

-- =============================================================================
-- BUSINESS UNIT DIMENSION
-- =============================================================================

INSERT INTO dim_business_unit (bu_code, bu_name, business_line_id, region, is_active) VALUES
('HLTH-US', 'Health USA', 1, 'USA', TRUE),
('HLTH-EU', 'Health Europe', 1, 'Europe', TRUE),
('MOTF-US', 'Motor & Fleet USA', 2, 'USA', TRUE),
('MOTF-EU', 'Motor & Fleet Europe', 2, 'Europe', TRUE),
('TRVL-US', 'Travel USA', 3, 'USA', TRUE),
('TRVL-EU', 'Travel Europe', 3, 'Europe', TRUE),
('CORP-HLTH', 'Corporate Health Solutions', 1, 'Global', TRUE),
('CORP-MOTF', 'Corporate Fleet Solutions', 2, 'Global', TRUE),
('AFF-HLTH', 'Affinity Health Programs', 1, 'Global', TRUE),
('SPEC-RISK', 'Specialty Risk Underwriting', 2, 'Global', TRUE);

-- =============================================================================
-- SEGMENT DIMENSION
-- =============================================================================

INSERT INTO dim_segment (segment_code, segment_name, segment_tier, min_premium, max_premium, is_active) VALUES
('RET', 'Retail', 'Tier 1', 0, 50000, TRUE),
('SME', 'Small & Medium Enterprise', 'Tier 2', 50000, 500000, TRUE),
('CORP', 'Corporate', 'Tier 3', 500000, 5000000, TRUE),
('ENT', 'Enterprise', 'Tier 4', 5000000, 999999999, TRUE),
('AFF', 'Affinity', 'Tier 2', 0, 100000, TRUE);

-- =============================================================================
-- FREQUENCY DIMENSION
-- =============================================================================

INSERT INTO dim_frequency (frequency_code, frequency_name, periods_per_year, is_active) VALUES
('MTH', 'Monthly', 12, TRUE),
('QTR', 'Quarterly', 4, TRUE),
('SAA', 'Semi-Annual', 2, TRUE),
('ANN', 'Annual', 1, TRUE);

-- =============================================================================
-- REVENUE TYPE DIMENSION
-- =============================================================================

INSERT INTO dim_revenue_type (revenue_type_code, revenue_type_name, revenue_category, is_active) VALUES
('GWP', 'Gross Written Premium', 'Earned', TRUE),
('NWP', 'Net Written Premium', 'Earned', TRUE),
('GEP', 'Gross Earned Premium', 'Earned', TRUE),
('NEP', 'Net Earned Premium', 'Earned', TRUE),
('COMM', 'Commission Income', 'Other', TRUE),
('FEE', 'Fee Income', 'Other', TRUE),
('INV', 'Investment Income', 'Other', TRUE),
('REINS', 'Reinsurance Recoveries', 'Other', TRUE);

-- =============================================================================
-- BUSINESS TYPE DIMENSION
-- =============================================================================

INSERT INTO dim_business_type (business_type_code, business_type_name, business_type_group, is_active) VALUES
('NB', 'New Business', 'Origination', TRUE),
('RNW', 'Renewal', 'Retention', TRUE),
('END', 'Endorsement', 'Modification', TRUE),
('CAN', 'Cancellation', 'Modification', TRUE),
('MTA', 'Mid-Term Adjustment', 'Modification', TRUE),
('REINST', 'Reinstatement', 'Retention', TRUE);

-- =============================================================================
-- SPECIALTY DIMENSION
-- =============================================================================

INSERT INTO dim_specialty (specialty_code, specialty_name, business_line_id, description, is_active) VALUES
-- Health Specialties
('HLTH-IND', 'Individual Health', 1, 'Individual and family health plans', TRUE),
('HLTH-GRP', 'Group Health', 1, 'Employer-sponsored group health', TRUE),
('HLTH-MED', 'Medicare/Medicaid', 1, 'Government health programs', TRUE),
('HLTH-DEN', 'Dental', 1, 'Dental insurance plans', TRUE),
('HLTH-VIS', 'Vision', 1, 'Vision insurance plans', TRUE),
('HLTH-SUP', 'Supplemental Health', 1, 'Critical illness, accident, hospital indemnity', TRUE),
-- Motor & Fleet Specialties
('MOT-PVT', 'Private Motor', 2, 'Personal auto insurance', TRUE),
('MOT-COM', 'Commercial Motor', 2, 'Commercial vehicle insurance', TRUE),
('MOT-FLT', 'Fleet', 2, 'Fleet insurance (5+ vehicles)', TRUE),
('MOT-TAX', 'Taxi/Rideshare', 2, 'Taxi and rideshare insurance', TRUE),
('MOT-HGV', 'Heavy Goods Vehicle', 2, 'HGV and truck insurance', TRUE),
('MOT-SPEC', 'Specialty Vehicles', 2, 'Classic, electric, modified vehicles', TRUE),
-- Travel Specialties
('TRV-LEIS', 'Leisure Travel', 3, 'Holiday and leisure travel insurance', TRUE),
('TRV-BIZ', 'Business Travel', 3, 'Corporate business travel insurance', TRUE),
('TRV-ANN', 'Annual Multi-Trip', 3, 'Annual multi-trip policies', TRUE),
('TRV-BP', 'Backpacker/Long-stay', 3, 'Extended travel insurance', TRUE),
('TRV-CRU', 'Cruise', 3, 'Cruise-specific travel insurance', TRUE),
('TRV-WIN', 'Winter Sports', 3, 'Ski and winter sports coverage', TRUE);

-- =============================================================================
-- PRODUCT SPECIALTY DIMENSION
-- =============================================================================

INSERT INTO dim_product_specialty (ps_code, ps_name, specialty_id, product_line, is_active) VALUES
-- Health Products
('HLTH-IND-BAS', 'Individual Basic', 1, 'Health', TRUE),
('HLTH-IND-PREM', 'Individual Premium', 1, 'Health', TRUE),
('HLTH-GRP-STD', 'Group Standard', 2, 'Health', TRUE),
('HLTH-GRP-ENH', 'Group Enhanced', 2, 'Health', TRUE),
('HLTH-DEN-PREV', 'Dental Preventive', 4, 'Health', TRUE),
('HLTH-DEN-COMP', 'Dental Comprehensive', 4, 'Health', TRUE),
-- Motor Products
('MOT-PVT-STD', 'Private Standard', 7, 'Motor', TRUE),
('MOT-PVT-PREM', 'Private Premium', 7, 'Motor', TRUE),
('MOT-COM-STD', 'Commercial Standard', 8, 'Motor', TRUE),
('MOT-FLT-STD', 'Fleet Standard', 9, 'Motor', TRUE),
('MOT-FLT-TEL', 'Fleet Telematics', 9, 'Motor', TRUE),
-- Travel Products
('TRV-LEIS-SGL', 'Single Trip Leisure', 13, 'Travel', TRUE),
('TRV-LEIS-FAM', 'Family Leisure', 13, 'Travel', TRUE),
('TRV-BIZ-STD', 'Business Standard', 14, 'Travel', TRUE),
('TRV-ANN-IND', 'Annual Individual', 15, 'Travel', TRUE),
('TRV-ANN-FAM', 'Annual Family', 15, 'Travel', TRUE);

-- =============================================================================
-- MARKET SPECIALTY DIMENSION
-- =============================================================================

INSERT INTO dim_market_specialty (ms_code, ms_name, market_segment, geography, is_active) VALUES
('RET-US', 'Retail USA', 'Retail', 'USA', TRUE),
('RET-EU', 'Retail Europe', 'Retail', 'Europe', TRUE),
('SME-US', 'SME USA', 'SME', 'USA', TRUE),
('SME-EU', 'SME Europe', 'SME', 'Europe', TRUE),
('CORP-US', 'Corporate USA', 'Corporate', 'USA', TRUE),
('CORP-EU', 'Corporate Europe', 'Corporate', 'Europe', TRUE),
('ENT-US', 'Enterprise USA', 'Enterprise', 'USA', TRUE),
('ENT-EU', 'Enterprise Europe', 'Enterprise', 'Europe', TRUE),
('AFF-GLOBAL', 'Affinity Global', 'Affinity', 'Global', TRUE),
('BROKER-US', 'Broker Channel USA', 'Broker', 'USA', TRUE),
('BROKER-EU', 'Broker Channel Europe', 'Broker', 'Europe', TRUE),
('DIRECT-US', 'Direct Channel USA', 'Direct', 'USA', TRUE),
('DIRECT-EU', 'Direct Channel Europe', 'Direct', 'Europe', TRUE);

-- =============================================================================
-- LOSS REASON DIMENSION (Budget Cube)
-- =============================================================================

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
('OTHER', 'Other', 'Voluntary', TRUE);

-- =============================================================================
-- ADJUSTMENT DIMENSION (Variance Cube)
-- =============================================================================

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
('ACCRUAL', 'Accrual Adjustment', 'Other', 'Neutral', TRUE);

-- =============================================================================
-- SETTLED DIMENSION
-- =============================================================================

INSERT INTO dim_settled (settled_flag, settled_name, settled_date, settlement_type, created_at) VALUES
(TRUE, 'Settled', CURRENT_DATE, 'Full', CURRENT_TIMESTAMP),
(FALSE, 'Unsettled', NULL, 'Partial', CURRENT_TIMESTAMP),
(TRUE, 'Settled - Disputed', CURRENT_DATE, 'Disputed', CURRENT_TIMESTAMP);

-- =============================================================================
-- ACTIVE CLOSE DIMENSION
-- =============================================================================

INSERT INTO dim_active_close (active_close_flag, active_close_name, description, created_at) VALUES
(TRUE, 'Active', 'Policy is active and open', CURRENT_TIMESTAMP),
(FALSE, 'Closed', 'Policy is closed/expired', CURRENT_TIMESTAMP);

-- =============================================================================
-- ENTITY DIMENSION
-- =============================================================================

INSERT INTO dim_entity (entity_code, entity_name, entity_type, country_id, consolidation_flag, is_active) VALUES
('ENT-US-HOLD', 'US Holding Company', 'Legal Entity', 1, TRUE, TRUE),
('ENT-US-INS', 'US Insurance Subsidiary', 'Legal Entity', 1, TRUE, TRUE),
('ENT-GB-HOLD', 'UK Holding Company', 'Legal Entity', 2, TRUE, TRUE),
('ENT-GB-INS', 'UK Insurance Subsidiary', 'Legal Entity', 2, TRUE, TRUE),
('ENT-DE-INS', 'German Insurance Subsidiary', 'Legal Entity', 3, TRUE, TRUE),
('ENT-FR-INS', 'French Insurance Subsidiary', 'Legal Entity', 4, TRUE, TRUE),
('ENT-EU-HOLD', 'EU Holding Company', 'Legal Entity', 4, TRUE, TRUE),
('ENT-REINS', 'Reinsurance Entity', 'Legal Entity', 1, TRUE, TRUE),
('DIV-HLTH', 'Health Division', 'Division', 1, TRUE, TRUE),
('DIV-MOTF', 'Motor & Fleet Division', 'Division', 1, TRUE, TRUE),
('DIV-TRVL', 'Travel Division', 'Division', 1, TRUE, TRUE);

-- =============================================================================
-- REFERENCE DIMENSIONS
-- =============================================================================

-- Budget Reference
INSERT INTO dim_budget_reference (ref_code, ref_description, ref_category, is_active) VALUES
('BASE', 'Baseline Budget', 'Baseline', TRUE),
('ADJ', 'Budget Adjustment', 'Adjustment', TRUE),
('SCEN-BEST', 'Best Case Scenario', 'Scenario', TRUE),
('SCEN-WORST', 'Worst Case Scenario', 'Scenario', TRUE),
('SCEN-BASE', 'Base Case Scenario', 'Scenario', TRUE);

-- Forecast Reference
INSERT INTO dim_forecast_reference (ref_code, ref_description, ref_category, is_active) VALUES
('BASE', 'Baseline Forecast', 'Baseline', TRUE),
('BEST', 'Best Case Forecast', 'Best Case', TRUE),
('WORST', 'Worst Case Forecast', 'Worst Case', TRUE),
('QTR-ADJ', 'Quarterly Adjustment', 'Adjustment', TRUE),
('MTH-ADJ', 'Monthly Adjustment', 'Adjustment', TRUE);

-- Variance Reference
INSERT INTO dim_variance_reference (ref_code, ref_description, ref_category, is_active) VALUES
('ACT', 'Actuals', 'Actuals', TRUE),
('PROV', 'Provisions', 'Provisions', TRUE),
('ADJ', 'Adjustments', 'Adjustments', TRUE),
('RECL', 'Reclassification', 'Reclassification', TRUE),
('EST', 'Estimates', 'Estimates', TRUE);

-- =============================================================================
-- CLOSE PERIOD DIMENSION (Sample for 2024)
-- =============================================================================

INSERT INTO dim_close_period (period_code, period_name, year_number, month_number, quarter_number, period_type, status, close_date, lock_date, is_current) VALUES
('2024M01', 'January 2024', 2024, 1, 1, 'Monthly', 'Locked', '2024-02-05', '2024-02-10', FALSE),
('2024M02', 'February 2024', 2024, 2, 1, 'Monthly', 'Locked', '2024-03-05', '2024-03-10', FALSE),
('2024M03', 'March 2024', 2024, 3, 1, 'Monthly', 'Locked', '2024-04-05', '2024-04-10', FALSE),
('2024M04', 'April 2024', 2024, 4, 2, 'Monthly', 'Locked', '2024-05-05', '2024-05-10', FALSE),
('2024M05', 'May 2024', 2024, 5, 2, 'Monthly', 'Locked', '2024-06-05', '2024-06-10', FALSE),
('2024M06', 'June 2024', 2024, 6, 2, 'Monthly', 'Locked', '2024-07-05', '2024-07-10', FALSE),
('2024M07', 'July 2024', 2024, 7, 3, 'Monthly', 'Locked', '2024-08-05', '2024-08-10', FALSE),
('2024M08', 'August 2024', 2024, 8, 3, 'Monthly', 'Locked', '2024-09-05', '2024-09-10', FALSE),
('2024M09', 'September 2024', 2024, 9, 3, 'Monthly', 'Locked', '2024-10-05', '2024-10-10', FALSE),
('2024M10', 'October 2024', 2024, 10, 4, 'Monthly', 'Closed', '2024-11-05', NULL, FALSE),
('2024M11', 'November 2024', 2024, 11, 4, 'Monthly', 'Closed', '2024-12-05', NULL, FALSE),
('2024M12', 'December 2024', 2024, 12, 4, 'Monthly', 'Open', NULL, NULL, TRUE),
('2024Q1', 'Q1 2024', 2024, NULL, 1, 'Quarterly', 'Locked', '2024-04-15', '2024-04-20', FALSE),
('2024Q2', 'Q2 2024', 2024, NULL, 2, 'Quarterly', 'Locked', '2024-07-15', '2024-07-20', FALSE),
('2024Q3', 'Q3 2024', 2024, NULL, 3, 'Quarterly', 'Locked', '2024-10-15', '2024-10-20', FALSE),
('2024Q4', 'Q4 2024', 2024, NULL, 4, 'Quarterly', 'Open', NULL, NULL, TRUE),
('2024A', 'Annual 2024', 2024, NULL, NULL, 'Annual', 'Open', NULL, NULL, TRUE);

-- =============================================================================
-- BUDGET VERSION DIMENSION (Sample for 2024-2025)
-- =============================================================================

INSERT INTO dim_budget_version (version_code, version_name, fiscal_year, version_type, status, effective_from, effective_to, description) VALUES
('BUD-2024-DRAFT', '2024 Budget Draft', 2024, 'Draft', 'Archived', '2023-09-01', '2023-11-30', 'Initial draft budget for 2024'),
('BUD-2024-APPROVED', '2024 Budget Approved', 2024, 'Approved', 'Active', '2023-12-01', '2024-12-31', 'Board approved 2024 budget'),
('BUD-2024-FINAL', '2024 Budget Final', 2024, 'Final', 'Active', '2024-01-01', '2024-12-31', 'Final locked budget for 2024'),
('BUD-2024-REV1', '2024 Budget Revision 1', 2024, 'Revised', 'Active', '2024-04-01', '2024-12-31', 'Q1 revision based on actuals'),
('BUD-2024-REV2', '2024 Budget Revision 2', 2024, 'Revised', 'Active', '2024-07-01', '2024-12-31', 'Mid-year revision'),
('BUD-2025-DRAFT', '2025 Budget Draft', 2025, 'Draft', 'Active', '2024-09-01', '2024-11-30', 'Initial draft budget for 2025');

-- =============================================================================
-- FORECAST VERSION DIMENSION (Sample monthly re-forecasts)
-- =============================================================================

INSERT INTO dim_forecast_version (version_code, version_name, fiscal_year, forecast_month, version_type, status, effective_from, effective_to, description) VALUES
('FCST-2024-M01', 'January 2024 Forecast', 2024, 1, 'Monthly Re-forecast', 'Archived', '2024-01-31', '2024-02-28', 'Initial forecast for 2024'),
('FCST-2024-M02', 'February 2024 Forecast', 2024, 2, 'Monthly Re-forecast', 'Archived', '2024-02-29', '2024-03-31', 'Feb re-forecast with Jan actuals'),
('FCST-2024-M03', 'March 2024 Forecast', 2024, 3, 'Monthly Re-forecast', 'Archived', '2024-03-31', '2024-04-30', 'Mar re-forecast with Feb actuals'),
('FCST-2024-M04', 'April 2024 Forecast', 2024, 4, 'Monthly Re-forecast', 'Archived', '2024-04-30', '2024-05-31', 'Apr re-forecast with Q1 actuals'),
('FCST-2024-M05', 'May 2024 Forecast', 2024, 5, 'Monthly Re-forecast', 'Archived', '2024-05-31', '2024-06-30', 'May re-forecast'),
('FCST-2024-M06', 'June 2024 Forecast', 2024, 6, 'Quarterly Re-forecast', 'Archived', '2024-06-30', '2024-07-31', 'Q2 re-forecast with H1 actuals'),
('FCST-2024-M07', 'July 2024 Forecast', 2024, 7, 'Monthly Re-forecast', 'Archived', '2024-07-31', '2024-08-31', 'Jul re-forecast'),
('FCST-2024-M08', 'August 2024 Forecast', 2024, 8, 'Monthly Re-forecast', 'Archived', '2024-08-31', '2024-09-30', 'Aug re-forecast'),
('FCST-2024-M09', 'September 2024 Forecast', 2024, 9, 'Quarterly Re-forecast', 'Archived', '2024-09-30', '2024-10-31', 'Q3 re-forecast'),
('FCST-2024-M10', 'October 2024 Forecast', 2024, 10, 'Monthly Re-forecast', 'Active', '2024-10-31', '2024-11-30', 'Oct re-forecast'),
('FCST-2024-M11', 'November 2024 Forecast', 2024, 11, 'Monthly Re-forecast', 'Active', '2024-11-30', '2024-12-31', 'Nov re-forecast'),
('FCST-2024-M12', 'December 2024 Forecast', 2024, 12, 'Year-End', 'Active', '2024-12-31', '2024-12-31', 'Year-end forecast'),
('FCST-2025-M01', 'January 2025 Forecast', 2025, 1, 'Monthly Re-forecast', 'Active', '2025-01-31', '2025-02-28', 'Initial forecast for 2025');

-- =============================================================================
-- OFFICE DIMENSION
-- =============================================================================

INSERT INTO dim_office (office_code, office_name, city, state_province, country_id, office_type, timezone, is_active) VALUES
-- USA Offices
('US-NYC-HQ', 'New York Headquarters', 'New York', 'NY', 1, 'Head Office', 'America/New_York', TRUE),
('US-CHI', 'Chicago Regional Office', 'Chicago', 'IL', 1, 'Branch', 'America/Chicago', TRUE),
('US-LAX', 'Los Angeles Regional Office', 'Los Angeles', 'CA', 1, 'Branch', 'America/Los_Angeles', TRUE),
('US-DAL', 'Dallas Regional Office', 'Dallas', 'TX', 1, 'Branch', 'America/Chicago', TRUE),
('US-ATL', 'Atlanta Regional Office', 'Atlanta', 'GA', 1, 'Branch', 'America/New_York', TRUE),
('US-BOS', 'Boston Service Center', 'Boston', 'MA', 1, 'Service Center', 'America/New_York', TRUE),
('US-MIA', 'Miami Service Center', 'Miami', 'FL', 1, 'Service Center', 'America/New_York', TRUE),
('US-SEA', 'Seattle Service Center', 'Seattle', 'WA', 1, 'Service Center', 'America/Los_Angeles', TRUE),
('US-DEN', 'Denver Service Center', 'Denver', 'CO', 1, 'Service Center', 'America/Denver', TRUE),
('US-PHI', 'Philadelphia Service Center', 'Philadelphia', 'PA', 1, 'Service Center', 'America/New_York', TRUE),
-- Europe Offices
('GB-LON-HQ', 'London Headquarters', 'London', NULL, 2, 'Head Office', 'Europe/London', TRUE),
('GB-MAN', 'Manchester Office', 'Manchester', NULL, 2, 'Branch', 'Europe/London', TRUE),
('DE-FRA', 'Frankfurt Office', 'Frankfurt', 'Hesse', 3, 'Branch', 'Europe/Berlin', TRUE),
('DE-MUC', 'Munich Office', 'Munich', 'Bavaria', 3, 'Branch', 'Europe/Berlin', TRUE),
('FR-PAR', 'Paris Office', 'Paris', 'Île-de-France', 4, 'Branch', 'Europe/Paris', TRUE),
('NL-AMS', 'Amsterdam Office', 'Amsterdam', 'North Holland', 7, 'Branch', 'Europe/Amsterdam', TRUE),
('BE-BRU', 'Brussels Office', 'Brussels', 'Brussels-Capital', 8, 'Branch', 'Europe/Brussels', TRUE),
('CH-ZUR', 'Zurich Office', 'Zurich', 'Zurich', 9, 'Branch', 'Europe/Zurich', TRUE),
('IE-DUB', 'Dublin Office', 'Dublin', 'Leinster', 11, 'Branch', 'Europe/Dublin', TRUE),
('ES-MAD', 'Madrid Office', 'Madrid', 'Madrid', 6, 'Branch', 'Europe/Madrid', TRUE);

-- =============================================================================
-- ACCOUNT MANAGER DIMENSION (Sample 20)
-- =============================================================================

INSERT INTO dim_account_manager (am_code, am_name, am_email, territory, business_unit_id, hire_date, is_active) VALUES
('AM001', 'Sarah Johnson', 'sarah.johnson@company.com', 'US Northeast', 1, '2018-03-15', TRUE),
('AM002', 'Michael Chen', 'michael.chen@company.com', 'US Midwest', 1, '2019-07-22', TRUE),
('AM003', 'Emily Rodriguez', 'emily.rodriguez@company.com', 'US South', 3, '2020-01-10', TRUE),
('AM004', 'James Wilson', 'james.wilson@company.com', 'US West', 3, '2017-11-05', TRUE),
('AM005', 'Lisa Anderson', 'lisa.anderson@company.com', 'US Mid-Atlantic', 5, '2021-05-18', TRUE),
('AM006', 'David Thompson', 'david.thompson@company.com', 'UK & Ireland', 2, '2018-09-12', TRUE),
('AM007', 'Sophie Martin', 'sophie.martin@company.com', 'France & Benelux', 2, '2019-02-28', TRUE),
('AM008', 'Thomas Mueller', 'thomas.mueller@company.com', 'Germany & Austria', 4, '2016-10-03', TRUE),
('AM009', 'Claire Dubois', 'claire.dubois@company.com', 'Southern Europe', 4, '2020-06-14', TRUE),
('AM010', 'Robert Kim', 'robert.kim@company.com', 'Global Corporate Health', 7, '2017-04-21', TRUE),
('AM011', 'Jennifer Lee', 'jennifer.lee@company.com', 'Global Fleet', 8, '2018-12-07', TRUE),
('AM012', 'Marcus Williams', 'marcus.williams@company.com', 'US Health SME', 1, '2021-03-30', TRUE),
('AM013', 'Amanda Foster', 'amanda.foster@company.com', 'EU Health SME', 2, '2019-08-16', TRUE),
('AM014', 'Kevin Park', 'kevin.park@company.com', 'US Motor SME', 3, '2020-11-23', TRUE),
('AM015', 'Rachel Green', 'rachel.green@company.com', 'EU Motor SME', 4, '2021-01-11', TRUE),
('AM016', 'Steven Taylor', 'steven.taylor@company.com', 'Global Travel', 6, '2018-05-19', TRUE),
('AM017', 'Nicole Brown', 'nicole.brown@company.com', 'Affinity Health', 9, '2019-10-02', TRUE),
('AM018', 'Daniel White', 'daniel.white@company.com', 'Specialty Risk', 10, '2017-07-14', TRUE),
('AM019', 'Michelle Garcia', 'michelle.garcia@company.com', 'US Enterprise', 1, '2020-04-08', TRUE),
('AM020', 'Christopher Harris', 'christopher.harris@company.com', 'EU Enterprise', 2, '2021-09-27', TRUE);

-- =============================================================================
-- CUSTOMER DIMENSION (Sample 50 customers)
-- =============================================================================

INSERT INTO dim_customer (customer_code, customer_name, segment_id, account_manager_id, country_id, customer_type, industry, annual_premium, risk_profile, inception_date, is_active) VALUES
-- US Retail
('CUS-US-001', 'John Smith', 1, 1, 1, 'Individual', NULL, 2500, 'Low', '2020-01-15', TRUE),
('CUS-US-002', 'Maria Garcia', 1, 1, 1, 'Individual', NULL, 3200, 'Low', '2021-03-22', TRUE),
('CUS-US-003', 'Robert Johnson', 1, 2, 1, 'Individual', NULL, 1800, 'Medium', '2019-07-10', TRUE),
('CUS-US-004', 'Jennifer Williams', 1, 2, 1, 'Individual', NULL, 4100, 'Low', '2022-02-14', TRUE),
('CUS-US-005', 'David Brown', 1, 3, 1, 'Individual', NULL, 2900, 'Low', '2020-11-05', TRUE),
-- US SME
('CUS-US-006', 'Acme Manufacturing LLC', 2, 12, 1, 'Corporate', 'Manufacturing', 125000, 'Medium', '2018-06-01', TRUE),
('CUS-US-007', 'TechStart Solutions Inc.', 2, 12, 1, 'Corporate', 'Technology', 85000, 'Low', '2021-02-15', TRUE),
('CUS-US-008', 'Greenfield Logistics', 2, 14, 1, 'Corporate', 'Transportation', 210000, 'High', '2019-09-01', TRUE),
('CUS-US-009', 'Metro Health Clinics', 2, 12, 1, 'Corporate', 'Healthcare', 340000, 'Medium', '2020-04-01', TRUE),
('CUS-US-010', 'Sunrise Hospitality Group', 2, 12, 1, 'Corporate', 'Hospitality', 95000, 'Medium', '2021-08-15', TRUE),
-- US Corporate
('CUS-US-011', 'Global Financial Services', 3, 19, 1, 'Corporate', 'Financial Services', 1200000, 'Low', '2015-01-01', TRUE),
('CUS-US-012', 'National Retail Chain', 3, 19, 1, 'Corporate', 'Retail', 2500000, 'Medium', '2016-03-15', TRUE),
('CUS-US-013', 'Aerospace Dynamics Corp', 3, 19, 1, 'Corporate', 'Aerospace', 3800000, 'High', '2017-07-01', TRUE),
('CUS-US-014', 'Energy Solutions Inc.', 3, 19, 1, 'Corporate', 'Energy', 1800000, 'Medium', '2018-10-01', TRUE),
('CUS-US-015', 'Pharma Research Group', 3, 19, 1, 'Corporate', 'Pharmaceutical', 4200000, 'Low', '2019-01-15', TRUE),
-- EU Retail
('CUS-GB-001', 'James Wilson', 1, 6, 2, 'Individual', NULL, 1800, 'Low', '2020-05-20', TRUE),
('CUS-GB-002', 'Sarah Thompson', 1, 6, 2, 'Individual', NULL, 2200, 'Low', '2021-08-12', TRUE),
('CUS-DE-001', 'Hans Mueller', 1, 8, 3, 'Individual', NULL, 1500, 'Low', '2019-11-03', TRUE),
('CUS-FR-001', 'Marie Dubois', 1, 7, 4, 'Individual', NULL, 2000, 'Low', '2022-01-18', TRUE),
('CUS-NL-001', 'Jan de Vries', 1, 7, 7, 'Individual', NULL, 1700, 'Medium', '2020-06-25', TRUE),
-- EU SME
('CUS-GB-003', 'Brighton Tech Ltd.', 2, 13, 2, 'Corporate', 'Technology', 95000, 'Low', '2020-02-01', TRUE),
('CUS-DE-002', 'Munich Manufacturing GmbH', 2, 8, 3, 'Corporate', 'Manufacturing', 180000, 'Medium', '2018-07-15', TRUE),
('CUS-FR-002', 'Paris Logistics SAS', 2, 7, 4, 'Corporate', 'Transportation', 220000, 'High', '2019-04-01', TRUE),
('CUS-IT-001', 'Milan Health SpA', 2, 9, 5, 'Corporate', 'Healthcare', 290000, 'Medium', '2020-10-01', TRUE),
('CUS-ES-001', 'Madrid Hospitality SL', 2, 13, 6, 'Corporate', 'Hospitality', 110000, 'Medium', '2021-05-15', TRUE),
-- EU Corporate
('CUS-GB-004', 'London Financial Group', 3, 20, 2, 'Corporate', 'Financial Services', 1500000, 'Low', '2014-01-01', TRUE),
('CUS-DE-003', 'Berlin Industrial AG', 3, 20, 3, 'Corporate', 'Industrial', 2800000, 'Medium', '2015-06-15', TRUE),
('CUS-FR-003', 'Paris Retail SA', 3, 20, 4, 'Corporate', 'Retail', 3200000, 'Medium', '2016-09-01', TRUE),
('CUS-NL-002', 'Amsterdam Energy NV', 3, 20, 7, 'Corporate', 'Energy', 1900000, 'High', '2017-11-01', TRUE),
('CUS-CH-001', 'Zurich Pharma AG', 3, 20, 9, 'Corporate', 'Pharmaceutical', 4500000, 'Low', '2018-02-15', TRUE),
-- Affinity
('CUS-AFF-001', 'National Auto Association', 5, 17, 1, 'Corporate', 'Association', 550000, 'Low', '2019-01-01', TRUE),
('CUS-AFF-002', 'Professional Engineers Society', 5, 17, 2, 'Corporate', 'Association', 320000, 'Low', '2020-03-15', TRUE),
('CUS-AFF-003', 'Healthcare Workers Union', 5, 17, 1, 'Corporate', 'Union', 780000, 'Medium', '2021-07-01', TRUE),
-- Enterprise
('CUS-US-016', 'Fortune 500 Conglomerate', 4, 19, 1, 'Corporate', 'Conglomerate', 15000000, 'Low', '2012-01-01', TRUE),
('CUS-GB-005', 'Multinational Bank PLC', 4, 20, 2, 'Corporate', 'Banking', 12000000, 'Low', '2013-04-01', TRUE),
('CUS-DE-004', 'Global Auto Manufacturer', 4, 20, 3, 'Corporate', 'Automotive', 18000000, 'Medium', '2014-07-01', TRUE);

-- =============================================================================
-- POLICY DIMENSION (Sample - will be expanded by generators)
-- =============================================================================

-- Note: Policies are generated dynamically by the scheduler based on customers
-- This is a minimal seed for reference

-- =============================================================================
-- DISTRIBUTION CHANNEL DIMENSION
-- =============================================================================

INSERT INTO dim_distribution_channel (channel_code, channel_name, channel_type, commission_rate, is_active) VALUES
('DIR', 'Direct', 'Owned', 0.0000, TRUE),
('BRK', 'Broker', 'Third Party', 0.1500, TRUE),
('AGT', 'Agent', 'Third Party', 0.1200, TRUE),
('DIG', 'Digital', 'Owned', 0.0500, TRUE),
('BANC', 'Bancassurance', 'Partner', 0.1000, TRUE),
('AFF', 'Affinity', 'Partner', 0.0800, TRUE),
('WHL', 'Wholesale', 'Third Party', 0.2000, TRUE);

-- =============================================================================
-- REINSURANCE DIMENSION
-- =============================================================================

INSERT INTO dim_reinsurance (reinsurance_code, reinsurer_name, treaty_type, treaty_name, attachment_point, limit_amount, commission_rate, is_active) VALUES
('RE-001', 'Munich Re', 'Proportional', 'Quota Share 20%', 0, 0, 0.0500, TRUE),
('RE-002', 'Swiss Re', 'Proportional', 'Quota Share 25%', 0, 0, 0.0450, TRUE),
('RE-003', 'Hannover Re', 'Non-Proportional', 'Excess of Loss 10M xs 5M', 5000000, 10000000, 0.0200, TRUE),
('RE-004', 'SCOR', 'Non-Proportional', 'Excess of Loss 25M xs 10M', 10000000, 25000000, 0.0150, TRUE),
('RE-005', 'Lloyd''s Syndicate', 'Proportional', 'Surplus Share', 0, 0, 0.0300, TRUE),
('RE-006', 'PartnerRe', 'Facultative', 'Facultative Certificate', 0, 0, 0.0250, TRUE),
('RE-007', 'Berkshire Hathaway', 'Non-Proportional', 'Cat XL 100M xs 50M', 50000000, 100000000, 0.0100, TRUE);

-- =============================================================================
-- CURRENCY DIMENSION
-- =============================================================================

INSERT INTO dim_currency (currency_code, currency_name, symbol, is_base, is_active) VALUES
('USD', 'US Dollar', '$', TRUE, TRUE),
('EUR', 'Euro', '€', FALSE, TRUE),
('GBP', 'British Pound', '£', FALSE, TRUE),
('CHF', 'Swiss Franc', 'CHF', FALSE, TRUE),
('PLN', 'Polish Zloty', 'zł', FALSE, TRUE),
('CAD', 'Canadian Dollar', 'C$', FALSE, TRUE),
('AUD', 'Australian Dollar', 'A$', FALSE, TRUE),
('JPY', 'Japanese Yen', '¥', FALSE, TRUE);

-- =============================================================================
-- PRODUCT DIMENSION
-- =============================================================================

INSERT INTO dim_product (product_code, product_name, business_line_id, specialty_id, coverage_type, min_sum_insured, max_sum_insured, is_active) VALUES
-- Health Products
('HLTH-IND-BAS', 'Individual Basic', 1, 1, 'Indemnity', 0, 500000, TRUE),
('HLTH-IND-PREM', 'Individual Premium', 1, 1, 'Indemnity', 0, 2000000, TRUE),
('HLTH-GRP-STD', 'Group Standard', 1, 2, 'Indemnity', 0, 10000000, TRUE),
('HLTH-GRP-ENH', 'Group Enhanced', 1, 2, 'Indemnity', 0, 25000000, TRUE),
('HLTH-DEN-PREV', 'Dental Preventive', 1, 4, 'Fixed Benefit', 0, 50000, TRUE),
('HLTH-DEN-COMP', 'Dental Comprehensive', 1, 4, 'Indemnity', 0, 100000, TRUE),
('HLTH-VIS-BAS', 'Vision Basic', 1, 5, 'Fixed Benefit', 0, 20000, TRUE),
('HLTH-SUP-CI', 'Critical Illness', 1, 6, 'Fixed Benefit', 10000, 500000, TRUE),
('HLTH-SUP-ACC', 'Personal Accident', 1, 6, 'Fixed Benefit', 10000, 1000000, TRUE),
-- Motor & Fleet Products
('MOT-PVT-STD', 'Private Standard', 2, 7, 'Indemnity', 0, 100000, TRUE),
('MOT-PVT-PREM', 'Private Premium', 2, 7, 'Indemnity', 0, 250000, TRUE),
('MOT-COM-STD', 'Commercial Standard', 2, 8, 'Indemnity', 0, 500000, TRUE),
('MOT-FLT-STD', 'Fleet Standard', 2, 9, 'Indemnity', 0, 5000000, TRUE),
('MOT-FLT-TEL', 'Fleet Telematics', 2, 9, 'Indemnity', 0, 10000000, TRUE),
('MOT-HGV-STD', 'HGV Standard', 2, 11, 'Indemnity', 0, 1000000, TRUE),
('MOT-SPEC-CLS', 'Classic Vehicle', 2, 12, 'Agreed Value', 50000, 5000000, TRUE),
('MOT-SPEC-EV', 'Electric Vehicle', 2, 12, 'Indemnity', 0, 200000, TRUE),
-- Travel Products
('TRV-LEIS-SGL', 'Single Trip Leisure', 3, 13, 'Reimbursement', 0, 100000, TRUE),
('TRV-LEIS-FAM', 'Family Leisure', 3, 13, 'Reimbursement', 0, 250000, TRUE),
('TRV-BIZ-STD', 'Business Standard', 3, 14, 'Reimbursement', 0, 500000, TRUE),
('TRV-ANN-IND', 'Annual Individual', 3, 15, 'Reimbursement', 0, 100000, TRUE),
('TRV-ANN-FAM', 'Annual Family', 3, 15, 'Reimbursement', 0, 250000, TRUE),
('TRV-BP-STD', 'Backpacker Standard', 3, 16, 'Reimbursement', 0, 200000, TRUE),
('TRV-CRU-STD', 'Cruise Standard', 3, 17, 'Reimbursement', 0, 500000, TRUE),
('TRV-WIN-STD', 'Winter Sports', 3, 18, 'Reimbursement', 0, 100000, TRUE);

-- =============================================================================
-- DATE DIMENSION POPULATION (2020-2026)
-- =============================================================================

-- This will be populated by a function - see etl/load_dimensions.py
-- INSERT INTO dim_date (...) SELECT ... FROM generate_series('2020-01-01'::date, '2026-12-31'::date, '1 day');

-- =============================================================================
-- ALLOCATION DATE DIMENSION
-- =============================================================================

INSERT INTO dim_allocation_date (date_id, allocation_type, allocation_period, is_active)
SELECT date_id, 'Accrual', 'Monthly', TRUE FROM dim_date
WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31'
UNION ALL
SELECT date_id, 'Cash', 'Monthly', TRUE FROM dim_date
WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31'
UNION ALL
SELECT date_id, 'Provision', 'Quarterly', TRUE FROM dim_date
WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31'
UNION ALL
SELECT date_id, 'Deferral', 'Monthly', TRUE FROM dim_date
WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31';

COMMIT;