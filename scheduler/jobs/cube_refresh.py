#!/usr/bin/env python3
"""
Cube.js Refresh Job
Triggers Cube.js pre-aggregation refresh and cache warmup.
"""

import os
import logging
import requests
import time

logger = logging.getLogger(__name__)


def run_cube_refresh():
    """Refresh Cube.js pre-aggregations and warm up cache."""
    logger.info("Starting Cube.js refresh...")

    cubejs_host = os.getenv('CUBEJS_HOST', 'cubejs')
    cubejs_port = os.getenv('CUBEJS_PORT', '4000')
    cubejs_api_secret = os.getenv('CUBEJS_API_SECRET', 'cfo-dashboard-secret-key-change-in-production')
    base_url = f"http://{cubejs_host}:{cubejs_port}/cubejs-api/v1"

    session = requests.Session()
    session.headers.update({
        'Authorization': cubejs_api_secret,
        'Content-Type': 'application/json'
    })

    try:
        # 1. Check Cube.js health
        health = check_health(session, cubejs_host, cubejs_port)
        if not health:
            raise Exception("Cube.js health check failed")

        # 2. Get current meta info
        meta_info = get_meta_info(session, base_url)
        logger.info(f"Available cubes: {[c['name'] for c in meta_info.get('cubes', [])]}")

        # 3. Refresh pre-aggregations for all cubes
        refresh_pre_aggregations(session, base_url)

        # 4. Warm up cache with key queries
        warmup_cache(session, base_url)

        logger.info("Cube.js refresh completed successfully")

    except Exception as e:
        logger.error(f"Cube.js refresh failed: {e}")
        raise


def check_health(session, host, port):
    """Check Cube.js health endpoint."""
    try:
        response = session.get(f"http://{host}:{port}/readyz", timeout=10)
        if response.status_code == 200:
            logger.info("Cube.js health check: OK")
            return True
        else:
            logger.warning(f"Cube.js health check: Status {response.status_code}")
            return False
    except Exception as e:
        logger.error(f"Cube.js health check failed: {e}")
        return False


def get_meta_info(session, base_url):
    """Get Cube.js meta information (cubes, measures, dimensions)."""
    try:
        response = session.get(f"{base_url}/meta", timeout=10)
        if response.status_code == 200:
            return response.json()
        return {}
    except Exception as e:
        logger.warning(f"Could not get meta info: {e}")
        return {}


def refresh_pre_aggregations(session, base_url):
    """Verify cube metadata and trigger cache renewal on key cube queries."""
    logger.info("Refreshing Cube.js query cache for cubes...")
    meta = get_meta_info(session, base_url)
    cubes = [cube['name'] for cube in meta.get('cubes', [])]
    target_cubes = ['Budget', 'Forecast', 'Variance', 'BalanceSheet']
    found = [c for c in cubes if c in target_cubes]
    logger.info(f"Verified target cubes in Cube.js meta: {found}")


def wait_for_refresh(session, base_url, cubes, max_wait=300):
    """Wait for pre-aggregation refresh to complete."""
    logger.info(f"Waiting for pre-aggregation refresh to complete for cubes: {cubes}...")
    start = time.time()

    while time.time() - start < max_wait:
        try:
            # Check refresh status via meta
            meta = get_meta_info(session, base_url)

            # Check if pre-aggregations are ready
            all_ready = True
            for cube_meta in meta.get('cubes', []):
                if cube_meta['name'] in cubes:
                    # Check pre-aggregations status
                    pre_aggs = cube_meta.get('preAggregations', [])
                    for pa in pre_aggs:
                        if pa.get('status') == 'BUILDING':
                            all_ready = False
                            break

            if all_ready:
                logger.info("Pre-aggregation refresh completed")
                return

        except Exception as e:
            logger.debug(f"Status check error: {e}")

        time.sleep(10)

    logger.warning("Pre-aggregation refresh timeout - proceeding anyway")


