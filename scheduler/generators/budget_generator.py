#!/usr/bin/env python3
"""
CFO Dashboard - Budget Data Generator
Generates budget fact data for the Budget Cube
"""

import os
import sys
import logging
from datetime import date, datetime
from typing import List, Dict, Any, Optional
import psycopg2
from psycopg2.extras import execute_batch, RealDictCursor
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from generators.insurance_data import InsuranceDataGenerator, GenerationConfig, DimensionData

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': int(os.getenv('DB_PORT', 5432)),
    'database': os.getenv('DB_NAME', 'cfo_dashboard'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD', 'postgres')
}


class BudgetGenerator:
    """Generates and loads budget fact data"""

    def __init__(self, config: GenerationConfig = None):
        self.config = config or GenerationConfig()
        self.generator = InsuranceDataGenerator(self.config)
        self.dimensions = DimensionData()

    def load_dimensions(self, conn) -> DimensionData:
        """Load all dimension data from database"""
        logger.info("Loading dimension data from database")
        dims = DimensionData()

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Load all dimensions
            tables = [
                ('countries', 'dim_country', 'country_id'),
                ('companies', 'dim_company', 'company_id'),
                ('customers', 'dim_customer', 'customer_id'),
                ('account_managers', 'dim_account_manager', 'am_id'),
                ('business_units', 'dim_business_unit', 'bu_id'),
                ('business_lines', 'dim_business_line', 'bl_id'),
                ('offices', 'dim_office', 'office_id'),
                ('policies', 'dim_policy', 'policy_id'),
                ('revenue_types', 'dim_revenue_type', 'revenue_type_id'),
                ('business_types', 'dim_business_type', 'business_type_id'),
                ('specialties', 'dim_specialty', 'specialty_id'),
                ('product_specialties', 'dim_product_specialty', 'ps_id'),
                ('market_specialties', 'dim_market_specialty', 'ms_id'),
                ('segments', 'dim_segment', 'segment_id'),
                ('loss_reasons', 'dim_loss_reason', 'loss_reason_id'),
                ('frequencies', 'dim_frequency', 'frequency_id'),
                ('budget_versions', 'dim_budget_version', 'version_id'),
                ('budget_references', 'dim_budget_reference', 'ref_id'),
                ('forecast_versions', 'dim_forecast_version', 'version_id'),
                ('forecast_references', 'dim_forecast_reference', 'ref_id'),
                ('variance_references', 'dim_variance_reference', 'ref_id'),
                ('close_periods', 'dim_close_period', 'period_id'),
                ('adjustments', 'dim_adjustment', 'adjustment_id'),
                ('settled', 'dim_settled', 'settled_id'),
                ('active_close', 'dim_active_close', 'active_close_id'),
                ('entities', 'dim_entity', 'entity_id'),
            ]

            for attr, table, pk in tables:
                cur.execute(f"SELECT * FROM {table} WHERE is_active = TRUE")
                setattr(dims, attr, cur.fetchall())

            # Load dates
            cur.execute("SELECT date_id, full_date FROM dim_date WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31'")
            dims.dates = cur.fetchall()

            # Load allocation dates
            cur.execute("SELECT alloc_date_id, date_id, allocation_type FROM dim_allocation_date WHERE is_active = TRUE")
            dims.allocation_dates = cur.fetchall()

        self.dimensions = dims
        self.generator.set_dimensions(dims)
        logger.info(f"Loaded dimensions: {len(dims.customers)} customers, {len(dims.policies)} policies")
        return dims

    def get_active_policies(self, conn, fiscal_year: int) -> List[Dict]:
        """Get policies active during fiscal year"""
        fy_start = date(fiscal_year, 1, 1)
        fy_end = date(fiscal_year, 12, 31)

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT p.*, c.segment_id, c.account_manager_id, c.country_id,
                       c.customer_code, c.business_unit_id, c.entity_id
                FROM dim_policy p
                JOIN dim_customer c ON p.customer_id = c.customer_id
                WHERE p.inception_date <= %s
                AND p.expiry_date >= %s
                AND p.status = 'Active'
                AND c.is_active = TRUE
            """, (fy_end, fy_start))
            return cur.fetchall()

    def generate_budget_for_version(self, conn, budget_version: Dict,
                                     policies: List[Dict]) -> List[Dict]:
        """Generate budget data for a specific version"""
        fiscal_year = budget_version['fiscal_year']
        version_id = budget_version['version_id']

        logger.info(f"Generating budget for version {budget_version['version_code']} (FY{fiscal_year})")

        budget_data = self.generator.generate_budget_data(
            budget_version_id=version_id,
            fiscal_year=fiscal_year,
            policies=policies,
            date_dimension=self.dimensions.dates
        )

        logger.info(f"Generated {len(budget_data)} budget records")
        return budget_data

    def load_budget_data(self, conn, budget_data: List[Dict], batch_id: str):
        """Bulk load budget data into fact_budget table"""
        if not budget_data:
            logger.warning("No budget data to load")
            return 0

        logger.info(f"Loading {len(budget_data)} budget records")

        insert_sql = """
            INSERT INTO fact_budget (
                date_id, allocation_date_id, country_id, company_id, customer_id,
                account_manager_id, business_unit_id, business_line_id, office_id,
                policy_id, revenue_type_id, business_type_id, specialty_id,
                product_specialty_id, market_specialty_id, segment_id, loss_reason_id,
                frequency_id, budget_version_id, budget_reference_id, entity_id,
                amount, prior_year_one_off, termination, last_record,
                actual, deferrals, starting_budget,
                loss, unit_transfer, net_loss,
                timing, fluctuation, other_adjustments, portfolio_one_off,
                new_business_one_off, recurring_new_business, new_business,
                total_portfolio, total_budget, monthly_adjustment, monthly_budget_total,
                batch_id, source_system, load_type
            ) VALUES (
                %(date_id)s, %(allocation_date_id)s, %(country_id)s, %(company_id)s, %(customer_id)s,
                %(account_manager_id)s, %(business_unit_id)s, %(business_line_id)s, %(office_id)s,
                %(policy_id)s, %(revenue_type_id)s, %(business_type_id)s, %(specialty_id)s,
                %(product_specialty_id)s, %(market_specialty_id)s, %(segment_id)s, %(loss_reason_id)s,
                %(frequency_id)s, %(budget_version_id)s, %(budget_reference_id)s, %(entity_id)s,
                %(amount)s, %(prior_year_one_off)s, %(termination)s, %(last_record)s,
                %(actual)s, %(deferrals)s, %(starting_budget)s,
                %(loss)s, %(unit_transfer)s, %(net_loss)s,
                %(timing)s, %(fluctuation)s, %(other_adjustments)s, %(portfolio_one_off)s,
                %(new_business_one_off)s, %(recurring_new_business)s, %(new_business)s,
                %(total_portfolio)s, %(total_budget)s, %(monthly_adjustment)s, %(monthly_budget_total)s,
                %(batch_id)s, %(source_system)s, %(load_type)s
            )
        """

        with conn.cursor() as cur:
            execute_batch(cur, insert_sql, budget_data, page_size=1000)
        conn.commit()

        logger.info(f"Successfully loaded {len(budget_data)} budget records")
        return len(budget_data)

    def run(self, conn, budget_version_codes: List[str] = None,
            load_type: str = 'INCREMENTAL') -> Dict[str, Any]:
        """Main entry point for budget generation"""
        batch_id = f"BUDGET_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        results = {
            'batch_id': batch_id,
            'versions_processed': 0,
            'records_loaded': 0,
            'errors': []
        }

        try:
            # Load dimensions
            self.load_dimensions(conn)

            # Get budget versions to process
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if budget_version_codes:
                    placeholders = ','.join(['%s'] * len(budget_version_codes))
                    cur.execute(f"""
                        SELECT * FROM dim_budget_version
                        WHERE version_code IN ({placeholders})
                        AND status IN ('Active', 'Archived')
                        ORDER BY fiscal_year, version_type
                    """, budget_version_codes)
                else:
                    cur.execute("""
                        SELECT * FROM dim_budget_version
                        WHERE status IN ('Active', 'Archived')
                        ORDER BY fiscal_year, version_type
                    """)
                budget_versions = cur.fetchall()

            if not budget_versions:
                logger.warning("No budget versions found to process")
                return results

            # Process each version
            for version in budget_versions:
                try:
                    fiscal_year = version['fiscal_year']

                    # Get active policies for this fiscal year
                    policies = self.get_active_policies(conn, fiscal_year)
                    logger.info(f"Found {len(policies)} active policies for FY{fiscal_year}")

                    # Generate budget data
                    budget_data = self.generate_budget_for_version(conn, version, policies)

                    # Add batch_id to all records
                    for record in budget_data:
                        record['batch_id'] = batch_id
                        record['load_type'] = load_type

                    # Load data
                    records_loaded = self.load_budget_data(conn, budget_data, batch_id)
                    results['records_loaded'] += records_loaded
                    results['versions_processed'] += 1

                    logger.info(f"Completed version {version['version_code']}: {records_loaded} records")

                except Exception as e:
                    error_msg = f"Failed to process version {version['version_code']}: {e}"
                    logger.error(error_msg)
                    results['errors'].append(error_msg)

            results['status'] = 'COMPLETED' if not results['errors'] else 'PARTIAL'
            return results

        except Exception as e:
            logger.error(f"Budget generation failed: {e}")
            results['status'] = 'FAILED'
            results['errors'].append(str(e))
            return results


def main():
    """CLI entry point"""
    import argparse

    parser = argparse.ArgumentParser(description='Budget Data Generator')
    parser.add_argument('--versions', nargs='+', help='Budget version codes to process')
    parser.add_argument('--load-type', choices=['FULL', 'INCREMENTAL'], default='INCREMENTAL')
    parser.add_argument('--scale', type=float, default=1.0, help='Scale factor for data generation')
    args = parser.parse_args()

    config = GenerationConfig(scale_factor=args.scale)

    conn = psycopg2.connect(**DB_CONFIG)

    try:
        generator = BudgetGenerator(config)
        results = generator.run(conn, budget_version_codes=args.versions, load_type=args.load_type)

        print(f"Status: {results['status']}")
        print(f"Versions processed: {results['versions_processed']}")
        print(f"Records loaded: {results['records_loaded']}")
        if results['errors']:
            print(f"Errors: {results['errors']}")

        sys.exit(0 if results['status'] != 'FAILED' else 1)

    finally:
        conn.close()


if __name__ == '__main__':
    main()