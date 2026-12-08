#!/usr/bin/env python3
"""
Budget Load Job
Loads budget data into fact_budget matching docker/init-schema/02_facts.sql.
"""

import logging
import random
from datetime import datetime

try:
    from jobs.db_utils import (
        compute_budget_buildup,
        compute_pnl_components,
        dec2,
        get_current_fiscal_year,
        get_db_connection,
        load_enterprise_dim_maps,
    )
except ImportError:
    from scheduler.jobs.db_utils import (
        compute_budget_buildup,
        compute_pnl_components,
        dec2,
        get_current_fiscal_year,
        get_db_connection,
        load_enterprise_dim_maps,
    )

logger = logging.getLogger(__name__)


def run_budget_load(fiscal_year: int = None):
    """Load budget data for the specified (or current) fiscal year."""
    fy = fiscal_year or get_current_fiscal_year()
    batch_id = f"BUD_{fy}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    logger.info(f"Starting budget load for FY{fy} (batch={batch_id})...")

    conn = get_db_connection()
    conn.autocommit = False
    cur = conn.cursor()

    try:
        cur.execute("DELETE FROM fact_budget WHERE fiscal_year = %s", (fy,))
        dims = get_dimension_keys(cur, fy)
        records = generate_budget_data(dims, fy, batch_id)
        insert_budget_records(cur, records)
        conn.commit()
        logger.info(f"Budget load completed: {len(records)} records inserted for FY{fy}")
        return len(records)
    except Exception as e:
        conn.rollback()
        logger.error(f"Budget load failed: {e}")
        raise
    finally:
        cur.close()
        conn.close()


def get_dimension_keys(cur, fiscal_year: int):
    """Fetch dimension keys needed for fact_budget generation."""
    dims = {}

    cur.execute("""
        SELECT p.policy_id, p.customer_id, p.business_line_id, c.country_id,
               co.country_code, co.currency_code
        FROM dim_policy p
        JOIN dim_customer c ON p.customer_id = c.customer_id
        JOIN dim_country co ON c.country_id = co.country_id
        WHERE p.status = 'Active' AND p.is_active = TRUE AND c.is_active = TRUE
    """)
    dims["policies"] = cur.fetchall()

    cur.execute("SELECT bl_id, bl_name FROM dim_business_line WHERE is_active = TRUE")
    dims["business_lines"] = dict(cur.fetchall())

    cur.execute("SELECT country_id, country_code FROM dim_country WHERE is_active = TRUE")
    dims["countries"] = cur.fetchall()

    # Business-day grain across the fiscal year (supports day-by-day, monthly, quarterly, half-yearly, yearly)
    cur.execute("""
        SELECT
            date_id, month_number, fiscal_quarter, fiscal_month
        FROM dim_date
        WHERE fiscal_year = %s AND is_business_day = TRUE
        ORDER BY full_date
    """, (fiscal_year,))
    dims["time"] = cur.fetchall()

    cur.execute("SELECT channel_id, channel_code FROM dim_distribution_channel WHERE is_active = TRUE")
    dims["channels"] = cur.fetchall()

    cur.execute("SELECT product_id, business_line_id FROM dim_product WHERE is_active = TRUE")
    products_by_bl = {}
    for prod_id, bl_id in cur.fetchall():
        products_by_bl.setdefault(bl_id, []).append(prod_id)
    dims["products_by_bl"] = products_by_bl

    cur.execute("SELECT currency_code, currency_id FROM dim_currency WHERE is_active = TRUE")
    dims["currencies"] = dict(cur.fetchall())

    cur.execute("SELECT reinsurance_id FROM dim_reinsurance WHERE is_active = TRUE")
    dims["reinsurance"] = [r[0] for r in cur.fetchall()]

    dims["enterprise"] = load_enterprise_dim_maps(cur)
    return dims


