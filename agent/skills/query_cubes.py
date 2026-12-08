#!/usr/bin/env python3
"""
CFO Dashboard - Query Cubes Skill
Executes Cube.js JSON queries and returns structured results
"""

import os
import sys
import json
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))

from agent.tools.cubejs_client import CubeJSClient, QueryTemplates, create_cubejs_client

load_dotenv = None
try:
    from dotenv import load_dotenv
except ImportError:
    pass

if load_dotenv:
    load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class QueryResult:
    """Structured query result for the agent"""
    success: bool
    summary: str
    data: List[Dict[str, Any]]
    columns: List[str]
    row_count: int
    execution_time_ms: float
    query: Dict[str, Any]
    error: Optional[str] = None


class QueryCubesSkill:
    """Skill for executing Cube.js JSON queries"""

    def __init__(self, client: Optional[CubeJSClient] = None):
        self.client = client or create_cubejs_client()
        if client is None:
            self._verify_connection()

    def _verify_connection(self):
        """Verify Cube.js connection on initialization"""
        if not self.client.test_connection():
            logger.warning("Cube.js connection test failed - queries may not work")
        else:
            logger.info("Cube.js connection verified")

    def execute_query(self, query: Dict[str, Any]) -> QueryResult:
        """Execute a Cube.js JSON query and return structured result"""
        logger.info(f"Executing Cube.js query: {json.dumps(query)[:100]}...")

        result = self.client.execute_query(query)

        if result.success:
            summary = self._generate_summary(result)
            return QueryResult(
                success=True,
                summary=summary,
                data=result.data or [],
                columns=result.columns or [],
                row_count=result.row_count,
                execution_time_ms=result.execution_time_ms,
                query=result.query
            )
        else:
            return QueryResult(
                success=False,
                summary=f"Query failed: {result.error}",
                data=[],
                columns=[],
                row_count=0,
                execution_time_ms=result.execution_time_ms,
                query=result.query,
                error=result.error
            )

    def execute_mdx(self, mdx: str, cube: str = None, use_xmla: bool = False) -> QueryResult:
        """MDX not supported in Cube.js - convert to JSON query if possible"""
        logger.warning("MDX queries not directly supported in Cube.js")
        return QueryResult(
            success=False,
            summary="MDX not supported in Cube.js. Use JSON query format.",
            data=[],
            columns=[],
            row_count=0,
            execution_time_ms=0,
            query={},
            error="MDX queries not supported. Use Cube.js JSON query format."
        )

    def _generate_summary(self, result) -> str:
        """Generate human-readable summary of query results"""
        if not result.data:
            return "Query returned no data"

        row_count = len(result.data)
        col_count = len(result.columns) if result.columns else 0

        # Try to identify key metrics
        numeric_cols = []
        for col in result.columns or []:
            # Check if column has numeric data
            sample_values = [row.get(col) for row in result.data[:5] if row.get(col) is not None]
            if sample_values:
                try:
                    [float(v) for v in sample_values if v]
                    numeric_cols.append(col)
                except (ValueError, TypeError):
                    pass

        summary_parts = [f"Returned {row_count} rows with {col_count} columns"]

        if numeric_cols:
            # Aggregate across ALL returned rows (never truncate) for exact grounded summary
            for col in numeric_cols[:4]:
                values = [float(row.get(col, 0)) for row in result.data if row.get(col) is not None]
                if values:
                    total = sum(values)
                    avg = total / len(values)
                    summary_parts.append(f"{col}: total={total:,.2f}, avg={avg:,.2f}")

        return "; ".join(summary_parts)

    def execute_template(self, template_name: str, **params) -> QueryResult:
        """Execute a pre-built query template"""
        templates = {
            'executive_summary': QueryTemplates.executive_summary,
            'variance_waterfall': QueryTemplates.variance_waterfall,
            'top_customers_by_variance': QueryTemplates.top_customers_by_variance,
            'geographic_variance': QueryTemplates.geographic_variance,
            'trend_analysis': QueryTemplates.trend_analysis,
            'policy_drill_through': QueryTemplates.policy_drill_through,
            'variance_bridge_by_dimension': QueryTemplates.variance_bridge_by_dimension,
            'forecast_accuracy': QueryTemplates.forecast_accuracy,
        }

        if template_name not in templates:
            return QueryResult(
                success=False,
                summary=f"Unknown template: {template_name}",
                data=[],
                columns=[],
                row_count=0,
                execution_time_ms=0,
                query={},
                error=f"Template '{template_name}' not found. Available: {list(templates.keys())}"
            )

        query = templates[template_name](**params)
        return self.execute_query(query)

    def get_cube_metadata(self, cube: str) -> Dict:
        """Get cube metadata"""
        return self.client.get_cube_metadata(cube)

    def list_cubes(self) -> List[str]:
        """List available cubes"""
        return self.client.list_cubes()


# Tool function for LangGraph
def query_cubes_tool(query: Dict[str, Any]) -> Dict[str, Any]:
    """Tool function for executing Cube.js JSON queries"""
    skill = QueryCubesSkill()
    result = skill.execute_query(query)

    return {
        'success': result.success,
        'summary': result.summary,
        'data': result.data,
        'columns': result.columns,
        'row_count': result.row_count,
        'execution_time_ms': result.execution_time_ms,
        'query': result.query,
        'error': result.error
    }


def query_template_tool(template_name: str, **params) -> Dict[str, Any]:
    """Tool function for executing query templates"""
    skill = QueryCubesSkill()
    result = skill.execute_template(template_name, **params)

    return {
        'success': result.success,
        'summary': result.summary,
        'data': result.data,
        'columns': result.columns,
        'row_count': result.row_count,
        'execution_time_ms': result.execution_time_ms,
        'query': result.query,
        'error': result.error
    }


if __name__ == '__main__':
    # Test the skill
    skill = QueryCubesSkill()

    print("Available cubes:", skill.list_cubes())

    # Test executive summary template
    result = skill.execute_template('executive_summary')
    print(f"Success: {result.success}")
    print(f"Summary: {result.summary}")
    print(f"Rows: {result.row_count}")
    print(f"Columns: {result.columns}")
    if result.data:
        print(f"Sample data: {result.data[:2]}")