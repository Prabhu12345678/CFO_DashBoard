#!/usr/bin/env python3
"""
AI Analysis Job
Runs automated AI-powered variance analysis and generates insights.
"""

import os
import logging
import requests
import json
from datetime import date

logger = logging.getLogger(__name__)


def run_ai_analysis():
    """Run AI-powered variance analysis."""
    logger.info("Starting AI variance analysis...")

    agent_host = os.getenv('AGENT_HOST', 'agent-api')
    agent_port = os.getenv('AGENT_PORT', '8000')
    base_url = f"http://{agent_host}:{agent_port}"

    try:
        # 1. Check agent health
        health = check_agent_health(base_url)
        if not health:
            raise Exception("Agent API health check failed")

        # 2. Run variance driver analysis
        variance_results = run_variance_driver_analysis(base_url)

        # 3. Run business line analysis
        bl_results = run_business_line_analysis(base_url)

        # 4. Run geographic analysis
        geo_results = run_geographic_analysis(base_url)

        # 5. Generate executive summary
        summary = generate_executive_summary(base_url, variance_results, bl_results, geo_results)

        # 6. Store insights (could write to database or file)
        store_insights(summary)

        logger.info("AI analysis completed successfully")
        return summary

    except Exception as e:
        logger.error(f"AI analysis failed: {e}")
        raise


def check_agent_health(base_url):
    """Check agent API health."""
    try:
        response = requests.get(f"{base_url}/health", timeout=10)
        if response.status_code == 200:
            data = response.json()
            logger.info(f"Agent health: {data.get('status')}, Cube.js: {data.get('cubejs_connected')}")
            return data.get('status') == 'healthy'
        return False
    except Exception as e:
        logger.error(f"Agent health check failed: {e}")
        return False


def run_variance_driver_analysis(base_url):
    """Run variance driver analysis across all dimensions."""
    logger.info("Running variance driver analysis...")

    try:
        response = requests.post(
            f"{base_url}/analysis/variance-drivers",
            json={
                "cube": "Variance",
                "dimensions": [
                    "BusinessLine", "Country", "Customer", "Product", "Channel", "Reinsurance"
                ],
                "top_n": 10
            },
            timeout=60
        )

        if response.status_code == 200:
            data = response.json()
            logger.info(f"Variance driver analysis completed: {len(data.get('drivers_by_dimension', {}))} dimensions analyzed")
            return data
        else:
            logger.error(f"Variance driver analysis failed: {response.status_code} - {response.text}")
            return {}
    except Exception as e:
        logger.error(f"Variance driver analysis error: {e}")
        return {}


def run_business_line_analysis(base_url):
    """Run analysis for business lines."""
    logger.info("Running business line analysis...")
    try:
        response = requests.get(f"{base_url}/analysis/business-line", timeout=30)
        if response.status_code == 200:
            data = response.json()
            logger.info("Business line analysis completed")
            return data
        logger.warning(f"Business line analysis failed: {response.status_code}")
        return {}
    except Exception as e:
        logger.warning(f"Business line analysis error: {e}")
        return {}


def run_geographic_analysis(base_url):
    """Run geographic variance analysis."""
    logger.info("Running geographic analysis...")

    try:
        response = requests.get(f"{base_url}/analysis/geography", timeout=30)

        if response.status_code == 200:
            data = response.json()
            logger.info("Geographic analysis completed")
            return data
        else:
            logger.error(f"Geographic analysis failed: {response.status_code}")
            return {}
    except Exception as e:
        logger.error(f"Geographic analysis error: {e}")
        return {}


def generate_executive_summary(base_url, variance_results, bl_results, geo_results):
    """Generate executive summary using natural language query."""
    logger.info("Generating executive summary...")

    # Build context for the summary
    today = date.today()
    fiscal_year = today.year if today.month >= 10 else today.year - 1

    # Get key metrics from variance results
    total_budget_var = variance_results.get('total_budget_variance', 0)
    total_forecast_var = variance_results.get('total_forecast_variance', 0)

    # Top drivers
    top_drivers = []
    for dim, drivers in variance_results.get('drivers_by_dimension', {}).items():
        for d in drivers[:3]:
            top_drivers.append(f"{dim}: {d['member']} (${d['budget_variance']:,.0f})")

    try:
        response = requests.get(f"{base_url}/analysis/insights?refresh=true", timeout=60)
        if response.status_code == 200:
            insights = response.json()
            insights["top_drivers_detail"] = top_drivers[:10]
            insights["business_line_results"] = bl_results
            insights["geographic_results"] = geo_results
            logger.info("Grounded executive summary generated from live cubes")
            return insights
        logger.error(f"Executive summary generation failed: {response.status_code}")
        return generate_fallback_summary(fiscal_year, total_budget_var, total_forecast_var, top_drivers)
    except Exception as e:
        logger.error(f"Executive summary error: {e}")
        return generate_fallback_summary(fiscal_year, total_budget_var, total_forecast_var, top_drivers)


def generate_fallback_summary(fiscal_year, budget_var, forecast_var, top_drivers):
    """Generate a basic summary if AI is unavailable."""
    status = "On Track" if budget_var >= 0 else "At Risk" if budget_var > -50_000_000 else "Off Track"

    return {
        'fiscal_year': fiscal_year,
        'generated_at': date.today().isoformat(),
        'total_budget_variance': budget_var,
        'total_forecast_variance': forecast_var,
        'top_drivers': top_drivers[:10],
        'overall_status': status,
        'executive_summary': f"""
        FY{fiscal_year} Performance Summary:
        Overall Status: {status}
        Budget Variance: ${budget_var:,.0f} ({'favorable' if budget_var >= 0 else 'unfavorable'})
        Forecast Variance: ${forecast_var:,.0f} ({'favorable' if forecast_var >= 0 else 'unfavorable'})

        Key Drivers: {', '.join(top_drivers[:5])}

        Recommendations: Review top negative variance drivers, assess forecast accuracy,
        consider repricing for underperforming segments.
        """
    }


def store_insights(summary):
    """Store AI insights for later retrieval."""
    logger.info("Storing AI insights...")

    os.makedirs('/app/data/insights', exist_ok=True)

    filename = f"/app/data/insights/ai_insights_{summary['fiscal_year']}_{summary['generated_at']}.json"
    with open(filename, 'w') as f:
        json.dump(summary, f, indent=2, default=str)
    with open('/app/data/insights/ai_insights_latest.json', 'w') as f:
        json.dump(summary, f, indent=2, default=str)
    logger.info(f"Stored AI insights to {filename}")


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    run_ai_analysis()