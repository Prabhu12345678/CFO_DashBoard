#!/usr/bin/env python3
"""
CFO Dashboard - Variance Data Generator
Generates variance fact data for the Variance Analysis Cube
"""

import os
import sys
import logging
from datetime import date, datetime
from typing import List, Dict, Any
import psycopg2
from psycopg2.extras import execute_batch, RealDictCursor
from dotenv import load_dotenv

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


class VarianceGenerator:
    """Generates and loads variance fact data"""

    def __init__(self, config: GenerationConfig = None):
        self.config = config or GenerationConfig()
        self.generator = InsuranceDataGenerator(self.config)
        self.dimensions = DimensionData()

    def load_dimensions(self, conn) -> DimensionData:
        """Load all dimension data from database"""
        logger.info("Loading dimension data for variance generation")
        dims = DimensionData()

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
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
                ('frequencies', 'dim_frequency', 'frequency_id'),
                ('adjustments', 'dim_adjustment', 'adjustment_id'),
                ('variance_references', 'dim_variance_reference', 'ref_id'),
                ('settled', 'dim_settled', 'settled_id'),
                ('active_close', 'dim_active_close', 'active_close_id'),
                ('entities', 'dim_entity', 'entity_id'),
                ('close_periods', 'dim_close_period', 'period_id'),
            ]

            for attr, table, pk in tables:
                cur.execute(f"SELECT * FROM {table} WHERE is_active = TRUE")
                setattr(dims, attr, cur.fetchall())

            dims.dates = []
            dims.allocation_dates = []

        self.dimensions = dims
        self.generator.set_dimensions(dims)
        logger.info(f"Loaded dimensions for variance generation")
        return dims

    def get_active_policies(self, conn, fiscal_year: int, month: int) -> List[Dict]:
        """Get policies active during the specific month"""
        month_start = date(fiscal_year, month, 1)
        if month == 12:
            month_end = date(fiscal_year, 12, 31)
        else:
            month_end = date(fiscal_year, month + 1, 1) - date.resolution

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
            """, (month_end, month_start))
            return cur.fetchall()

    def get_budget_lookup(self, conn, fiscal_year: int, month: int) -> Dict:
        """Get budget data for the specific month"""
        month_start = date(fiscal_year, month, 1)
        if month == 12:
            month_end = date(fiscal_year, 12, 31)
        else:
            month_end = date(fiscal_year, month + 1, 1) - date.resolution

        date_id_start = int(month_start.strftime('%Y%m%d'))
        date_id_end = int(month_end.strftime('%Y%m%d'))

        # Use latest approved/final budget version
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT version_id FROM dim_budget_version
                WHERE fiscal_year = %s
                AND status IN ('Active', 'Archived')
                ORDER BY
                    CASE version_type
                        WHEN 'Final' THEN 1
                        WHEN 'Approved' THEN 2
                        WHEN 'Revised' THEN 3
                        ELSE 4
                    END
                LIMIT 1
            """, (fiscal_year,))
            budget_version = cur.fetchone()

        if not budget_version:
            logger.warning(f"No budget version found for FY{fiscal_year}")
            return {}

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT policy_id, date_id, total_budget, budget
                FROM fact_budget
                WHERE budget_version_id = %s
                AND date_id BETWEEN %s AND %s
            """, (budget_version['version_id'], date_id_start, date_id_end))
            budget_rows = cur.fetchall()

        return {(row['policy_id'], row['date_id']): {'total_budget': row['total_budget'], 'budget': row['budget']}
                for row in budget_rows}

    def get_forecast_lookup(self, conn, fiscal_year: int, month: int) -> Dict:
        """Get latest forecast data for the specific month"""
        month_start = date(fiscal_year, month, 1)
        if month == 12:
            month_end = date(fiscal_year, 12, 31)
        else:
            month_end = date(fiscal_year, month + 1, 1) - date.resolution

        date_id_start = int(month_start.strftime('%Y%m%d'))
        date_id_end = int(month_end.strftime('%Y%m%d'))

        # Use latest active forecast version
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT version_id FROM dim_forecast_version
                WHERE fiscal_year = %s
                AND status = 'Active'
                ORDER BY forecast_month DESC
                LIMIT 1
            """, (fiscal_year,))
            forecast_version = cur.fetchone()

        if not forecast_version:
            logger.warning(f"No active forecast version found for FY{fiscal_year}")
            return {}

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT policy_id, date_id, forecast
                FROM fact_forecast
                WHERE forecast_version_id = %s
                AND date_id BETWEEN %s AND %s
            """, (forecast_version['version_id'], date_id_start, date_id_end))
            forecast_rows = cur.fetchall()

        return {(row['policy_id'], row['date_id']): row['forecast'] for row in forecast_rows}

    def get_prior_year_lookup(self, conn, fiscal_year: int, month: int) -> Dict:
        """Get prior year actuals for variance calculation"""
        prior_year = fiscal_year - 1
        month_start = date(prior_year, month, 1)
        if month == 12:
            month_end = date(prior_year, 12, 31)
        else:
            month_end = date(prior_year, month + 1, 1) - date.resolution

        date_id_start = int(month_start.strftime('%Y%m%d'))
        date_id_end = int(month_end.strftime('%Y%m%d'))

        # Get prior year close period
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT period_id FROM dim_close_period
                WHERE year_number = %s AND month_number = %s
                AND period_type = 'Monthly'
            """, (prior_year, month))
            prior_period = cur.fetchone()

        if not prior_period:
            return {}

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT policy_id, date_id, actual
                FROM fact_variance
                WHERE close_period_id = %s
                AND date_id BETWEEN %s AND %s
            """, (prior_period['period_id'], date_id_start, date_id_end))
            prior_rows = cur.fetchall()

        return {(row['policy_id'], row['date_id']): row['actual'] for row in prior_rows}

    def generate_variance_for_period(self, conn, close_period: Dict,
                                      policies: List[Dict],
                                      budget_lookup: Dict,
                                      forecast_lookup: Dict,
                                      prior_year_lookup: Dict) -> List[Dict]:
        """Generate variance data for a specific close period"""
        fiscal_year = close_period['year_number']
        month = close_period['month_number']
        period_id = close_period['period_id']

        logger.info(f"Generating variance for period {close_period['period_code']} (FY{fiscal_year}M{month:02d})")

        variance_data = self.generator.generate_variance_data(
            close_period_id=period_id,
            fiscal_year=fiscal_year,
            month=month,
            policies=policies,
            budget_data=[],  # We use lookups instead
            forecast_data=[]
        )

        # Update with actual budget, forecast, and prior year data
        for record in variance_data:
            key = (record['policy_id'], record['date_id'])

            if key in budget_lookup:
                record['budget'] = budget_lookup[key]['budget']
                record['total_budget'] = budget_lookup[key]['total_budget']
                record['budget_variance'] = record['actual'] - record['budget']
                record['total_budget_variance'] = record['actual'] - record['total_budget']

            if key in forecast_lookup:
                record['forecast'] = forecast_lookup[key]
                record['total_forecast'] = forecast_lookup[key]
                record['forecast_variance'] = record['actual'] - record['forecast']
                record['total_forecast_variance'] = record['actual'] - record['total_forecast']

            if key in prior_year_lookup:
                record['prior_year'] = prior_year_lookup[key]
                record['prior_year_variance'] = record['actual'] - record['prior_year']

            # Recalculate percentages
            if record['budget'] != 0:
                record['pct_real_vs_budget'] = round((record['actual'] / record['budget']) * 100, 4)
            if record['forecast'] != 0:
                record['pct_real_vs_forecast'] = round((record['actual'] / record['forecast']) * 100, 4)
            if record['prior_year'] != 0:
                record['pct_real_vs_prior_year'] = round((record['actual'] / record['prior_year']) * 100, 4)

            record['actual_vs_budget'] = record['actual'] - record['budget']
            record['actual_vs_forecast'] = record['actual'] - record['forecast']
            record['actual_vs_prior_year'] = record['actual'] - record['prior_year']

        logger.info(f"Generated {len(variance_data)} variance records")
        return variance_data

    def load_variance_data(self, conn, variance_data: List[Dict], batch_id: str) -> int:
        """Bulk load variance data into fact_variance table"""
        if not variance_data:
            logger.warning("No variance data to load")
            return 0

        logger.info(f"Loading {len(variance_data)} variance records")

        insert_sql = """
            INSERT INTO fact_variance (
                date_id, close_period_id, country_id, company_id, customer_id,
                account_manager_id, business_unit_id, business_line_id, office_id,
                policy_id, revenue_type_id, business_type_id, specialty_id,
                product_specialty_id, market_specialty_id, frequency_id,
                adjustment_id, reference_id, settled_id, active_close_id, entity_id,
                amount, transactions, last_receipt, last_record,
                actual, prior_year, budget, total_budget, forecast, total_forecast,
                invoiced, provisions, issued, period_revenue, ad_hoc, cessions,
                received, ceded, deferrals, allocation, outstanding,
                provision_reversal, net_cancellation,
                budget_variance, forecast_variance, prior_year_variance,
                actual_vs_budget, actual_vs_forecast, actual_vs_prior_year,
                pct_real_vs_budget, pct_real_vs_forecast, pct_real_vs_prior_year,
                total_budget_variance, total_forecast_variance,
                batch_id, source_system, load_type
            ) VALUES (
                %(date_id)s, %(close_period_id)s, %(country_id)s, %(company_id)s, %(customer_id)s,
                %(account_manager_id)s, %(business_unit_id)s, %(business_line_id)s, %(office_id)s,
                %(policy_id)s, %(revenue_type_id)s, %(business_type_id)s, %(specialty_id)s,
                %(product_specialty_id)s, %(market_specialty_id)s, %(frequency_id)s,
                %(adjustment_id)s, %(reference_id)s, %(settled_id)s, %(active_close_id)s, %(entity_id)s,
                %(amount)s, %(transactions)s, %(last_receipt)s, %(last_record)s,
                %(actual)s, %(prior_year)s, %(budget)s, %(total_budget)s, %(forecast)s, %(total_forecast)s,
                %(invoiced)s, %(provisions)s, %(issued)s, %(period_revenue)s, %(ad_hoc)s, %(cessions)s,
                %(received)s, %(ceded)s, %(deferrals)s, %(allocation)s, %(outstanding)s,
                %(provision_reversal)s, %(net_cancellation)s,
                %(budget_variance)s, %(forecast_variance)s, %(prior_year_variance)s,
                %(actual_vs_budget)s, %(actual_vs_forecast)s, %(actual_vs_prior_year)s,
                %(pct_real_vs_budget)s, %(pct_real_vs_forecast)s, %(pct_real_vs_prior_year)s,
                %(total_budget_variance)s, %(total_forecast_variance)s,
                %(batch_id)s, %(source_system)s, %(load_type)s
            )
        """

        with conn.cursor() as cur:
            execute_batch(cur, insert_sql, variance_data, page_size=1000)
        conn.commit()

        logger.info(f"Successfully loaded {len(variance_data)} variance records")
        return len(variance_data)

    def run(self, conn, close_period_codes: List[str] = None,
            load_type: str = 'INCREMENTAL') -> Dict[str, Any]:
        """Main entry point for variance generation"""
        batch_id = f"VARIANCE_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        results = {
            'batch_id': batch_id,
            'periods_processed': 0,
            'records_loaded': 0,
            'errors': []
        }

        try:
            self.load_dimensions(conn)

            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if close_period_codes:
                    placeholders = ','.join(['%s'] * len(close_period_codes))
                    cur.execute(f"""
                        SELECT * FROM dim_close_period
                        WHERE period_code IN ({placeholders})
                        AND status IN ('Open', 'Closed')
                        ORDER BY year_number, month_number
                    """, close_period_codes)
                else:
                    cur.execute("""
                        SELECT * FROM dim_close_period
                        WHERE status IN ('Open', 'Closed')
                        AND period_type = 'Monthly'
                        ORDER BY year_number, month_number
                    """)
                close_periods = cur.fetchall()

            if not close_periods:
                logger.warning("No close periods found to process")
                return results

            for period in close_periods:
                try:
                    fiscal_year = period['year_number']
                    month = period['month_number']

                    policies = self.get_active_policies(conn, fiscal_year, month)
                    logger.info(f"Found {len(policies)} active policies for FY{fiscal_year}M{month:02d}")

                    budget_lookup = self.get_budget_lookup(conn, fiscal_year, month)
                    forecast_lookup = self.get_forecast_lookup(conn, fiscal_year, month)
                    prior_year_lookup = self.get_prior_year_lookup(conn, fiscal_year, month)

                    logger.info(f"Loaded lookups: Budget={len(budget_lookup)}, Forecast={len(forecast_lookup)}, Prior Year={len(prior_year_lookup)}")

                    variance_data = self.generate_variance_for_period(
                        conn, period, policies, budget_lookup, forecast_lookup, prior_year_lookup
                    )

                    for record in variance_data:
                        record['batch_id'] = batch_id
                        record['load_type'] = load_type

                    records_loaded = self.load_variance_data(conn, variance_data, batch_id)
                    results['records_loaded'] += records_loaded
                    results['periods_processed'] += 1

                    logger.info(f"Completed period {period['period_code']}: {records_loaded} records")

                except Exception as e:
                    error_msg = f"Failed to process period {period['period_code']}: {e}"
                    logger.error(error_msg)
                    results['errors'].append(error_msg)

            results['status'] = 'COMPLETED' if not results['errors'] else 'PARTIAL'
            return results

        except Exception as e:
            logger.error(f"Variance generation failed: {e}")
            results['status'] = 'FAILED'
            results['errors'].append(str(e))
            return results


def main():
    import argparse

    parser = argparse.ArgumentParser(description='Variance Data Generator')
    parser.add_argument('--periods', nargs='+', help='Close period codes to process')
    parser.add_argument('--load-type', choices=['FULL', 'INCREMENTAL'], default='INCREMENTAL')
    parser.add_argument('--scale', type=float, default=1.0, help='Scale factor for data generation')
    args = parser.parse_args()

    config = GenerationConfig(scale_factor=args.scale)

    conn = psycopg2.connect(**DB_CONFIG)

    try:
        generator = VarianceGenerator(config)
        results = generator.run(conn, close_period_codes=args.periods, load_type=args.load_type)

        print(f"Status: {results['status']}")
        print(f"Periods processed: {results['periods_processed']}")
        print(f"Records loaded: {results['records_loaded']}")
        if results['errors']:
            print(f"Errors: {results['errors']}")

        sys.exit(0 if results['status'] != 'FAILED' else 1)

    finally:
        conn.close()


if __name__ == '__main__':
    main()