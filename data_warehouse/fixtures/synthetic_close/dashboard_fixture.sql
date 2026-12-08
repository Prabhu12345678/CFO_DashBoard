-- Load into an empty disposable database after the project's Docker bootstrap SQL.
BEGIN;

INSERT INTO dim_entity (entity_code, entity_name, entity_type, country_id, is_active)
VALUES ('SYNTH-HEALTH-US', 'Synthetic US Health', 'Operating', 1, TRUE);

INSERT INTO dim_customer (customer_code, customer_name, country_id)
VALUES ('SYNTH-CLOSE', 'Synthetic close customer', 1);

INSERT INTO dim_policy (policy_number, customer_id, business_line_id, inception_date)
SELECT 'SYNTH-CLOSE', customer_id, 1, DATE '2026-10-01'
FROM dim_customer
WHERE customer_code = 'SYNTH-CLOSE';

INSERT INTO fact_variance (
    policy_key, customer_key, product_key, business_line_key, country_key, channel_key,
    entity_key, time_key, currency_key, fiscal_year, fiscal_quarter, batch_id, source_system,
    actual_premium, actual_claims, actual_expenses, actual_profit, actual_net_premium,
    actual_net_claims, actual_investment_income, actual_tax_expense, actual_net_income,
    budget_premium, budget_claims, budget_expenses, budget_profit, budget_net_income,
    forecast_premium, forecast_claims, forecast_expenses, forecast_profit, forecast_net_income
)
SELECT p.policy_id, p.customer_id, 1, 1, 1, 1,
       e.entity_id, 20261031, 1, 2026, 1, 'SYNTH-CLOSE-2026-10', 'SYNTHETIC_FIXTURE',
       123.45, 40.00, 20.00, 63.45, 123.45, 40.00, 7.00, 10.00, 60.45,
       123.45, 40.00, 20.00, 63.45, 60.45,
       123.45, 40.00, 20.00, 63.45, 60.45
FROM dim_policy p
CROSS JOIN dim_entity e
WHERE p.policy_number = 'SYNTH-CLOSE'
  AND e.entity_code = 'SYNTH-HEALTH-US';

COMMIT;
