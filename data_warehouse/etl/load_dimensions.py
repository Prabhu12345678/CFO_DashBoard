#!/usr/bin/env python3
"""
CFO Dashboard - Dimension ETL Loader
Loads dimension tables into PostgreSQL data warehouse
"""

import os
import sys
import logging
from datetime import date, datetime, timedelta
from typing import List, Tuple
import psycopg2
from psycopg2.extras import execute_batch
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Database connection parameters
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': int(os.getenv('DB_PORT', 5432)),
    'database': os.getenv('DB_NAME', 'cfo_dashboard'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD', 'postgres')
}

def get_connection():
    """Create and return a database connection."""
    return psycopg2.connect(**DB_CONFIG)

def populate_date_dimension(conn, start_date: date = date(2020, 1, 1), end_date: date = date(2026, 12, 31)):
    """Populate the dim_date table with a comprehensive date dimension."""
    logger.info(f"Populating dim_date from {start_date} to {end_date}")

    with conn.cursor() as cur:
        # Clear existing data
        cur.execute("TRUNCATE TABLE dim_date RESTART IDENTITY CASCADE")

        # Generate date records
        current = start_date
        records = []

        while current <= end_date:
            date_id = int(current.strftime('%Y%m%d'))
            day_of_week = current.isoweekday()  # 1=Monday, 7=Sunday
            day_name = current.strftime('%A')
            day_of_month = current.day
            day_of_year = current.timetuple().tm_yday
            week_of_year = current.isocalendar()[1]
            week_of_month = (current.day - 1) // 7 + 1
            month_number = current.month
            month_name = current.strftime('%B')
            month_short_name = current.strftime('%b')
            quarter_number = (current.month - 1) // 3 + 1
            quarter_name = f'Q{quarter_number}'
            year_number = current.year
            year_quarter = f'{year_number}-Q{quarter_number}'
            year_month = f'{year_number}-{month_number:02d}'

            # Fiscal year (assuming Oct-Sep for insurance)
            if current.month >= 10:
                fiscal_year = current.year + 1
                fiscal_month = current.month - 9
            else:
                fiscal_year = current.year
                fiscal_month = current.month + 3
            fiscal_quarter = (fiscal_month - 1) // 3 + 1
            fiscal_year_quarter = f'FY{fiscal_year}-Q{fiscal_quarter}'

            is_weekend = current.weekday() >= 5  # 5=Saturday, 6=Sunday
            is_business_day = not is_weekend  # Simplified - holidays handled separately
            is_holiday = False
            holiday_name = None

            # Determine season (Northern hemisphere)
            if current.month in [3, 4, 5]:
                season = 'Spring'
            elif current.month in [6, 7, 8]:
                season = 'Summer'
            elif current.month in [9, 10, 11]:
                season = 'Autumn'
            else:
                season = 'Winter'

            records.append((
                date_id, current, day_of_week, day_name, day_of_month, day_of_year,
                week_of_year, week_of_month, month_number, month_name, month_short_name,
                quarter_number, quarter_name, year_number, year_quarter, year_month,
                fiscal_year, fiscal_quarter, fiscal_month, fiscal_year_quarter,
                is_weekend, is_business_day, is_holiday, holiday_name, season
            ))

            current += timedelta(days=1)

        # Bulk insert
        insert_sql = """
            INSERT INTO dim_date (
                date_id, full_date, day_of_week, day_name, day_of_month, day_of_year,
                week_of_year, week_of_month, month_number, month_name, month_short_name,
                quarter_number, quarter_name, year_number, year_quarter, year_month,
                fiscal_year, fiscal_quarter, fiscal_month, fiscal_year_quarter,
                is_weekend, is_business_day, is_holiday, holiday_name, season
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        execute_batch(cur, insert_sql, records, page_size=1000)
        conn.commit()
        logger.info(f"Inserted {len(records)} date records")

def populate_allocation_dates(conn):
    """Populate dim_allocation_date based on dim_date."""
    logger.info("Populating dim_allocation_date")

    with conn.cursor() as cur:
        # Clear existing
        cur.execute("TRUNCATE TABLE dim_allocation_date RESTART IDENTITY CASCADE")

        allocation_types = [
            ('Accrual', 'Monthly'),
            ('Cash', 'Monthly'),
            ('Provision', 'Quarterly'),
            ('Deferral', 'Monthly')
        ]

        for alloc_type, alloc_period in allocation_types:
            cur.execute("""
                INSERT INTO dim_allocation_date (date_id, allocation_type, allocation_period, is_active)
                SELECT date_id, %s, %s, TRUE
                FROM dim_date
                WHERE full_date BETWEEN '2024-01-01' AND '2026-12-31'
            """, (alloc_type, alloc_period))

        conn.commit()
        logger.info("Allocation dates populated")

def load_seed_sql(conn, sql_file: str):
    """Execute a seed SQL file."""
    logger.info(f"Loading seed data from {sql_file}")

    with open(sql_file, 'r') as f:
        sql = f.read()

    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()
    logger.info(f"Seed data loaded from {sql_file}")

def create_etl_batch_log(conn, batch_id: str, batch_type: str, triggered_by: str = 'MANUAL'):
    """Create an ETL batch log entry."""
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO etl_batch_log (batch_id, batch_type, status, start_time, triggered_by)
            VALUES (%s, %s, 'STARTED', CURRENT_TIMESTAMP, %s)
        """, (batch_id, batch_type, triggered_by))
    conn.commit()

def update_etl_batch_log(conn, batch_id: str, status: str, records_processed: int = 0,
                         records_inserted: int = 0, records_updated: int = 0,
                         records_deleted: int = 0, error_message: str = None):
    """Update ETL batch log entry."""
    with conn.cursor() as cur:
        cur.execute("""
            UPDATE etl_batch_log
            SET status = %s,
                end_time = CURRENT_TIMESTAMP,
                records_processed = %s,
                records_inserted = %s,
                records_updated = %s,
                records_deleted = %s,
                error_message = %s
            WHERE batch_id = %s
        """, (status, records_processed, records_inserted, records_updated,
              records_deleted, error_message, batch_id))
    conn.commit()

def main():
    """Main ETL process for dimensions."""
    batch_id = f"DIM_LOAD_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    logger.info("Starting dimension ETL process")

    try:
        conn = get_connection()
        create_etl_batch_log(conn, batch_id, 'DIMENSION', 'SCHEDULER')

        # Populate date dimension first (referenced by others)
        populate_date_dimension(conn)

        # Load seed data from SQL file
        seed_file = os.path.join(os.path.dirname(__file__), '..', 'seed', 'dim_data.sql')
        load_seed_sql(conn, seed_file)

        # Populate allocation dates
        populate_allocation_dates(conn)

        update_etl_batch_log(conn, batch_id, 'COMPLETED', records_processed=1)
        logger.info("Dimension ETL completed successfully")

    except Exception as e:
        logger.error(f"Dimension ETL failed: {e}")
        if 'conn' in locals():
            update_etl_batch_log(conn, batch_id, 'FAILED', error_message=str(e))
        sys.exit(1)
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == '__main__':
    main()