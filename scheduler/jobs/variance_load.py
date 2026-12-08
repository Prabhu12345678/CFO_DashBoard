#!/usr/bin/env python3
"""
Variance Load Job
Calculates actuals and variances against budget and forecast into fact_variance.
"""

import logging
import random
from datetime import datetime

try:
    from jobs.db_utils import (
        compute_pnl_components,
        compute_revenue_components,
        dec2,
        get_current_fiscal_year,
        get_db_connection,
        load_enterprise_dim_maps,
        pct_round4,
    )
except ImportError:
    from scheduler.jobs.db_utils import (
        compute_pnl_components,
        compute_revenue_components,
        dec2,
        get_current_fiscal_year,
        get_db_connection,
        load_enterprise_dim_maps,
        pct_round4,
    )

logger = logging.getLogger(__name__)


def run_variance_load(fiscal_year: int = None):
    """Calculate and load variance data for the specified (or current) fiscal year."""
    fy = fiscal_year or get_current_fiscal_year()
    batch_id = f"VAR_{fy}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    logger.info(f"Starting variance load for FY{fy} (batch={batch_id})...")

    conn = get_db_connection()
    conn.autocommit = False
    cur = conn.cursor()

    try:
        cur.execute("DELETE FROM fact_variance WHERE fiscal_year = %s", (fy,))

        cur.execute("""
            SELECT
                fb.policy_key, fb.customer_key, fb.product_key, fb.business_line_key,
                fb.country_key, fb.channel_key, fb.time_key, fb.currency_key,
                fb.reinsurance_key,
                fb.budget_premium, fb.budget_claims, fb.budget_expenses, fb.budget_profit,
                fb.budget_ceded_premium, fb.budget_net_premium, fb.budget_ceded_claims, fb.budget_net_claims,
                fb.budget_investment_income, fb.budget_tax_expense, fb.budget_net_income,
                ff.forecast_premium, ff.forecast_claims, ff.forecast_expenses, ff.forecast_profit,
                ff.forecast_ceded_premium, ff.forecast_net_premium, ff.forecast_ceded_claims, ff.forecast_net_claims,
                ff.forecast_investment_income, ff.forecast_tax_expense, ff.forecast_net_income,
                fb.fiscal_year, fb.fiscal_quarter,
                fb.company_key, fb.account_manager_key, fb.business_unit_key, fb.office_key, fb.entity_key,
                fb.revenue_type_key, fb.business_type_key, fb.specialty_key, fb.product_specialty_key,
                fb.market_specialty_key, fb.segment_key, fb.frequency_key
            FROM fact_budget fb
            JOIN fact_forecast ff ON
                fb.policy_key = ff.policy_key AND
                fb.customer_key = ff.customer_key AND
                fb.product_key = ff.product_key AND
                fb.business_line_key = ff.business_line_key AND
                fb.country_key = ff.country_key AND
                fb.channel_key = ff.channel_key AND
                fb.time_key = ff.time_key AND
                fb.fiscal_year = ff.fiscal_year AND
                fb.fiscal_quarter = ff.fiscal_quarter
            WHERE fb.fiscal_year = %s
        """, (fy,))
        bf_records = cur.fetchall()

        if not bf_records:
            logger.warning(f"No budget/forecast data found for FY{fy}")
            return 0

        cur.execute("SELECT bl_id, bl_name FROM dim_business_line")
        bl_map = dict(cur.fetchall())
        ent = load_enterprise_dim_maps(cur)

        records = generate_variance_data(bf_records, bl_map, batch_id, ent=ent)
        insert_variance_records(cur, records)
        conn.commit()
        logger.info(f"Variance load completed: {len(records)} records inserted for FY{fy}")
        return len(records)

    except Exception as e:
        conn.rollback()
        logger.error(f"Variance load failed: {e}")
        raise
    finally:
        cur.close()
        conn.close()