def generate_budget_data(dims, fiscal_year: int, batch_id: str):
    """Generate budget records compliant with fact_budget CHECK constraints."""
    if not dims["policies"] or not dims["time"]:
        logger.warning(f"Missing active policies or dates for FY{fiscal_year}")
        return []

    bl_budget_base = {
        "Health": 150_000_000,
        "Motor & Fleet": 300_000_000,
        "Travel": 50_000_000,
    }
    country_weights = {
        "US": 0.40, "GB": 0.15, "DE": 0.12, "FR": 0.10,
        "NL": 0.08, "ES": 0.07, "IT": 0.05, "CH": 0.03,
    }
    channel_weights = {
        "DIR": 0.25, "BRK": 0.35, "AGT": 0.20, "BNC": 0.10, "DGT": 0.08, "AFN": 0.02,
    }
    monthly_factors = {
        1: 0.85, 2: 0.85, 3: 1.00, 4: 1.05, 5: 1.10, 6: 1.10,
        7: 1.05, 8: 1.00, 9: 0.95, 10: 1.15, 11: 1.10, 12: 1.20,
    }
    bl_loss_targets = {
        "Health": 0.66,
        "Motor & Fleet": 0.68,
        "Travel": 0.52,
    }

    growth_rate = 0.05
    records = []
    policies_by_bl = {}
    for p in dims["policies"]:
        policies_by_bl.setdefault(p[2], []).append(p)

    default_currency = next(iter(dims["currencies"].values()))

    # Group time days by fiscal_month so monthly budget distributes accurately across business days
    days_by_month = {}
    for date_id, month_num, fiscal_quarter, fiscal_month in dims["time"]:
        days_by_month.setdefault(fiscal_month, []).append((date_id, month_num, fiscal_quarter))

    for bl_id, bl_name in dims["business_lines"].items():
        bl_policies = policies_by_bl.get(bl_id) or dims["policies"]
        bl_products = dims["products_by_bl"].get(bl_id, [])
        if not bl_products:
            continue

        base_budget = bl_budget_base.get(bl_name, 100_000_000)
        adjusted_base = base_budget * ((1 + growth_rate) ** (fiscal_year - 2024))
        target_lr = bl_loss_targets.get(bl_name, 0.65)

        for country_id, country_code in dims["countries"]:
            country_policies = [p for p in bl_policies if p[3] == country_id] or bl_policies
            country_budget = adjusted_base * country_weights.get(country_code, 0.05)

            for channel_id, channel_code in dims["channels"]:
                channel_budget = country_budget * channel_weights.get(channel_code, 0.05)

                for _fm, month_days in days_by_month.items():
                    days_in_month = len(month_days)
                    for date_id, month_num, fiscal_quarter in month_days:
                        daily_budget = (channel_budget / 12.0 / days_in_month) * monthly_factors.get(month_num, 1.0)
                        daily_budget *= random.uniform(0.95, 1.05)

                        policy_id, customer_id, _, _, _, pol_curr = random.choice(country_policies)
                        product_id = random.choice(bl_products)
                        currency_id = dims["currencies"].get(pol_curr, default_currency)
                        reinsurance_id = random.choice(dims["reinsurance"]) if dims["reinsurance"] and random.random() < 0.8 else None

                        prem = dec2(max(daily_budget, 25.0))
                        claims = dec2(float(prem) * target_lr * random.uniform(0.95, 1.05))
                        expenses = dec2(float(prem) * 0.24 * random.uniform(0.95, 1.05))
                        profit = prem - claims - expenses  # Exact CHECK match
                        pnl = compute_pnl_components(prem, claims, expenses, reinsurance_id=reinsurance_id)
                        ent = dims.get("enterprise") or {}
                        seg_id, am_id = (ent.get("customer_meta") or {}).get(customer_id, (None, None))
                        buildup = compute_budget_buildup(prem)

                        records.append((
                            policy_id, customer_id, product_id, bl_id, country_id,
                            channel_id, date_id, currency_id, reinsurance_id,
                            prem, claims, expenses, profit,
                            pnl["ceded_premium"], pnl["net_premium"],
                            pnl["ceded_claims"], pnl["net_claims"],
                            pnl["investment_income"], pnl["tax_expense"], pnl["net_income"],
                            fiscal_year, fiscal_quarter, batch_id,
                            (ent.get("company_by_country") or {}).get(country_id, ent.get("default_company")),
                            am_id,
                            (ent.get("bu_by_bl") or {}).get(bl_id),
                            (ent.get("office_by_country") or {}).get(country_id, ent.get("default_office")),
                            (ent.get("entity_by_country") or {}).get(country_id, ent.get("default_entity")),
                            ent.get("default_rev_type"),
                            random.choice(ent["business_types"]) if ent.get("business_types") else None,
                            (ent.get("product_specialty") or {}).get(product_id),
                            ent.get("default_ps"),
                            ent.get("default_ms"),
                            seg_id,
                            random.choice(ent["loss_reasons"]) if ent.get("loss_reasons") else None,
                            ent.get("default_freq"),
                            (ent.get("alloc_by_date") or {}).get(date_id),
                            (ent.get("budget_ver_by_fy") or {}).get(fiscal_year, ent.get("default_budget_ver")),
                            ent.get("default_budget_ref"),
                            buildup["amount"], buildup["prior_year_one_off"], buildup["termination"], buildup["last_record"],
                            buildup["actual"], buildup["deferrals"], buildup["starting_budget"],
                            buildup["loss"], buildup["unit_transfer"], buildup["net_loss"],
                            buildup["timing"], buildup["fluctuation"], buildup["other_adjustments"], buildup["portfolio_one_off"],
                            buildup["new_business_one_off"], buildup["recurring_new_business"], buildup["new_business"],
                            buildup["total_portfolio"], buildup["total_budget"], buildup["monthly_adjustment"], buildup["monthly_budget_total"],
                        ))

    return records


def insert_budget_records(cur, records):
    """Batch insert budget records into fact_budget."""
    insert_sql = """
        INSERT INTO fact_budget (
            policy_key, customer_key, product_key, business_line_key, country_key,
            channel_key, time_key, currency_key, reinsurance_key,
            budget_premium, budget_claims, budget_expenses, budget_profit,
            budget_ceded_premium, budget_net_premium, budget_ceded_claims, budget_net_claims,
            budget_investment_income, budget_tax_expense, budget_net_income,
            fiscal_year, fiscal_quarter, batch_id,
            company_key, account_manager_key, business_unit_key, office_key, entity_key,
            revenue_type_key, business_type_key, specialty_key, product_specialty_key,
            market_specialty_key, segment_key, loss_reason_key, frequency_key,
            allocation_date_key, budget_version_key, budget_reference_key,
            amount, prior_year_one_off, termination, last_record,
            actual, deferrals, starting_budget,
            loss, unit_transfer, net_loss,
            timing, fluctuation, other_adjustments, portfolio_one_off,
            new_business_one_off, recurring_new_business, new_business,
            total_portfolio, total_budget, monthly_adjustment, monthly_budget_total
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    chunk_size = 1000
    for i in range(0, len(records), chunk_size):
        cur.executemany(insert_sql, records[i:i + chunk_size])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_budget_load()
