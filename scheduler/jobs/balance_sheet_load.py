#!/usr/bin/env python3
"""
Balance Sheet Load Job
Builds daily point-in-time insurance balance sheet snapshots in fact_balance_sheet
derived from fact_variance underwriting & claims activity.
Strictly enforces Total Assets = Total Liabilities + Shareholders' Equity.
"""

import logging
from datetime import datetime
from decimal import Decimal

try:
    from jobs.db_utils import dec2, get_current_fiscal_year, get_db_connection
except ImportError:
    from scheduler.jobs.db_utils import dec2, get_current_fiscal_year, get_db_connection

logger = logging.getLogger(__name__)


def build_balance_sheet_records(agg_rows, period_end_flags, latest_time_key: int, batch_id: str):
    """Build fact_balance_sheet tuples with exact accounting identities."""
    records = []
    # Track cumulative book value per (bl_key, country_key) across dates
    cum_state = {}

    for row in agg_rows:
        (
            bl_key, country_key, currency_key, time_key, fy, fq,
            a_prem, a_claims, a_exp, a_ceded_prem, a_ceded_claims, a_net_income,
            b_prem, b_claims, b_exp, b_net_income,
            f_prem, f_claims, f_exp, f_net_income,
        ) = row

        key = (bl_key, country_key, currency_key)
        if key not in cum_state:
            # Initial opening capital & reserves scaled to annualized insurance run-rate (~252 business days/yr)
            seed_prem = max(float(b_prem), 10_000.0)
            seed_claims = max(float(a_claims), 6_000.0)
            cum_state[key] = {
                "a_equity": dec2(seed_prem * 125.0),
                "b_equity": dec2(seed_prem * 125.0),
                "f_equity": dec2(seed_prem * 125.0),
                "a_claims_res": dec2(seed_claims * 185.0),
                "b_claims_res": dec2(seed_claims * 185.0),
                "f_claims_res": dec2(seed_claims * 185.0),
            }

        st = cum_state[key]

        # Actual Balance Sheet positions (retain 45% of daily net income after shareholder dividends)
        st["a_equity"] = max(dec2(1000.0), st["a_equity"] + dec2(float(a_net_income) * 0.45))
        st["b_equity"] = max(dec2(1000.0), st["b_equity"] + dec2(float(b_net_income) * 0.45))
        st["f_equity"] = max(dec2(1000.0), st["f_equity"] + dec2(float(f_net_income) * 0.45))

        # Claims reserves (~75% of annualized gross claims run-rate: steady state ~185x daily claims)
        st["a_claims_res"] = dec2(float(st["a_claims_res"]) * 0.992 + float(a_claims) * 1.48)
        st["b_claims_res"] = dec2(float(st["b_claims_res"]) * 0.992 + float(b_claims) * 1.48)
        st["f_claims_res"] = dec2(float(st["f_claims_res"]) * 0.992 + float(f_claims) * 1.48)

        claims_reserves = st["a_claims_res"]
        # Unearned premium reserves (~40% of annualized premium run-rate = ~100x daily premium)
        unearned_prem_reserves = dec2(float(a_prem) * 100.0)
        reinsurance_payables = dec2(float(a_ceded_prem) * 28.0)
        other_liabilities = dec2(float(a_exp) * 18.0)
        total_liabilities = (
            claims_reserves + unearned_prem_reserves + reinsurance_payables + other_liabilities
        )
        shareholders_equity = st["a_equity"]
        total_assets = total_liabilities + shareholders_equity

        # Asset allocation summing exactly to total_assets
        reinsurance_recoverables = dec2(float(a_ceded_claims) * 32.0)
        premiums_receivable = dec2(float(a_prem) * 26.0)
        deferred_acq_costs = dec2(float(a_exp) * 15.0)
        remaining_assets = total_assets - reinsurance_recoverables - premiums_receivable - deferred_acq_costs
        if remaining_assets < Decimal("0.00"):
            reinsurance_recoverables = dec2(0)
            premiums_receivable = dec2(0)
            deferred_acq_costs = dec2(0)
            remaining_assets = total_assets

        cash_and_equivalents = dec2(float(remaining_assets) * 0.18)
        investment_portfolio = remaining_assets - cash_and_equivalents

        # Solvency II style SCR (~20% of annualized net premium run-rate + 16% of claims reserves)
        # Produces an industry-realistic ~165%-205% baseline Solvency Coverage Ratio
        annualized_net_prem = max(0.0, (float(a_prem) - float(a_ceded_prem)) * 252.0)
        required_solvency_capital = dec2(annualized_net_prem * 0.20 + float(claims_reserves) * 0.16)

        # Budget & Forecast Balance Sheet Baselines
        b_upr = dec2(float(b_prem) * 100.0)
        b_other_liab = dec2(float(b_exp) * 24.0)
        b_total_liab = st["b_claims_res"] + b_upr + b_other_liab
        b_equity = st["b_equity"]
        b_total_assets = b_total_liab + b_equity

        f_upr = dec2(float(f_prem) * 100.0)
        f_other_liab = dec2(float(f_exp) * 24.0)
        f_total_liab = st["f_claims_res"] + f_upr + f_other_liab
        f_equity = st["f_equity"]
        f_total_assets = f_total_liab + f_equity

        flags = period_end_flags.get(time_key, {})
        records.append((
            bl_key,
            country_key,
            time_key,
            currency_key,
            cash_and_equivalents,
            investment_portfolio,
            premiums_receivable,
            reinsurance_recoverables,
            deferred_acq_costs,
            total_assets,
            claims_reserves,
            unearned_prem_reserves,
            reinsurance_payables,
            other_liabilities,
            total_liabilities,
            shareholders_equity,
            required_solvency_capital,
            b_total_assets,
            st["b_claims_res"],
            b_total_liab,
            b_equity,
            f_total_assets,
            st["f_claims_res"],
            f_total_liab,
            f_equity,
            bool(flags.get("is_month_end", False)),
            bool(flags.get("is_quarter_end", False)),
            bool(flags.get("is_half_year_end", False)),
            bool(flags.get("is_year_end", False)),
            time_key == latest_time_key,
            fy,
            fq,
            batch_id,
        ))

    return records


