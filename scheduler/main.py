#!/usr/bin/env python3
"""
CFO Dashboard Scheduler
Orchestrates daily ETL jobs for the insurance data warehouse.
"""

import os
import logging
from datetime import datetime, time
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.executors.pool import ThreadPoolExecutor

# Import job functions
from jobs.db_utils import get_db_connection
from jobs.dim_updates import run_dim_updates
from jobs.budget_load import run_budget_load
from jobs.forecast_load import run_forecast_load
from jobs.variance_load import run_variance_load
from jobs.balance_sheet_load import run_balance_sheet_load
from jobs.cube_refresh import run_cube_refresh
from jobs.ai_analysis import run_ai_analysis

JOB_MAP = {
    'dim_updates': run_dim_updates,
    'budget_load': run_budget_load,
    'forecast_load': run_forecast_load,
    'variance_load': run_variance_load,
    'balance_sheet_load': run_balance_sheet_load,
    'cube_refresh': run_cube_refresh,
    'ai_analysis': run_ai_analysis,
}


def _extract_row_count(result) -> int:
    if isinstance(result, int) and not isinstance(result, bool):
        return max(0, result)
    if isinstance(result, dict):
        for key in ('records_processed', 'records_inserted', 'count', 'rows'):
            val = result.get(key)
            if isinstance(val, int) and not isinstance(val, bool):
                return max(0, val)
    return 0