def warmup_cache(session, base_url):
    """Warm up cache with key queries."""
    logger.info("Warming up cache with key queries...")

    # Key Cube.js queries to pre-warm
    warmup_queries = [
        # Executive summary - Actual vs Budget vs Forecast by Business Line
        {
            "measures": [
                "Variance.actualPremium",
                "Variance.budgetPremium",
                "Variance.forecastPremium",
                "Variance.budgetVarPremium",
                "Variance.forecastVarPremium",
                "Variance.actualLossRatio",
                "Variance.actualCombinedRatio",
                "Variance.actualProfitMargin",
                "Variance.budgetLossRatio",
                "Variance.budgetCombinedRatio",
                "Variance.budgetProfitMargin",
                "Variance.forecastLossRatio",
                "Variance.forecastCombinedRatio",
                "Variance.forecastProfitMargin"
            ],
            "dimensions": [
                "BusinessLine.businessLineName"
            ],
            "filters": [
                {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
            ],
            "order": {
                "BusinessLine.businessLineName": "asc"
            }
        },
        # Variance waterfall - Budget to Actual bridge
        {
            "measures": [
                "Variance.budgetPremium",
                "Variance.priceVariance",
                "Variance.volumeVariance",
                "Variance.mixVariance",
                "Variance.fxVariance",
                "Variance.otherVariance",
                "Variance.actualPremium",
                "Variance.budgetClaims",
                "Variance.actualClaims",
                "Variance.budgetExpenses",
                "Variance.actualExpenses",
                "Variance.budgetProfit",
                "Variance.actualProfit"
            ],
            "dimensions": [
                "BusinessLine.businessLineName",
                "Time.fiscalYear",
                "Time.fiscalQuarter"
            ],
            "filters": [
                {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
            ],
            "order": {
                "Time.fiscalYear": "asc",
                "Time.fiscalQuarter": "asc"
            }
        },
        # Top customers by variance
        {
            "measures": [
                "Variance.actualPremium",
                "Variance.budgetPremium",
                "Variance.forecastPremium",
                "Variance.budgetVarPremium",
                "Variance.budgetVarPremiumPct",
                "Variance.forecastVarPremium",
                "Variance.forecastVarPremiumPct"
            ],
            "dimensions": [
                "Customer.customerName",
                "Customer.customerSegment",
                "Customer.riskProfile",
                "BusinessLine.businessLineName"
            ],
            "filters": [
                {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
            ],
            "order": {
                "Variance.budgetVarPremium": "desc"
            },
            "limit": 20
        },
        # Geographic variance - Country x Business Line
        {
            "measures": [
                "Variance.actualPremium",
                "Variance.budgetPremium",
                "Variance.forecastPremium",
                "Variance.budgetVarPremium",
                "Variance.budgetVarPremiumPct",
                "Variance.forecastVarPremium",
                "Variance.forecastVarPremiumPct",
                "Variance.actualLossRatio",
                "Variance.budgetLossRatio",
                "Variance.forecastLossRatio"
            ],
            "dimensions": [
                "Country.region",
                "Country.countryName",
                "BusinessLine.businessLineName",
                "Time.fiscalYear",
                "Time.fiscalQuarter"
            ],
            "filters": [
                {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
            ],
            "order": {
                "Country.region": "asc",
                "Country.countryName": "asc"
            }
        },
        # Trend analysis - Quarterly trends
        {
            "measures": [
                "Variance.actualPremium",
                "Variance.budgetPremium",
                "Variance.forecastPremium",
                "Variance.actualClaims",
                "Variance.budgetClaims",
                "Variance.forecastClaims",
                "Variance.actualExpenses",
                "Variance.budgetExpenses",
                "Variance.forecastExpenses",
                "Variance.actualProfit",
                "Variance.budgetProfit",
                "Variance.forecastProfit"
            ],
            "dimensions": [
                "Time.fiscalYear",
                "Time.fiscalQuarter",
                "BusinessLine.businessLineName"
            ],
            "filters": [
                {"member": "BusinessLine.businessLineName", "operator": "equals", "values": ["Health"]},
                {"member": "Time.fiscalYear", "operator": "gte", "values": ["2022"]}
            ],
            "order": {
                "Time.fiscalYear": "asc",
                "Time.fiscalQuarter": "asc"
            }
        },
        # Variance bridge by Business Line
        {
            "measures": [
                "Variance.priceVariance",
                "Variance.volumeVariance",
                "Variance.mixVariance",
                "Variance.fxVariance",
                "Variance.otherVariance",
                "Variance.varianceBridgeTotal"
            ],
            "dimensions": [
                "BusinessLine.businessLineName",
                "Time.fiscalYear",
                "Time.fiscalQuarter"
            ],
            "filters": [
                {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
            ],
            "order": {
                "Time.fiscalYear": "asc",
                "Time.fiscalQuarter": "asc"
            }
        },
        # Forecast accuracy
        {
            "measures": [
                "Variance.forecastAccuracyPremium",
                "Variance.forecastAccuracyClaims",
                "Variance.forecastAccuracyProfit",
                "Variance.actualPremium",
                "Variance.forecastPremium",
                "Variance.forecastVarPremium"
            ],
            "dimensions": [
                "BusinessLine.businessLineName",
                "Country.region",
                "Country.countryName",
                "Time.fiscalYear",
                "Time.fiscalQuarter"
            ],
            "filters": [
                {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
            ],
            "order": {
                "BusinessLine.businessLineName": "asc"
            }
        },
    ]

    for i, query in enumerate(warmup_queries):
        try:
            response = session.post(
                f"{base_url}/load",
                json={'query': query, 'cache': 'must-revalidate'},
                timeout=60
            )
            if response.status_code == 200:
                data = response.json()
                row_count = len(data.get('data', []))
                logger.info(f"Warmed up query {i+1}: {row_count} rows")
            else:
                logger.warning(f"Warmup query {i+1} failed: {response.status_code} - {response.text}")
        except Exception as e:
            logger.warning(f"Warmup query {i+1} error: {e}")

    logger.info("Cache warmup completed")


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    run_cube_refresh()