def generate_variance_data(bf_records, bl_map, batch_id: str, ent=None):
    """Generate actuals and variances compliant with all fact_variance CHECK constraints."""
    ent = ent or {}
    bl_actual_variance = {
        "Health": {"mean": 0.025, "std": 0.08},
        "Motor & Fleet": {"mean": -0.035, "std": 0.12},
        "Travel": {"mean": 0.045, "std": 0.18},
    }

    records = []
    for idx, record in enumerate(bf_records):
        if len(record) >= 45:
            (
                policy_key, customer_key, product_key, bl_key, country_key,
                channel_key, time_key, currency_key, reinsurance_key,
                b_prem_raw, b_claims_raw, b_exp_raw, b_prof_raw,
                b_cp_raw, b_np_raw, b_cc_raw, b_nc_raw, b_inv_raw, b_tax_raw, b_ni_raw,
                f_prem_raw, f_claims_raw, f_exp_raw, f_prof_raw,
                f_cp_raw, f_np_raw, f_cc_raw, f_nc_raw, f_inv_raw, f_tax_raw, f_ni_raw,
                fy, fq,
                company_key, am_key, bu_key, office_key, entity_key,
                rev_type_key, bus_type_key, spec_key, ps_key, ms_key, seg_key, freq_key,
            ) = record
        else:
            (
                policy_key, customer_key, product_key, bl_key, country_key,
                channel_key, time_key, currency_key, reinsurance_key,
                b_prem_raw, b_claims_raw, b_exp_raw, b_prof_raw,
                b_cp_raw, b_np_raw, b_cc_raw, b_nc_raw, b_inv_raw, b_tax_raw, b_ni_raw,
                f_prem_raw, f_claims_raw, f_exp_raw, f_prof_raw,
                f_cp_raw, f_np_raw, f_cc_raw, f_nc_raw, f_inv_raw, f_tax_raw, f_ni_raw,
                fy, fq,
            ) = record
            company_key = am_key = bu_key = office_key = entity_key = None
            rev_type_key = bus_type_key = spec_key = ps_key = ms_key = seg_key = freq_key = None

        b_prem = dec2(b_prem_raw)
        b_claims = dec2(b_claims_raw)
        b_exp = dec2(b_exp_raw)
        b_prof = b_prem - b_claims - b_exp
        b_cp = dec2(b_cp_raw)
        b_np = b_prem - b_cp
        b_cc = dec2(b_cc_raw)
        b_nc = b_claims - b_cc
        b_inv = dec2(b_inv_raw)
        b_tax = dec2(b_tax_raw)
        b_ni = b_np - b_nc - b_exp + b_inv - b_tax

        f_prem = dec2(f_prem_raw)
        f_claims = dec2(f_claims_raw)
        f_exp = dec2(f_exp_raw)
        f_prof = f_prem - f_claims - f_exp
        f_cp = dec2(f_cp_raw)
        f_np = f_prem - f_cp
        f_cc = dec2(f_cc_raw)
        f_nc = f_claims - f_cc
        f_inv = dec2(f_inv_raw)
        f_tax = dec2(f_tax_raw)
        f_ni = f_np - f_nc - f_exp + f_inv - f_tax

        bl_name = bl_map.get(bl_key, "Health")
        params = bl_actual_variance.get(bl_name, {"mean": 0.0, "std": 0.10})
        var_pct = random.normalvariate(params["mean"], params["std"])

        a_prem = dec2(max(float(b_prem) * (1.0 + var_pct), 0.0))
        actual_lr = max(0.30, min(0.95, random.normalvariate(0.67, 0.08)))
        actual_er = max(0.15, min(0.40, random.normalvariate(0.25, 0.04)))
        a_claims = dec2(float(a_prem) * actual_lr)
        a_exp = dec2(float(a_prem) * actual_er)
        a_prof = a_prem - a_claims - a_exp
        a_pnl = compute_pnl_components(a_prem, a_claims, a_exp, reinsurance_id=reinsurance_key)

        # Budget Variances
        bv_prem = a_prem - b_prem
        bv_claims = a_claims - b_claims
        bv_exp = a_exp - b_exp
        bv_prof = a_prof - b_prof
        bv_ni = a_pnl["net_income"] - b_ni

        bv_prem_pct = pct_round4(bv_prem, b_prem)
        bv_claims_pct = pct_round4(bv_claims, b_claims)
        bv_exp_pct = pct_round4(bv_exp, b_exp)
        bv_prof_pct = pct_round4(bv_prof, b_prof)

        # Forecast Variances
        fv_prem = a_prem - f_prem
        fv_claims = a_claims - f_claims
        fv_exp = a_exp - f_exp
        fv_prof = a_prof - f_prof
        fv_ni = a_pnl["net_income"] - f_ni

        fv_prem_pct = pct_round4(fv_prem, f_prem)
        fv_claims_pct = pct_round4(fv_claims, f_claims)
        fv_exp_pct = pct_round4(fv_exp, f_exp)
        fv_prof_pct = pct_round4(fv_prof, f_prof)

        # Variance Bridge (must sum exactly to bv_prem)
        bv_f = float(bv_prem)
        price_var = dec2(bv_f * random.uniform(0.30, 0.50))
        volume_var = dec2(bv_f * random.uniform(0.20, 0.40))
        mix_var = dec2(bv_f * random.uniform(0.10, 0.20))
        fx_var = dec2(bv_f * random.uniform(0.05, 0.15))
        other_var = bv_prem - price_var - volume_var - mix_var - fx_var
        prior_year = dec2(float(a_prem) * 0.94)
        py_var = a_prem - prior_year
        pct_py = pct_round4(a_prem, prior_year)
        rev = compute_revenue_components(a_prem, a_pnl["ceded_premium"])
        adj_list = ent.get("adjustments") or []
        adj_id = adj_list[idx % len(adj_list)] if adj_list else None
        settled_map = ent.get("settled_by_name") or {}
        settled_id = settled_map.get("Unsettled") if idx % 5 == 0 else settled_map.get("Settled")
        ac_map = ent.get("active_close_by_flag") or {}
        active_close_id = ac_map.get(fy >= 2025)

        records.append((
            policy_key, customer_key, product_key, bl_key, country_key,
            channel_key, time_key, currency_key, reinsurance_key,
            a_prem, a_claims, a_exp, a_prof,
            a_pnl["ceded_premium"], a_pnl["net_premium"],
            a_pnl["ceded_claims"], a_pnl["net_claims"],
            a_pnl["investment_income"], a_pnl["tax_expense"], a_pnl["net_income"],
            b_prem, b_claims, b_exp, b_prof,
            b_cp, b_np, b_cc, b_nc, b_inv, b_tax, b_ni,
            f_prem, f_claims, f_exp, f_prof,
            f_cp, f_np, f_cc, f_nc, f_inv, f_tax, f_ni,
            bv_prem, bv_claims, bv_exp, bv_prof, bv_ni,
            bv_prem_pct, bv_claims_pct, bv_exp_pct, bv_prof_pct,
            fv_prem, fv_claims, fv_exp, fv_prof, fv_ni,
            fv_prem_pct, fv_claims_pct, fv_exp_pct, fv_prof_pct,
            price_var, volume_var, mix_var, fx_var, other_var,
            fy, fq, batch_id,
            company_key, am_key, bu_key, office_key, entity_key,
            rev_type_key, bus_type_key, spec_key, ps_key, ms_key, seg_key, freq_key,
            (ent.get("close_period_by_yq") or {}).get((fy, fq)),
            adj_id, ent.get("default_variance_ref"), settled_id, active_close_id,
            a_prem, 1 + (idx % 5), dec2(float(a_prem) * 0.92), a_prem,
            a_prem, prior_year, b_prem, b_prem, f_prem, f_prem,
            rev["invoiced"], rev["provisions"], rev["issued"], rev["period_revenue"],
            rev["ad_hoc"], rev["cessions"], rev["received"], rev["ceded"],
            rev["deferrals"], rev["allocation"], rev["outstanding"], rev["provision_reversal"],
            rev["net_cancellation"], py_var, bv_prem, fv_prem, py_var, pct_py,
        ))

    return records


