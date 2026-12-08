#!/usr/bin/env python3
"""
CFO Dashboard - Variance Drivers Skill
Identifies top contributors to variance across dimensions using Cube.js
"""

import os
import sys
import logging
from typing import Callable, Dict, List, Any, Optional
from dataclasses import dataclass

sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))

from agent.tools.cubejs_client import CubeJSClient, QueryTemplates, create_cubejs_client
from agent.skills.query_cubes import QueryCubesSkill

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
class VarianceDriver:
    """Represents a variance driver"""
    dimension: str
    member: str
    actual: float
    budget: float
    forecast: float
    budget_variance: float
    forecast_variance: float
    budget_variance_pct: float
    forecast_variance_pct: float
    contribution_pct: float  # % of total variance
    rank: int


@dataclass
class VarianceAnalysisResult:
    """Result of variance driver analysis"""
    success: bool
    total_budget_variance: float
    total_forecast_variance: float
    drivers_by_dimension: Dict[str, List[VarianceDriver]]
    summary: str
    error: Optional[str] = None


class VarianceDriversSkill:
    """Skill for identifying variance drivers across dimensions using Cube.js"""

    DIM_ALIASES = {
        'Business Line': 'BusinessLine',
        'Distribution Channel': 'Channel',
        'Business Unit': 'BusinessUnit',
        'Account Manager': 'AccountManager',
        'Close Period': 'ClosePeriod',
        'Revenue Type': 'RevenueType',
        'Business Type': 'BusinessType',
        'Product Specialty': 'ProductSpecialty',
        'Market Specialty': 'MarketSpecialty',
        'Active Close': 'ActiveClose',
    }

    def __init__(
        self,
        client: Optional[CubeJSClient] = None,
        query_runner: Optional[Callable] = None,
    ):
        self.client = client or create_cubejs_client()
        self.query_skill = QueryCubesSkill(client=self.client)
        self.query_runner = query_runner

    def _query(self, question: str, query: Dict[str, Any]):
        if self.query_runner is not None:
            return self.query_runner(question, query)
        return self.query_skill.execute_query(query)

    def analyze_variance_drivers(
        self,
        cube: str = "Variance",
        close_period: str = "Current",
        business_line: str = None,
        country: str = None,
        top_n: int = 10,
        dimensions: List[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> VarianceAnalysisResult:
        """Analyze variance drivers across specified dimensions"""

        # Default dimensions to analyze (Cube.js dimension names)
        if dimensions is None:
            dimensions = [
                'BusinessLine', 'Country', 'Customer', 'Policy',
                'Product', 'Channel', 'Reinsurance'
            ]

        logger.info(f"Analyzing variance drivers for cube={cube}, period={close_period}")

        # Get overall totals first using a template query
        totals_query = self._build_totals_query(cube, business_line, country, fiscal_year)
        totals_result = self._query("Show total budget and forecast variance for the selected scope", totals_query)

        if not totals_result.success:
            return VarianceAnalysisResult(
                success=False,
                total_budget_variance=0,
                total_forecast_variance=0,
                drivers_by_dimension={},
                summary="Failed to get totals",
                error=totals_result.error
            )

        # Extract totals from first row
        total_budget_var = 0
        total_forecast_var = 0
        if totals_result.data:
            row = totals_result.data[0]
            # Find the variance columns (Cube.js uses measure names like "Variance.budgetVarPremium")
            for key, val in row.items():
                if 'budgetvar' in key.lower() and 'premium' in key.lower():
                    total_budget_var = float(val) if val else 0
                elif 'forecastvar' in key.lower() and 'premium' in key.lower():
                    total_forecast_var = float(val) if val else 0

        drivers_by_dimension = {}

        # Analyze each dimension
        for raw_dim in dimensions:
            dim = self.DIM_ALIASES.get(raw_dim, raw_dim)
            try:
                drivers = self._analyze_dimension(
                    cube=cube,
                    business_line=business_line,
                    country=country,
                    dimension=dim,
                    top_n=top_n,
                    total_budget_var=total_budget_var,
                    total_forecast_var=total_forecast_var,
                    fiscal_year=fiscal_year,
                )
                if drivers:
                    drivers_by_dimension[dim] = drivers
            except Exception as e:
                logger.warning(f"Failed to analyze dimension {dim}: {e}")
                continue

        # Generate summary
        summary = self._generate_summary(drivers_by_dimension, total_budget_var, total_forecast_var)

        return VarianceAnalysisResult(
            success=True,
            total_budget_variance=total_budget_var,
            total_forecast_variance=total_forecast_var,
            drivers_by_dimension=drivers_by_dimension,
            summary=summary
        )

    @staticmethod
    def _fiscal_year_filter(fiscal_year: Optional[int]) -> Dict[str, Any]:
        if fiscal_year is None:
            return {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
        return {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}

    def _build_totals_query(self, cube: str, business_line: str = None, country: str = None,
                            fiscal_year: Optional[int] = None) -> Dict[str, Any]:
        """Build Cube.js query for getting total variances"""
        query = {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.budgetPremium",
                f"{cube}.forecastPremium",
                f"{cube}.budgetVarPremium",
                f"{cube}.forecastVarPremium"
            ],
            "filters": [self._fiscal_year_filter(fiscal_year)]
        }

        if business_line:
            query["filters"].append({
                "member": "BusinessLine.businessLineName",
                "operator": "equals",
                "values": [business_line]
            })
        if country:
            query["filters"].append({
                "member": "Country.countryName",
                "operator": "equals",
                "values": [country]
            })

        return query

    def _analyze_dimension(
        self,
        cube: str,
        business_line: str,
        country: str,
        dimension: str,
        top_n: int,
        total_budget_var: float,
        total_forecast_var: float,
        fiscal_year: Optional[int] = None,
    ) -> List[VarianceDriver]:
        """Analyze variance drivers for a specific dimension using Cube.js"""

        # Map dimension names to Cube.js dimension references
        dim_mapping = {
            'BusinessLine': 'BusinessLine.businessLineName',
            'Country': 'Country.countryName',
            'Customer': 'Customer.customerName',
            'Policy': 'Policy.policyNumber',
            'Product': 'Product.productName',
            'Channel': 'Channel.channelName',
            'Reinsurance': 'Reinsurance.reinsurerName',
            'Company': 'Company.companyName',
            'BusinessUnit': 'BusinessUnit.buName',
            'Entity': 'Entity.entityName',
            'AccountManager': 'AccountManager.amName',
            'Office': 'Office.officeName',
            'Segment': 'Segment.segmentName',
            'Specialty': 'Specialty.specialtyName',
            'ProductSpecialty': 'ProductSpecialty.psName',
            'MarketSpecialty': 'MarketSpecialty.msName',
            'RevenueType': 'RevenueType.revenueTypeName',
            'BusinessType': 'BusinessType.businessTypeName',
            'ClosePeriod': 'ClosePeriod.periodCode',
            'Adjustment': 'Adjustment.adjustmentName',
            'Settled': 'Settled.settledName',
            'ActiveClose': 'ActiveClose.activeCloseName',
        }

        dim_member = dim_mapping.get(dimension)
        if not dim_member:
            logger.warning(f"Unknown dimension: {dimension}")
            return []

        # Build query for this dimension
        base_filters = [self._fiscal_year_filter(fiscal_year)]
        if business_line:
            base_filters.append({
                "member": "BusinessLine.businessLineName",
                "operator": "equals",
                "values": [business_line]
            })
        if country:
            base_filters.append({
                "member": "Country.countryName",
                "operator": "equals",
                "values": [country]
            })

        measures = [
            f"{cube}.actualPremium",
            f"{cube}.budgetPremium",
            f"{cube}.forecastPremium",
            f"{cube}.budgetVarPremium",
            f"{cube}.budgetVarPremiumPct",
            f"{cube}.forecastVarPremium",
            f"{cube}.forecastVarPremiumPct"
        ]

        rows_by_member: Dict[str, Dict[str, Any]] = {}
        for direction in ("desc", "asc"):
            query = {
                "measures": measures,
                "dimensions": [dim_member],
                "filters": base_filters,
                "order": {
                    f"{cube}.budgetVarPremium": direction
                },
                "limit": max(top_n * 2, 20)
            }
            sort_order = "largest to smallest" if direction == "desc" else "smallest to largest"
            result = self._query(
                f"Show budget variance by {dimension}, ordered from {sort_order}", query,
            )
            if result.success and result.data:
                for row in result.data:
                    member = row.get(dim_member)
                    if member and str(member) not in rows_by_member:
                        rows_by_member[str(member)] = row

        if not rows_by_member:
            return []

        # Sort by absolute budget variance descending so biggest drivers (positive or negative) rank first
        sorted_rows = sorted(
            rows_by_member.items(),
            key=lambda item: abs(float(item[1].get(f'{cube}.budgetVarPremium', 0) or 0)),
            reverse=True
        )

        drivers = []
        for rank, (member, row) in enumerate(sorted_rows[:top_n], 1):
            actual = float(row.get(f'{cube}.actualPremium', 0) or 0)
            budget = float(row.get(f'{cube}.budgetPremium', 0) or 0)
            forecast = float(row.get(f'{cube}.forecastPremium', 0) or 0)
            budget_var = float(row.get(f'{cube}.budgetVarPremium', 0) or 0)
            forecast_var = float(row.get(f'{cube}.forecastVarPremium', 0) or 0)
            pct_budget = float(row.get(f'{cube}.budgetVarPremiumPct', 0) or 0)
            pct_forecast = float(row.get(f'{cube}.forecastVarPremiumPct', 0) or 0)

            # Calculate contribution to total variance
            contrib_budget = (abs(budget_var) / abs(total_budget_var) * 100) if total_budget_var != 0 else 0
            contrib_forecast = (abs(forecast_var) / abs(total_forecast_var) * 100) if total_forecast_var != 0 else 0
            contribution_pct = round(max(contrib_budget, contrib_forecast), 2)

            driver = VarianceDriver(
                dimension=dimension,
                member=member,
                actual=actual,
                budget=budget,
                forecast=forecast,
                budget_variance=budget_var,
                forecast_variance=forecast_var,
                budget_variance_pct=pct_budget,
                forecast_variance_pct=pct_forecast,
                contribution_pct=contribution_pct,
                rank=rank
            )
            drivers.append(driver)

        return drivers

    def _generate_summary(
        self,
        drivers_by_dimension: Dict[str, List[VarianceDriver]],
        total_budget_var: float,
        total_forecast_var: float
    ) -> str:
        """Generate human-readable summary"""
        parts = [
            f"Total Budget Variance: ${total_budget_var:,.0f}",
            f"Total Forecast Variance: ${total_forecast_var:,.0f}"
        ]

        for dim, drivers in drivers_by_dimension.items():
            if drivers:
                top_driver = drivers[0]
                parts.append(
                    f"{dim}: Top driver is '{top_driver.member}' "
                    f"(Budget Var: ${top_driver.budget_variance:,.0f}, "
                    f"{top_driver.contribution_pct:.1f}% of total)"
                )

        return "; ".join(parts)

    def get_top_positive_negative_drivers(
        self,
        cube: str = "Variance",
        close_period: str = "Current",
        dimension: str = "Customer",
        top_n: int = 5
    ) -> Dict[str, List[VarianceDriver]]:
        """Get top positive and negative variance drivers"""

        analysis = self.analyze_variance_drivers(
            cube=cube,
            close_period=close_period,
            dimensions=[dimension],
            top_n=top_n * 2
        )

        if not analysis.success or dimension not in analysis.drivers_by_dimension:
            return {'positive': [], 'negative': []}

        drivers = analysis.drivers_by_dimension[dimension]

        positive = [d for d in drivers if d.budget_variance > 0][:top_n]
        negative = [d for d in drivers if d.budget_variance < 0][:top_n]

        return {'positive': positive, 'negative': negative}

    def analyze_by_business_line(self, cube: str = "Variance", close_period: str = "Current") -> Dict[str, Any]:
        """Analyze variance by business line"""

        analysis = self.analyze_variance_drivers(
            cube=cube,
            close_period=close_period,
            dimensions=['BusinessLine'],
            top_n=10
        )

        result = {
            'total_budget_variance': analysis.total_budget_variance,
            'total_forecast_variance': analysis.total_forecast_variance,
            'by_business_line': {}
        }

        if 'BusinessLine' in analysis.drivers_by_dimension:
            for driver in analysis.drivers_by_dimension['BusinessLine']:
                result['by_business_line'][driver.member] = {
                    'actual': driver.actual,
                    'budget': driver.budget,
                    'forecast': driver.forecast,
                    'budget_variance': driver.budget_variance,
                    'forecast_variance': driver.forecast_variance,
                    'budget_variance_pct': driver.budget_variance_pct,
                    'forecast_variance_pct': driver.forecast_variance_pct,
                    'contribution_pct': driver.contribution_pct
                }

        return result

    def analyze_by_geography(self, cube: str = "Variance", close_period: str = "Current") -> Dict[str, Any]:
        """Analyze variance by geography (country/region)"""

        analysis = self.analyze_variance_drivers(
            cube=cube,
            close_period=close_period,
            dimensions=['Country'],
            top_n=15
        )

        result = {
            'total_budget_variance': analysis.total_budget_variance,
            'total_forecast_variance': analysis.total_forecast_variance,
            'by_country': {}
        }

        if 'Country' in analysis.drivers_by_dimension:
            for driver in analysis.drivers_by_dimension['Country']:
                result['by_country'][driver.member] = {
                    'actual': driver.actual,
                    'budget': driver.budget,
                    'forecast': driver.forecast,
                    'budget_variance': driver.budget_variance,
                    'forecast_variance': driver.forecast_variance,
                    'budget_variance_pct': driver.budget_variance_pct,
                    'forecast_variance_pct': driver.forecast_variance_pct,
                    'contribution_pct': driver.contribution_pct
                }

        return result


# Tool functions for LangGraph
def analyze_variance_drivers_tool(
    cube: str = "Variance",
    close_period: str = "Current",
    business_line: str = None,
    country: str = None,
    top_n: int = 10
) -> Dict[str, Any]:
    """Tool for analyzing variance drivers"""
    skill = VarianceDriversSkill()
    result = skill.analyze_variance_drivers(
        cube=cube,
        close_period=close_period,
        business_line=business_line,
        country=country,
        top_n=top_n
    )

    # Convert to serializable format
    drivers_dict = {}
    for dim, drivers in result.drivers_by_dimension.items():
        drivers_dict[dim] = [
            {
                'dimension': d.dimension,
                'member': d.member,
                'actual': d.actual,
                'budget': d.budget,
                'forecast': d.forecast,
                'budget_variance': d.budget_variance,
                'forecast_variance': d.forecast_variance,
                'budget_variance_pct': d.budget_variance_pct,
                'forecast_variance_pct': d.forecast_variance_pct,
                'contribution_pct': d.contribution_pct,
                'rank': d.rank
            }
            for d in drivers
        ]

    return {
        'success': result.success,
        'total_budget_variance': result.total_budget_variance,
        'total_forecast_variance': result.total_forecast_variance,
        'drivers_by_dimension': drivers_dict,
        'summary': result.summary,
        'error': result.error
    }


def get_top_variance_drivers_tool(
    cube: str = "Variance",
    close_period: str = "Current",
    dimension: str = "Customer",
    top_n: int = 5
) -> Dict[str, Any]:
    """Tool for getting top positive/negative variance drivers"""
    skill = VarianceDriversSkill()
    result = skill.get_top_positive_negative_drivers(
        cube=cube,
        close_period=close_period,
        dimension=dimension,
        top_n=top_n
    )

    def driver_to_dict(d):
        return {
            'member': d.member,
            'actual': d.actual,
            'budget': d.budget,
            'forecast': d.forecast,
            'budget_variance': d.budget_variance,
            'forecast_variance': d.forecast_variance,
            'budget_variance_pct': d.budget_variance_pct,
            'forecast_variance_pct': d.forecast_variance_pct,
            'contribution_pct': d.contribution_pct,
            'rank': d.rank
        }

    return {
        'positive': [driver_to_dict(d) for d in result['positive']],
        'negative': [driver_to_dict(d) for d in result['negative']]
    }


if __name__ == '__main__':
    # Test the skill
    skill = VarianceDriversSkill()

    print("Testing variance drivers analysis...")
    result = skill.analyze_variance_drivers(top_n=5)

    print(f"Success: {result.success}")
    print(f"Summary: {result.summary}")
    print(f"Total Budget Variance: ${result.total_budget_variance:,.0f}")
    print(f"Total Forecast Variance: ${result.total_forecast_variance:,.0f}")

    for dim, drivers in result.drivers_by_dimension.items():
        print(f"\n{dim} (top 3):")
        for d in drivers[:3]:
            print(f"  {d.rank}. {d.member}: Budget Var=${d.budget_variance:,.0f} ({d.contribution_pct:.1f}%)")