def _write_etl_batch_log(
    batch_id: str,
    batch_type: str,
    status: str,
    start_time: datetime,
    end_time: datetime,
    records_processed: int = 0,
    records_inserted: int = 0,
    error_message: str = None,
    triggered_by: str = 'SCHEDULER',
):
    """Persist ETL batch execution metadata to etl_batch_log for UI visibility."""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO etl_batch_log (
                batch_id, batch_type, status, start_time, end_time,
                records_processed, records_inserted, records_updated, records_deleted,
                error_message, triggered_by
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 0, %s, %s)
            ON CONFLICT (batch_id) DO UPDATE SET
                status = EXCLUDED.status,
                end_time = EXCLUDED.end_time,
                records_processed = EXCLUDED.records_processed,
                records_inserted = EXCLUDED.records_inserted,
                error_message = EXCLUDED.error_message
            """,
            (
                batch_id[:50],
                batch_type[:50],
                status[:30],
                start_time,
                end_time,
                records_processed,
                records_inserted,
                error_message[:1000] if error_message else None,
                triggered_by[:100],
            ),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as exc:
        logger.warning(f"Failed to write etl_batch_log for {batch_id}: {exc}")


def run_logged_job(job_name: str, triggered_by: str = 'SCHEDULER'):
    """Execute an ETL job and record its outcome in etl_batch_log."""
    job_fn = JOB_MAP.get(job_name)
    if not job_fn:
        raise ValueError(f"Unknown job: {job_name}")
    start_time = datetime.utcnow()
    batch_id = f"{job_name.upper()[:24]}_{start_time.strftime('%Y%m%d%H%M%S%f')[:20]}"
    batch_type = job_name.upper()
    try:
        result = job_fn()
        count = _extract_row_count(result)
        _write_etl_batch_log(
            batch_id=batch_id,
            batch_type=batch_type,
            status='COMPLETED',
            start_time=start_time,
            end_time=datetime.utcnow(),
            records_processed=count,
            records_inserted=count,
            triggered_by=triggered_by,
        )
        return result
    except Exception as exc:
        _write_etl_batch_log(
            batch_id=batch_id,
            batch_type=batch_type,
            status='FAILED',
            start_time=start_time,
            end_time=datetime.utcnow(),
            error_message=str(exc),
            triggered_by=triggered_by,
        )
        raise

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Database URL for job persistence (ensure psycopg2 driver for SQLAlchemy)
DATABASE_URL = os.getenv(
    'DATABASE_URL',
    'postgresql://cfo_user:cfo_password@postgres:5432/cfo_dashboard'
)
if DATABASE_URL.startswith('postgresql://'):
    DATABASE_URL = DATABASE_URL.replace('postgresql://', 'postgresql+psycopg2://', 1)

# Scheduler configuration
jobstores = {
    'default': SQLAlchemyJobStore(url=DATABASE_URL)
}

executors = {
    'default': ThreadPoolExecutor(max_workers=4)
}

job_defaults = {
    'coalesce': True,
    'max_instances': 1,
    'misfire_grace_time': 300  # 5 minutes
}

scheduler = BlockingScheduler(
    jobstores=jobstores,
    executors=executors,
    job_defaults=job_defaults,
    timezone='UTC'
)


def setup_jobs():
    """Configure all scheduled jobs."""

    # 1. Dimension Updates - Run daily at 02:00 UTC
    scheduler.add_job(
        run_logged_job,
        args=['dim_updates', 'SCHEDULER'],
        trigger=CronTrigger(hour=2, minute=0, timezone='UTC'),
        id='dim_updates',
        name='Dimension Updates',
        replace_existing=True
    )
    logger.info("Scheduled: Dimension Updates at 02:00 UTC daily")

    # 2. Budget Load - Run daily at 03:00 UTC (after dim updates)
    scheduler.add_job(
        run_logged_job,
        args=['budget_load', 'SCHEDULER'],
        trigger=CronTrigger(hour=3, minute=0, timezone='UTC'),
        id='budget_load',
        name='Budget Data Load',
        replace_existing=True
    )
    logger.info("Scheduled: Budget Load at 03:00 UTC daily")

    # 3. Forecast Load - Run daily at 04:00 UTC (after budget load)
    scheduler.add_job(
        run_logged_job,
        args=['forecast_load', 'SCHEDULER'],
        trigger=CronTrigger(hour=4, minute=0, timezone='UTC'),
        id='forecast_load',
        name='Forecast Data Load',
        replace_existing=True
    )
    logger.info("Scheduled: Forecast Load at 04:00 UTC daily")

    # 4. Variance Load - Run daily at 05:00 UTC (after forecast load)
    scheduler.add_job(
        run_logged_job,
        args=['variance_load', 'SCHEDULER'],
        trigger=CronTrigger(hour=5, minute=0, timezone='UTC'),
        id='variance_load',
        name='Variance Calculation',
        replace_existing=True
    )
    logger.info("Scheduled: Variance Load at 05:00 UTC daily")

    # 5. Balance Sheet Load - Run daily at 05:15 UTC (after variance load)
    scheduler.add_job(
        run_logged_job,
        args=['balance_sheet_load', 'SCHEDULER'],
        trigger=CronTrigger(hour=5, minute=15, timezone='UTC'),
        id='balance_sheet_load',
        name='Balance Sheet Snapshot Load',
        replace_existing=True
    )
    logger.info("Scheduled: Balance Sheet Load at 05:15 UTC daily")

    # 5. Cube.js Pre-aggregation Refresh - Run daily at 05:30 UTC (after variance load)
    scheduler.add_job(
        run_logged_job,
        args=['cube_refresh', 'SCHEDULER'],
        trigger=CronTrigger(hour=5, minute=30, timezone='UTC'),
        id='cube_refresh',
        name='Cube.js Pre-aggregation Refresh',
        replace_existing=True
    )
    logger.info("Scheduled: Cube.js Refresh at 05:30 UTC daily")

    # 6. AI Analysis - Run daily at 06:00 UTC (after cube refresh)
    scheduler.add_job(
        run_logged_job,
        args=['ai_analysis', 'SCHEDULER'],
        trigger=CronTrigger(hour=6, minute=0, timezone='UTC'),
        id='ai_analysis',
        name='AI Variance Analysis',
        replace_existing=True
    )
    logger.info("Scheduled: AI Analysis at 06:00 UTC daily")

    # Health check - every 15 minutes
    scheduler.add_job(
        health_check,
        trigger=IntervalTrigger(minutes=15),
        id='health_check',
        name='Health Check',
        replace_existing=True
    )
    logger.info("Scheduled: Health Check every 15 minutes")


def health_check():
    """Periodic health check for all services."""
    import psycopg2
    import requests

    logger.info("Running health check...")

    # Check PostgreSQL
    try:
        conn = psycopg2.connect(
            host=os.getenv('POSTGRES_HOST', 'postgres'),
            port=int(os.getenv('POSTGRES_PORT', '5432')),
            database=os.getenv('POSTGRES_DB', 'cfo_dashboard'),
            user=os.getenv('POSTGRES_USER', 'cfo_user'),
            password=os.getenv('POSTGRES_PASSWORD', 'cfo_password')
        )
        conn.close()
        logger.info("PostgreSQL: OK")
    except Exception as e:
        logger.error(f"PostgreSQL: FAILED - {e}")

    # Check Cube.js
    try:
        response = requests.get(
            f"http://{os.getenv('CUBEJS_HOST', 'cubejs')}:{os.getenv('CUBEJS_PORT', '4000')}/readyz",
            timeout=5
        )
        if response.status_code == 200:
            logger.info("Cube.js: OK")
        else:
            logger.warning(f"Cube.js: WARNING - Status {response.status_code}")
    except Exception as e:
        logger.error(f"Cube.js: FAILED - {e}")

    # Check Agent API
    try:
        response = requests.get(
            f"http://{os.getenv('AGENT_HOST', 'agent-api')}:{os.getenv('AGENT_PORT', '8000')}/health",
            timeout=5
        )
        if response.status_code == 200:
            logger.info("Agent API: OK")
        else:
            logger.warning(f"Agent API: WARNING - Status {response.status_code}")
    except Exception as e:
        logger.error(f"Agent API: FAILED - {e}")


def run_manual_job(job_name: str):
    """Run a specific job manually."""
    if job_name not in JOB_MAP:
        logger.error(f"Unknown job: {job_name}")
        return False

    logger.info(f"Running manual job: {job_name}")
    try:
        run_logged_job(job_name, triggered_by='MANUAL')
        logger.info(f"Job {job_name} completed successfully")
        return True
    except Exception as e:
        logger.error(f"Job {job_name} failed: {e}")
        return False


if __name__ == '__main__':
    import sys

    # Allow running a single job manually
    if len(sys.argv) > 1 and sys.argv[1] == 'run-job':
        if len(sys.argv) < 3:
            logger.error("Usage: python main.py run-job <job_name>")
            sys.exit(1)
        success = run_manual_job(sys.argv[2])
        sys.exit(0 if success else 1)

    # Setup and start scheduler
    logger.info("Starting CFO Dashboard Scheduler...")
    setup_jobs()

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped")
    except Exception as e:
        logger.error(f"Scheduler error: {e}")
        raise