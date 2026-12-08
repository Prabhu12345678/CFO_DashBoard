#!/usr/bin/env python3
"""
Forecast Load Job
Loads forecast data into fact_forecast referencing fact_budget.
"""

import logging
import random
from datetime import datetime

try:
    from jobs.db_utils import compute_pnl_components, dec2, get_current_fiscal_year, get_db_connection, load_enterprise_dim_maps
except ImportError:
    from scheduler.jobs.db_utils import compute_pnl_components, dec2, get_current_fiscal_year, get_db_connection, load_enterprise_dim_maps

logger = logging.getLogger(__name__)


def run_forecast_load(fiscal_year: int = None, forecast_version: str = "F01"):
    """Load forecast data referencing budget for the given fiscal year."""
    fy = fiscal_year or get_current_fiscal_year()
    batch_id = f"FCST_{fy}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    logger.info(f"Starting forecast load for FY{fy} (batch={batch_id})...")

    conn = get_db_connection()
    conn.autocommit = False
    cur = conn.cursor()

    try:
        cur.execute("DELETE FROM fact_forecast WHERE fiscal_year = %s", (fy,))

        cur.execute("""
            SELECT
                fb.policy_key, fb.customer_key, fb.product_key, fb.business_line_key,
                fb.country_key, fb.channel_key, fb.time_key, fb.currency_key,
                fb.reinsurance_key, fb.budget_premium, fb.budget_claims, fb.budget_expenses,
                fb.budget_profit, fb.fiscal_year, fb.fiscal_quarter,
                fb.company_key, fb.account_manager_key, fb.business_unit_key, fb.office_key, fb.entity_key,
                fb.revenue_type_key, fb.business_type_key, fb.specialty_key, fb.product_specialty_key,
                fb.market_specialty_key, fb.segment_key, fb.frequency_key, fb.allocation_date_key
            FROM fact_budget fb
            WHERE fb.fiscal_year = %s
        """, (fy,))
        budget_records = cur.fetchall()

        if not budget_records:
            logger.warning(f"No budget data found for FY{fy}")
            return 0

        cur.execute("SELECT bl_id, bl_name FROM dim_business_line")
        bl_map = dict(cur.fetchall())
        ent = load_enterprise_dim_maps(cur)

        records = generate_forecast_data(budget_records, bl_map, forecast_version, batch_id, ent=ent)
        insert_forecast_records(cur, records)
        conn.commit()
        logger.info(f"Forecast load completed: {len(records)} records inserted for FY{fy}")
        return len(records)

    except Exception as e:
        conn.rollback()
        logger.error(f"Forecast load failed: {e}")
        raise
    finally:
        cur.close()
        conn.close()


def generate_forecast_data(budget_records, bl_map, forecast_version: str, batch_id: str, ent=None):
    """Generate forecast records compliant with fact_forecast CHECK constraints."""
    ent = ent or {}
    bl_accuracy = {
        "Health": 0.95,
        "Motor & Fleet": 0.88,
        "Travel": 0.80,
    }

    records = []
    for record in budget_records:
        if len(record) >= 28:
            (
                policy_key, customer_key, product_key, bl_key, country_key,
                channel_key, time_key, currency_key, reinsurance_key,
                budget_premium, budget_claims, budget_expenses, budget_profit,
                fy, fq,
                company_key, am_key, bu_key, office_key, entity_key,
                rev_type_key, bus_type_key, spec_key, ps_key,
                ms_key, seg_key, freq_key, alloc_key,
            ) = record
        else:
            (
                policy_key, customer_key, product_key, bl_key, country_key,
                channel_key, time_key, currency_key, reinsurance_key,
                budget_premium, budget_claims, budget_expenses, budget_profit,
                fy, fq,
            ) = record
            company_key = am_key = bu_key = office_key = entity_key = None
            rev_type_key = bus_type_key = spec_key = ps_key = ms_key = seg_key = freq_key = alloc_key = None

        bl_name = bl_map.get(bl_key, "Health")
        accuracy = bl_accuracy.get(bl_name, 0.90)
        variance_std = 1.0 - accuracy

        b_prem = float(budget_premium)
        f_prem = b_prem * random.normalvariate(1.0, variance_std)
        f_prem = max(b_prem * 0.5, min(b_prem * 1.5, f_prem))

        claims_ratio = max(0.40, min(0.85, random.normalvariate(0.65, 0.05)))
        expense_ratio = max(0.15, min(0.35, random.normalvariate(0.25, 0.03)))

        prem = dec2(f_prem)
        claims = dec2(float(prem) * claims_ratio)
        expenses = dec2(float(prem) * expense_ratio)
        profit = prem - claims - expenses  # Exact CHECK match
        pnl = compute_pnl_components(prem, claims, expenses, reinsurance_id=reinsurance_key)
        b_prem_dec = dec2(budget_premium)

        records.append((
            policy_key, customer_key, product_key, bl_key, country_key,
            channel_key, time_key, currency_key, reinsurance_key,
            prem, claims, expenses, profit,
            pnl["ceded_premium"], pnl["net_premium"],
            pnl["ceded_claims"], pnl["net_claims"],
            pnl["investment_income"], pnl["tax_expense"], pnl["net_income"],
            fy, fq, forecast_version, batch_id,
            company_key, am_key, bu_key, office_key, entity_key,
            rev_type_key, bus_type_key, spec_key, ps_key,
            ms_key, seg_key, freq_key, alloc_key,
            (ent.get("forecast_ver_by_fy") or {}).get(fy, ent.get("default_forecast_ver")),
            ent.get("default_forecast_ref"),
            prem, prem, prem, b_prem_dec, prem - b_prem_dec,
        ))

    return records


def insert_forecast_records(cur, records):
    """Batch insert forecast records into fact_forecast."""
    insert_sql = """
        INSERT INTO fact_forecast (
            policy_key, customer_key, product_key, business_line_key, country_key,
            channel_key, time_key, currency_key, reinsurance_key,
            forecast_premium, forecast_claims, forecast_expenses, forecast_profit,
            forecast_ceded_premium, forecast_net_premium, forecast_ceded_claims, forecast_net_claims,
            forecast_investment_income, forecast_tax_expense, forecast_net_income,
            fiscal_year, fiscal_quarter, forecast_version, batch_id,
            company_key, account_manager_key, business_unit_key, office_key, entity_key,
            revenue_type_key, business_type_key, specialty_key, product_specialty_key,
            market_specialty_key, segment_key, frequency_key, allocation_date_key,
            forecast_version_key, forecast_reference_key,
            amount, last_record, forecast, total_budget, budget_variance
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s)
    """
    chunk_size = 1000
    for i in range(0, len(records), chunk_size):
        cur.executemany(insert_sql, records[i:i + chunk_size])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_forecast_load()
