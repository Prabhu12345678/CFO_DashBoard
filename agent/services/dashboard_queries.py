"""Single-file deterministic Cube.js query registry for all CFO Dashboard screens and Simulator.

Every dashboard screen and the CFO Quantum Scenario Simulator resolves its Cube.js
queries here by passing filter/grouping variables (e.g. `cube`, `granularity`,
`business_line`, `country`, `fiscal_year`, `dimension`, `top_n`, `limit`).
None of these queries go through the Five-Pillar Ask AI path.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

from agent.tools.cubejs_client import QueryTemplates


class DashboardQueries:
    """Centralized, parameterized deterministic Cube.js queries for all dashboard screens."""

    # --- Core Analytical Screens ---
    @staticmethod
    def executive_summary(*, cube: str = "Variance", fiscal_year: Optional[int] = None) -> Dict[str, Any]:
        return QueryTemplates.executive_summary(cube=cube, fiscal_year=fiscal_year)

    @staticmethod
    def variance_waterfall(*, cube: str = "Variance", business_line: Optional[str] = None) -> Dict[str, Any]:
        query = QueryTemplates.variance_waterfall(cube=cube)
        if business_line and business_line.lower() != "all":
            query.setdefault("filters", []).append({
                "member": "BusinessLine.businessLineName",
                "operator": "equals",
                "values": [business_line],
            })
        return query

    @staticmethod
    def top_customers_by_variance(
        *, cube: str = "Variance", top_n: int = 20, business_line: Optional[str] = None
    ) -> Dict[str, Any]:
        query = QueryTemplates.top_customers_by_variance(cube=cube, top_n=top_n)
        if business_line and business_line.lower() != "all":
            query.setdefault("filters", []).append({
                "member": "BusinessLine.businessLineName",
                "operator": "equals",
                "values": [business_line],
            })
        return query

    @staticmethod
    def geographic_variance(*, cube: str = "Variance") -> Dict[str, Any]:
        return QueryTemplates.geographic_variance(cube=cube)

    @staticmethod
    def trend_analysis(
        *,
        cube: str = "Variance",
        business_line: str = "All",
        granularity: str = "quarterly",
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        return QueryTemplates.trend_analysis(
            cube=cube,
            business_line=business_line,
            granularity=granularity,
            country=country,
            fiscal_year=fiscal_year,
        )

    @staticmethod
    def policy_drill_through(
        *,
        cube: str = "Variance",
        policy_number: Optional[str] = None,
        business_line: Optional[str] = None,
        country: Optional[str] = None,
        customer: Optional[str] = None,
        status: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        fiscal_quarter: Optional[int] = None,
        fiscal_half_year: Optional[int] = None,
        year_month: Optional[str] = None,
        date_value: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        return QueryTemplates.policy_drill_through(
            cube=cube,
            policy_number=policy_number,
            business_line=business_line,
            status=status,
            country=country,
            customer=customer,
            fiscal_year=fiscal_year,
            fiscal_quarter=fiscal_quarter,
            fiscal_half_year=fiscal_half_year,
            year_month=year_month,
            date_value=date_value,
            limit=limit,
        )

    @staticmethod
    def variance_bridge_by_dimension(*, dimension: str = "BusinessLine", cube: str = "Variance") -> Dict[str, Any]:
        return QueryTemplates.variance_bridge_by_dimension(dimension=dimension, cube=cube)

    @staticmethod
    def forecast_accuracy(*, cube: str = "Variance", business_line: Optional[str] = None) -> Dict[str, Any]:
        return QueryTemplates.forecast_accuracy(cube=cube, business_line=business_line)

    @staticmethod
    def enterprise_revenue_components(
        *, dimension: str = "BusinessLine", fiscal_year: Optional[int] = None
    ) -> Dict[str, Any]:
        return QueryTemplates.enterprise_revenue_components(dimension=dimension, fiscal_year=fiscal_year)

    @staticmethod
    def budget_buildup_bridge(
        *, dimension: str = "BusinessLine", fiscal_year: Optional[int] = None
    ) -> Dict[str, Any]:
        return QueryTemplates.budget_buildup_bridge(dimension=dimension, fiscal_year=fiscal_year)

    @staticmethod
    def timeseries_analysis(
        *,
        granularity: str = "quarterly",
        business_line: Optional[str] = None,
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        return QueryTemplates.timeseries_analysis(
            granularity=granularity,
            business_line=business_line,
            country=country,
            fiscal_year=fiscal_year,
        )

    @staticmethod
    def balance_sheet_analysis(
        *,
        granularity: str = "quarterly",
        business_line: Optional[str] = None,
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        return QueryTemplates.balance_sheet_analysis(
            granularity=granularity,
            business_line=business_line,
            country=country,
            fiscal_year=fiscal_year,
        )

    @staticmethod
    def balance_sheet_snapshot(
        *,
        business_line: Optional[str] = None,
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        group_by_business_line: bool = False,
    ) -> Dict[str, Any]:
        return QueryTemplates.balance_sheet_snapshot(
            business_line=business_line,
            country=country,
            fiscal_year=fiscal_year,
            group_by_business_line=group_by_business_line,
        )

    @staticmethod
    def drill_down(
        *,
        cube: str = "Variance",
        policy_number: Optional[str] = None,
        business_line: Optional[str] = None,
        status: Optional[str] = None,
        country: Optional[str] = None,
        customer: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        fiscal_quarter: Optional[int] = None,
        fiscal_half_year: Optional[int] = None,
        year_month: Optional[str] = None,
        date_value: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        return QueryTemplates.drill_down(
            cube=cube,
            policy_number=policy_number,
            business_line=business_line,
            status=status,
            country=country,
            customer=customer,
            fiscal_year=fiscal_year,
            fiscal_quarter=fiscal_quarter,
            fiscal_half_year=fiscal_half_year,
            year_month=year_month,
            date_value=date_value,
            limit=limit,
        )

    # --- Enterprise Explorer Screen ---
    @staticmethod
    def enterprise_revenue_totals(*, fiscal_year: Optional[int] = None) -> Dict[str, Any]:
        query: Dict[str, Any] = {
            "measures": [
                "Variance.actual",
                "Variance.priorYear",
                "Variance.priorYearVariance",
                "Variance.invoiced",
                "Variance.provisions",
                "Variance.issued",
                "Variance.periodRevenue",
                "Variance.adHoc",
                "Variance.cessions",
                "Variance.received",
                "Variance.ceded",
                "Variance.deferrals",
                "Variance.allocation",
                "Variance.outstanding",
                "Variance.provisionReversal",
                "Variance.netCancellation",
            ],
            "dimensions": [],
        }
        if fiscal_year is not None:
            query["filters"] = [{"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}]
        return query

    @staticmethod
    def enterprise_loss_reasons(*, fiscal_year: Optional[int] = None, limit: int = 15) -> Dict[str, Any]:
        query: Dict[str, Any] = {
            "measures": [
                "Budget.netLoss",
                "Budget.startingBudget",
                "Budget.totalBudget",
                "Budget.recordCount",
            ],
            "dimensions": ["LossReason.lossReasonName", "LossReason.lossCategory"],
            "order": {"Budget.netLoss": "asc"},
            "limit": limit,
        }
        if fiscal_year is not None:
            query["filters"] = [{"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}]
        return query

    @staticmethod
    def enterprise_close_periods(*, limit: int = 24) -> Dict[str, Any]:
        return {
            "measures": ["Variance.actual", "Variance.budgetVarPremium", "Variance.recordCount"],
            "dimensions": [
                "ClosePeriod.periodCode",
                "ClosePeriod.periodName",
                "ClosePeriod.status",
                "ClosePeriod.isCurrent",
            ],
            "order": {"ClosePeriod.periodCode": "asc"},
            "limit": limit,
        }

    @staticmethod
    def enterprise_budget_versions(*, limit: int = 15) -> Dict[str, Any]:
        return {
            "measures": ["BudgetVersion.recordCount"],
            "dimensions": [
                "BudgetVersion.versionCode",
                "BudgetVersion.versionName",
                "BudgetVersion.fiscalYear",
                "BudgetVersion.versionType",
                "BudgetVersion.status",
            ],
            "limit": limit,
        }

    @staticmethod
    def enterprise_forecast_versions(*, limit: int = 15) -> Dict[str, Any]:
        return {
            "measures": ["ForecastVersion.recordCount"],
            "dimensions": [
                "ForecastVersion.versionCode",
                "ForecastVersion.versionName",
                "ForecastVersion.fiscalYear",
                "ForecastVersion.forecastMonth",
                "ForecastVersion.versionType",
                "ForecastVersion.status",
            ],
            "limit": limit,
        }

    @staticmethod
    def enterprise_etl_batches(*, limit: int = 15) -> Dict[str, Any]:
        return {
            "measures": [
                "EtlBatchLog.batchCount",
                "EtlBatchLog.totalRecordsProcessed",
                "EtlBatchLog.totalRecordsUpdated",
            ],
            "dimensions": [
                "EtlBatchLog.batchType",
                "EtlBatchLog.status",
                "EtlBatchLog.triggeredBy",
                "EtlBatchLog.startTime",
            ],
            "order": {"EtlBatchLog.startTime": "desc"},
            "limit": limit,
        }

    # --- CFO Quantum Scenario Simulator ---
    @staticmethod
    def simulation_pnl(
        *,
        granularity: str = "quarterly",
        business_line: Optional[str] = None,
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        norm_gran = QueryTemplates.normalize_granularity(granularity)
        query = QueryTemplates.trend_analysis(
            cube="Variance",
            business_line=business_line or "All",
            granularity=norm_gran,
            country=country,
            fiscal_year=fiscal_year,
        )
        if "Currency.currencyCode" not in query.get("dimensions", []):
            query.setdefault("dimensions", []).append("Currency.currencyCode")
        return query

    @staticmethod
    def simulation_balance_sheet(
        *,
        business_line: Optional[str] = None,
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        return QueryTemplates.balance_sheet_snapshot(
            business_line=business_line,
            country=country,
            fiscal_year=fiscal_year,
            group_by_business_line=True,
        )


def get_dashboard_query(name: str, **variables: Any) -> Dict[str, Any]:
    """Resolve a named deterministic Cube query from `DashboardQueries` using supplied variables."""
    builder: Optional[Callable[..., Dict[str, Any]]] = getattr(DashboardQueries, name, None)
    if builder is None or not callable(builder):
        raise KeyError(f"Unknown dashboard query '{name}'")
    return builder(**variables)
