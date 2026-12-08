#!/usr/bin/env python3
"""
Shared database and calculation utilities for CFO Dashboard scheduler jobs.
Ensures all inserts comply with PostgreSQL star-schema tables and CHECK constraints.
"""

import os
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

try:
    import psycopg2
except ImportError:  # pragma: no cover - allows importing pure calculation helpers without DB driver
    psycopg2 = None

TWO_PLACES = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")


def get_db_connection():
    """Create a PostgreSQL connection using environment variables."""
    if psycopg2 is None:
        raise ImportError("psycopg2 is required to connect to PostgreSQL")
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "postgres"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "cfo_dashboard"),
        user=os.getenv("POSTGRES_USER", "cfo_user"),
        password=os.getenv("POSTGRES_PASSWORD", "cfo_password"),
    )


def get_current_fiscal_year(ref_date: date = None) -> int:
    """Return fiscal year matching dim_date (Oct-Dec belong to current calendar year)."""
    d = ref_date or date.today()
    return d.year if d.month >= 10 else d.year - 1


def dec2(value) -> Decimal:
    """Round a numeric value to 2 decimal places as Decimal."""
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def pct_round4(numerator: Decimal, denominator: Decimal) -> Decimal:
    """Compute ROUND((numerator / denominator) * 100, 4) matching PostgreSQL CHECK constraints."""
    if denominator == 0:
        return Decimal("0.0000")
    return ((numerator / denominator) * Decimal("100")).quantize(
        FOUR_PLACES, rounding=ROUND_HALF_UP
    )


def compute_pnl_components(
    gross_premium: Decimal,
    gross_claims: Decimal,
    expenses: Decimal,
    reinsurance_id=None,
    cession_rate: float = 0.18,
    investment_yield_rate: float = 0.045,
    tax_rate: float = 0.21,
) -> dict:
    """Compute full P&L components (net premium, net claims, investment income, tax, net income)
    satisfying exact PostgreSQL CHECK constraints."""
    effective_cession = Decimal(str(cession_rate if reinsurance_id else 0.0))
    ceded_premium = (gross_premium * effective_cession).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    net_premium = gross_premium - ceded_premium

    ceded_claims = (gross_claims * effective_cession).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    net_claims = gross_claims - ceded_claims

    # Investment income earned on float (~1.35x net premium invested at yield rate)
    investment_income = (net_premium * Decimal("1.35") * Decimal(str(investment_yield_rate))).quantize(
        TWO_PLACES, rounding=ROUND_HALF_UP
    )
    pre_tax_income = net_premium - net_claims - expenses + investment_income
    tax_expense = (
        (pre_tax_income * Decimal(str(tax_rate))).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        if pre_tax_income > 0
        else Decimal("0.00")
    )
    net_income = pre_tax_income - tax_expense

    return {
        "ceded_premium": ceded_premium,
        "net_premium": net_premium,
        "ceded_claims": ceded_claims,
        "net_claims": net_claims,
        "investment_income": investment_income,
        "tax_expense": tax_expense,
        "net_income": net_income,
    }


def compute_budget_buildup(budget_premium: Decimal) -> dict:
    """Compute reconciled enterprise budget build-up components for fact_budget."""
    actual_base = dec2(budget_premium * Decimal("0.90"))
    deferrals = dec2(budget_premium * Decimal("0.04"))
    starting_budget = actual_base + deferrals
    prior_year_one_off = dec2(budget_premium * Decimal("0.01"))
    termination = dec2(budget_premium * Decimal("0.02"))
    loss = dec2(budget_premium * Decimal("0.03"))
    unit_transfer = dec2(budget_premium * Decimal("0.01"))
    net_loss = loss - unit_transfer
    timing = dec2(budget_premium * Decimal("0.01"))
    fluctuation = dec2(budget_premium * Decimal("0.005"))
    other_adjustments = dec2(budget_premium * Decimal("0.005"))
    portfolio_one_off = dec2(budget_premium * Decimal("0.01"))
    new_business_one_off = dec2(budget_premium * Decimal("0.015"))
    recurring_new_business = dec2(budget_premium * Decimal("0.025"))
    new_business = new_business_one_off + recurring_new_business
    monthly_adjustment = dec2(budget_premium * Decimal("0.03"))
    total_portfolio = budget_premium - monthly_adjustment
    monthly_budget_total = dec2(budget_premium / Decimal("12"))
    return {
        "amount": budget_premium,
        "prior_year_one_off": prior_year_one_off,
        "termination": termination,
        "last_record": budget_premium,
        "actual": actual_base,
        "deferrals": deferrals,
        "starting_budget": starting_budget,
        "loss": loss,
        "unit_transfer": unit_transfer,
        "net_loss": net_loss,
        "timing": timing,
        "fluctuation": fluctuation,
        "other_adjustments": other_adjustments,
        "portfolio_one_off": portfolio_one_off,
        "new_business_one_off": new_business_one_off,
        "recurring_new_business": recurring_new_business,
        "new_business": new_business,
        "total_portfolio": total_portfolio,
        "total_budget": budget_premium,
        "monthly_adjustment": monthly_adjustment,
        "monthly_budget_total": monthly_budget_total,
    }