def insert_variance_records(cur, records):
    """Batch insert variance records into fact_variance."""
    insert_sql = """
        INSERT INTO fact_variance (
            policy_key, customer_key, product_key, business_line_key, country_key,
            channel_key, time_key, currency_key, reinsurance_key,
            actual_premium, actual_claims, actual_expenses, actual_profit,
            actual_ceded_premium, actual_net_premium, actual_ceded_claims, actual_net_claims,
            actual_investment_income, actual_tax_expense, actual_net_income,
            budget_premium, budget_claims, budget_expenses, budget_profit,
            budget_ceded_premium, budget_net_premium, budget_ceded_claims, budget_net_claims,
            budget_investment_income, budget_tax_expense, budget_net_income,
            forecast_premium, forecast_claims, forecast_expenses, forecast_profit,
            forecast_ceded_premium, forecast_net_premium, forecast_ceded_claims, forecast_net_claims,
            forecast_investment_income, forecast_tax_expense, forecast_net_income,
            budget_var_premium, budget_var_claims, budget_var_expenses, budget_var_profit, budget_var_net_income,
            budget_var_premium_pct, budget_var_claims_pct, budget_var_expenses_pct, budget_var_profit_pct,
            forecast_var_premium, forecast_var_claims, forecast_var_expenses, forecast_var_profit, forecast_var_net_income,
            forecast_var_premium_pct, forecast_var_claims_pct, forecast_var_expenses_pct, forecast_var_profit_pct,
            price_variance, volume_variance, mix_variance, fx_variance, other_variance,
            fiscal_year, fiscal_quarter, batch_id,
            company_key, account_manager_key, business_unit_key, office_key, entity_key,
            revenue_type_key, business_type_key, specialty_key, product_specialty_key,
            market_specialty_key, segment_key, frequency_key,
            close_period_key, adjustment_key, variance_reference_key, settled_key, active_close_key,
            amount, transactions, last_receipt, last_record,
            actual, prior_year, budget, total_budget, forecast, total_forecast,
            invoiced, provisions, issued, period_revenue, ad_hoc, cessions,
            received, ceded, deferrals, allocation, outstanding, provision_reversal,
            net_cancellation, prior_year_variance, actual_vs_budget, actual_vs_forecast,
            actual_vs_prior_year, pct_real_vs_prior_year
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
    """
    chunk_size = 1000
    for i in range(0, len(records), chunk_size):
        cur.executemany(insert_sql, records[i:i + chunk_size])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_variance_load()
