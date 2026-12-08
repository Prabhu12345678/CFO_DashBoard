#!/usr/bin/env python3
"""
Initial Data Generation Script
Seeds customers/policies if missing and populates fact_budget, fact_forecast,
and fact_variance for the last 2 fiscal years plus the current fiscal year.
"""

import logging

try:
    from jobs.balance_sheet_load import run_balance_sheet_load
    from jobs.budget_load import run_budget_load
    from jobs.db_utils import get_current_fiscal_year, get_db_connection
    from jobs.dim_updates import run_dim_updates
    from jobs.forecast_load import run_forecast_load
    from jobs.variance_load import run_variance_load
except ImportError:
    from scheduler.jobs.balance_sheet_load import run_balance_sheet_load
    from scheduler.jobs.budget_load import run_budget_load
    from scheduler.jobs.db_utils import get_current_fiscal_year, get_db_connection
    from scheduler.jobs.dim_updates import run_dim_updates
    from scheduler.jobs.forecast_load import run_forecast_load
    from scheduler.jobs.variance_load import run_variance_load

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def generate_initial_data():
    """Generate initial dimensions and fact data across 3 fiscal years."""
    logger.info("Starting initial data generation...")

    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM dim_customer")
        cust_count = cur.fetchone()[0]
        cur.close()
    finally:
        conn.close()

    # Ensure dimensions, customers (at least 80), and policies exist
    initial_customers = 80 if cust_count < 20 else 0
    run_dim_updates(initial_customers=initial_customers)

    current_fy = get_current_fiscal_year()
    for fy in [current_fy - 2, current_fy - 1, current_fy]:
        logger.info(f"Generating fact tables for FY{fy}...")
        run_budget_load(fiscal_year=fy)
        run_forecast_load(fiscal_year=fy)
        run_variance_load(fiscal_year=fy)
        run_balance_sheet_load(fiscal_year=fy)

    logger.info("Initial data generation completed successfully!")


if __name__ == "__main__":
    generate_initial_data()