def compute_revenue_components(actual_premium: Decimal, ceded_premium: Decimal) -> dict:
    """Compute the 13 reconciled revenue recognition components for fact_variance."""
    invoiced = dec2(actual_premium * Decimal("0.55"))
    issued = dec2(actual_premium * Decimal("0.25"))
    period_revenue = dec2(actual_premium * Decimal("0.12"))
    received = dec2(actual_premium * Decimal("0.15"))
    provisions = dec2(actual_premium * Decimal("0.05"))
    ad_hoc = dec2(actual_premium * Decimal("0.02"))
    deferrals = dec2(actual_premium * Decimal("0.03"))
    allocation = dec2(actual_premium * Decimal("0.02"))
    outstanding = dec2(actual_premium * Decimal("0.04"))
    provision_reversal = dec2(actual_premium * Decimal("0.01"))
    net_cancellation = dec2(actual_premium * Decimal("-0.02"))
    cessions = dec2(ceded_premium * Decimal("0.50"))
    ceded = actual_premium - (
        invoiced + issued + period_revenue + received + provisions + ad_hoc
        + deferrals + allocation + outstanding + provision_reversal + net_cancellation - cessions
    )
    return {
        "invoiced": invoiced,
        "provisions": provisions,
        "issued": issued,
        "period_revenue": period_revenue,
        "ad_hoc": ad_hoc,
        "cessions": cessions,
        "received": received,
        "ceded": ceded,
        "deferrals": deferrals,
        "allocation": allocation,
        "outstanding": outstanding,
        "provision_reversal": provision_reversal,
        "net_cancellation": net_cancellation,
    }


def load_enterprise_dim_maps(cur) -> dict:
    """Load optional enterprise dimension lookup tables safely (if migrated)."""
    maps = {}
    cur.execute("SELECT to_regclass('public.dim_company')")
    if not cur.fetchone()[0]:
        return maps

    cur.execute("SELECT country_id, MIN(company_id) FROM dim_company GROUP BY country_id")
    maps["company_by_country"] = dict(cur.fetchall())
    cur.execute("SELECT MIN(company_id) FROM dim_company")
    maps["default_company"] = cur.fetchone()[0]

    cur.execute("SELECT country_id, MIN(office_id) FROM dim_office GROUP BY country_id")
    maps["office_by_country"] = dict(cur.fetchall())
    cur.execute("SELECT MIN(office_id) FROM dim_office")
    maps["default_office"] = cur.fetchone()[0]

    cur.execute("SELECT country_id, MIN(entity_id) FROM dim_entity GROUP BY country_id")
    maps["entity_by_country"] = dict(cur.fetchall())
    cur.execute("SELECT MIN(entity_id) FROM dim_entity")
    maps["default_entity"] = cur.fetchone()[0]

    cur.execute("SELECT business_line_id, MIN(bu_id) FROM dim_business_unit GROUP BY business_line_id")
    maps["bu_by_bl"] = dict(cur.fetchall())

    cur.execute("SELECT customer_id, segment_id, account_manager_id FROM dim_customer")
    maps["customer_meta"] = {r[0]: (r[1], r[2]) for r in cur.fetchall()}

    cur.execute("SELECT product_id, specialty_id FROM dim_product")
    maps["product_specialty"] = dict(cur.fetchall())

    cur.execute("SELECT MIN(ps_id) FROM dim_product_specialty")
    maps["default_ps"] = cur.fetchone()[0]
    cur.execute("SELECT MIN(ms_id) FROM dim_market_specialty")
    maps["default_ms"] = cur.fetchone()[0]
    cur.execute("SELECT MIN(revenue_type_id) FROM dim_revenue_type WHERE revenue_type_code = 'GWP'")
    maps["default_rev_type"] = cur.fetchone()[0]
    cur.execute("SELECT business_type_id FROM dim_business_type ORDER BY business_type_id")
    maps["business_types"] = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT loss_reason_id FROM dim_loss_reason ORDER BY loss_reason_id")
    maps["loss_reasons"] = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT MIN(frequency_id) FROM dim_frequency WHERE frequency_code = 'MTH'")
    maps["default_freq"] = cur.fetchone()[0]
    cur.execute("SELECT date_id, MIN(alloc_date_id) FROM dim_allocation_date GROUP BY date_id")
    maps["alloc_by_date"] = dict(cur.fetchall())
    cur.execute("SELECT MIN(ref_id) FROM dim_budget_reference WHERE ref_code = 'BASE'")
    maps["default_budget_ref"] = cur.fetchone()[0]
    cur.execute("SELECT MIN(ref_id) FROM dim_forecast_reference WHERE ref_code = 'BASE'")
    maps["default_forecast_ref"] = cur.fetchone()[0]
    cur.execute("SELECT MIN(ref_id) FROM dim_variance_reference WHERE ref_code = 'ACT'")
    maps["default_variance_ref"] = cur.fetchone()[0]
    cur.execute("SELECT fiscal_year, MAX(version_id) FROM dim_budget_version GROUP BY fiscal_year")
    maps["budget_ver_by_fy"] = dict(cur.fetchall())
    cur.execute("SELECT MIN(version_id) FROM dim_budget_version")
    maps["default_budget_ver"] = cur.fetchone()[0]
    cur.execute("SELECT fiscal_year, MAX(version_id) FROM dim_forecast_version GROUP BY fiscal_year")
    maps["forecast_ver_by_fy"] = dict(cur.fetchall())
    cur.execute("SELECT MIN(version_id) FROM dim_forecast_version")
    maps["default_forecast_ver"] = cur.fetchone()[0]
    cur.execute("SELECT year_number, quarter_number, period_id FROM dim_close_period WHERE period_type = 'Quarterly'")
    maps["close_period_by_yq"] = {(r[0], r[1]): r[2] for r in cur.fetchall()}
    cur.execute("SELECT adjustment_id FROM dim_adjustment ORDER BY adjustment_id")
    maps["adjustments"] = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT settled_name, settled_id FROM dim_settled")
    maps["settled_by_name"] = dict(cur.fetchall())
    cur.execute("SELECT active_close_flag, active_close_id FROM dim_active_close")
    maps["active_close_by_flag"] = dict(cur.fetchall())
    return maps