def run_balance_sheet_load(fiscal_year: int = None):
    """Build daily Balance Sheet snapshots for the specified (or current) fiscal year."""
    fy = fiscal_year or get_current_fiscal_year()
    batch_id = f"BS_{fy}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    logger.info(f"Starting balance sheet load for FY{fy} (batch={batch_id})...")

    conn = get_db_connection()
    conn.autocommit = False
    cur = conn.cursor()

    try:
        cur.execute("DELETE FROM fact_balance_sheet WHERE fiscal_year = %s", (fy,))

        cur.execute("""
            SELECT
                fv.business_line_key,
                fv.country_key,
                fv.currency_key,
                fv.time_key,
                fv.fiscal_year,
                fv.fiscal_quarter,
                SUM(fv.actual_premium),
                SUM(fv.actual_claims),
                SUM(fv.actual_expenses),
                SUM(fv.actual_ceded_premium),
                SUM(fv.actual_ceded_claims),
                SUM(fv.actual_net_income),
                SUM(fv.budget_premium),
                SUM(fv.budget_claims),
                SUM(fv.budget_expenses),
                SUM(fv.budget_net_income),
                SUM(fv.forecast_premium),
                SUM(fv.forecast_claims),
                SUM(fv.forecast_expenses),
                SUM(fv.forecast_net_income)
            FROM fact_variance fv
            WHERE fv.fiscal_year = %s
            GROUP BY
                fv.business_line_key, fv.country_key, fv.currency_key,
                fv.time_key, fv.fiscal_year, fv.fiscal_quarter
            ORDER BY fv.business_line_key, fv.country_key, fv.time_key
        """, (fy,))
        agg_rows = cur.fetchall()

        if not agg_rows:
            logger.warning(f"No fact_variance data found for FY{fy}; skipping balance sheet load")
            return 0

        # Compute period-end flags from available time_keys in this fiscal year
        cur.execute("""
            SELECT DISTINCT d.date_id, d.year_month, d.fiscal_year_quarter, d.fiscal_year_half, d.fiscal_year
            FROM fact_variance fv
            JOIN dim_date d ON fv.time_key = d.date_id
            WHERE fv.fiscal_year = %s
            ORDER BY d.date_id
        """, (fy,))
        date_rows = cur.fetchall()

        max_month, max_quarter, max_half, max_year = {}, {}, {}, {}
        for date_id, ym, fyq, fyh, f_yr in date_rows:
            max_month[ym] = max(max_month.get(ym, 0), date_id)
            max_quarter[fyq] = max(max_quarter.get(fyq, 0), date_id)
            max_half[fyh] = max(max_half.get(fyh, 0), date_id)
            max_year[f_yr] = max(max_year.get(f_yr, 0), date_id)

        period_end_flags = {}
        for date_id, ym, fyq, fyh, f_yr in date_rows:
            period_end_flags[date_id] = {
                "is_month_end": date_id == max_month.get(ym),
                "is_quarter_end": date_id == max_quarter.get(fyq),
                "is_half_year_end": date_id == max_half.get(fyh),
                "is_year_end": date_id == max_year.get(f_yr),
            }

        latest_time_key = max(r[0] for r in date_rows)
        records = build_balance_sheet_records(agg_rows, period_end_flags, latest_time_key, batch_id)

        insert_sql = """
            INSERT INTO fact_balance_sheet (
                business_line_key, country_key, time_key, currency_key,
                cash_and_equivalents, investment_portfolio, premiums_receivable,
                reinsurance_recoverables, deferred_acquisition_costs, total_assets,
                claims_reserves, unearned_premium_reserves, reinsurance_payables,
                other_liabilities, total_liabilities,
                shareholders_equity, required_solvency_capital,
                budget_total_assets, budget_claims_reserves, budget_total_liabilities, budget_equity,
                forecast_total_assets, forecast_claims_reserves, forecast_total_liabilities, forecast_equity,
                is_month_end, is_quarter_end, is_half_year_end, is_year_end, is_latest_snapshot,
                fiscal_year, fiscal_quarter, batch_id
            ) VALUES (
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s
            )
        """
        chunk_size = 1000
        for i in range(0, len(records), chunk_size):
            cur.executemany(insert_sql, records[i:i + chunk_size])

        # Ensure only the global maximum time_key across all fiscal years is marked latest
        cur.execute("""
            UPDATE fact_balance_sheet
            SET is_latest_snapshot = (time_key = (SELECT MAX(time_key) FROM fact_balance_sheet))
        """)

        conn.commit()
        logger.info(f"Balance sheet load completed: {len(records)} snapshots inserted for FY{fy}")
        return len(records)

    except Exception as e:
        conn.rollback()
        logger.error(f"Balance sheet load failed: {e}")
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_balance_sheet_load()
