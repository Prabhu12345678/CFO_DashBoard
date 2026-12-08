#!/usr/bin/env python3
"""
CFO Dashboard - Forecast Data Generator
Generates forecast fact data for the Forecast Cube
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


class ForecastGenerator:
    """Generates and loads forecast fact data"""

    def __init__(self, config: GenerationConfig = None):
        self.config = config or GenerationConfig()
        self.generator = InsuranceDataGenerator(self.config)
        self.dimensions = DimensionData()

    def load_dimensions(self, conn) -> DimensionData:
        """Load all dimension data from database"""
        logger.info("Loading dimension data for forecast generation")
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
                ('forecast_versions', 'dim_forecast_version', 'version_id'),
                ('forecast_references', 'dim_forecast_reference', 'ref_id'),
                ('entities', 'dim_entity', 'entity_id'),
            ]

            for attr, table, pk in tables:
                cur.execute(f"SELECT * FROM {table} WHERE is_active = TRUE")
                setattr(dims, attr, cur.fetchall())

            dims.dates = []
            dims.allocation_dates = []

        self.dimensions = dims
        self.generator.set_dimensions(dims)
        logger.info(f"Loaded dimensions for forecast generation")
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

    def get_budget_lookup(self, conn, fiscal_year: int, forecast_version_id: int) -> Dict:
        """Get budget data for variance calculation"""
        # Find corresponding budget version
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT bv.version_id
                FROM dim_budget_version bv
                JOIN dim_forecast_version fv ON bv.fiscal_year = fv.fiscal_year
                WHERE fv.version_id = %s
                AND bv.status IN ('Active', 'Archived')
                ORDER BY
                    CASE bv.version_type
                        WHEN 'Final' THEN 1
                        WHEN 'Approved' THEN 2
                        WHEN 'Revised' THEN 3
                        ELSE 4
                    END
                LIMIT 1
            """, (forecast_version_id,))
            budget_version = cur.fetchone()

        if not budget_version:
            logger.warning(f"No matching budget version for forecast version {forecast_version_id}")
            return {}

        budget_version_id = budget_version['version_id']

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT policy_id, date_id, total_budget
                FROM fact_budget
                WHERE budget_version_id = %s
            """, (budget_version_id,))
            budget_rows = cur.fetchall()

        return {(row['policy_id'], row['date_id']): row['total_budget'] for row in budget_rows}

    def generate_forecast_for_version(self, conn, forecast_version: Dict,
                                       policies: List[Dict], budget_lookup: Dict) -> List[Dict]:
        """Generate forecast data for a specific version"""
        fiscal_year = forecast_version['fiscal_year']
        forecast_month = forecast_version['forecast_month']
        version_id = forecast_version['version_id']

        logger.info(f"Generating forecast for version {forecast_version['version_code']} (FY{fiscal_year}M{forecast_month:02d})")

        forecast_data = self.generator.generate_forecast_data(
            forecast_version_id=version_id,
            fiscal_year=fiscal_year,
            forecast_month=forecast_month,
            policies=policies,
            budget_data=[]  # We use budget_lookup instead
        )

        # Update total_budget and budget_variance using actual budget data
        for record in forecast_data:
            key = (record['policy_id'], record['date_id'])
            if key in budget_lookup:
                record['total_budget'] = budget_lookup[key]
                record['budget_variance'] = record['forecast'] - record['total_budget']

        logger.info(f"Generated {len(forecast_data)} forecast records")
        return forecast_data

    def load_forecast_data(self, conn, forecast_data: List[Dict], batch_id: str) -> int:
        """Bulk load forecast data into fact_forecast table"""
        if not forecast_data:
            logger.warning("No forecast data to load")
            return 0

        logger.info(f"Loading {len(forecast_data)} forecast records")

        insert_sql = """
            INSERT INTO fact_forecast (
                date_id, allocation_date_id, country_id, company_id, customer_id,
                account_manager_id, business_unit_id, business_line_id, office_id,
                policy_id, revenue_type_id, business_type_id, specialty_id,
                product_specialty_id, market_specialty_id, segment_id, frequency_id,
                forecast_version_id, forecast_reference_id, entity_id,
                amount, last_record,
                forecast, total_budget, budget_variance,
                batch_id, source_system, load_type
            ) VALUES (
                %(date_id)s, %(allocation_date_id)s, %(country_id)s, %(company_id)s, %(customer_id)s,
                %(account_manager_id)s, %(business_unit_id)s, %(business_line_id)s, %(office_id)s,
                %(policy_id)s, %(revenue_type_id)s, %(business_type_id)s, %(specialty_id)s,
                %(product_specialty_id)s, %(market_specialty_id)s, %(segment_id)s, %(frequency_id)s,
                %(forecast_version_id)s, %(forecast_reference_id)s, %(entity_id)s,
                %(amount)s, %(last_record)s,
                %(forecast)s, %(total_budget)s, %(budget_variance)s,
                %(batch_id)s, %(source_system)s, %(load_type)s
            )
        """

        with conn.cursor() as cur:
            execute_batch(cur, insert_sql, forecast_data, page_size=1000)
        conn.commit()

        logger.info(f"Successfully loaded {len(forecast_data)} forecast records")
        return len(forecast_data)

    def run(self, conn, forecast_version_codes: List[str] = None,
            load_type: str = 'INCREMENTAL') -> Dict[str, Any]:
        """Main entry point for forecast generation"""
        batch_id = f"FORECAST_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        results = {
            'batch_id': batch_id,
            'versions_processed': 0,
            'records_loaded': 0,
            'errors': []
        }

        try:
            self.load_dimensions(conn)

            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if forecast_version_codes:
                    placeholders = ','.join(['%s'] * len(forecast_version_codes))
                    cur.execute(f"""
                        SELECT * FROM dim_forecast_version
                        WHERE version_code IN ({placeholders})
                        AND status IN ('Active', 'Archived')
                        ORDER BY fiscal_year, forecast_month
                    """, forecast_version_codes)
                else:
                    cur.execute("""
                        SELECT * FROM dim_forecast_version
                        WHERE status IN ('Active', 'Archived')
                        ORDER BY fiscal_year, forecast_month
                    """)
                forecast_versions = cur.fetchall()

            if not forecast_versions:
                logger.warning("No forecast versions found to process")
                return results

            for version in forecast_versions:
                try:
                    fiscal_year = version['fiscal_year']

                    policies = self.get_active_policies(conn, fiscal_year)
                    logger.info(f"Found {len(policies)} active policies for FY{fiscal_year}")

                    budget_lookup = self.get_budget_lookup(conn, fiscal_year, version['version_id'])
                    logger.info(f"Loaded {len(budget_lookup)} budget records for variance calculation")

                    forecast_data = self.generate_forecast_for_version(
                        conn, version, policies, budget_lookup
                    )

                    for record in forecast_data:
                        record['batch_id'] = batch_id
                        record['load_type'] = load_type

                    records_loaded = self.load_forecast_data(conn, forecast_data, batch_id)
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
            logger.error(f"Forecast generation failed: {e}")
            results['status'] = 'FAILED'
            results['errors'].append(str(e))
            return results


def main():
    import argparse

    parser = argparse.ArgumentParser(description='Forecast Data Generator')
    parser.add_argument('--versions', nargs='+', help='Forecast version codes to process')
    parser.add_argument('--load-type', choices=['FULL', 'INCREMENTAL'], default='INCREMENTAL')
    parser.add_argument('--scale', type=float, default=1.0, help='Scale factor for data generation')
    args = parser.parse_args()

    config = GenerationConfig(scale_factor=args.scale)

    conn = psycopg2.connect(**DB_CONFIG)

    try:
        generator = ForecastGenerator(config)
        results = generator.run(conn, forecast_version_codes=args.versions, load_type=args.load_type)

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