#!/usr/bin/env python3
"""
Cube.js Client for CFO Dashboard
Replaces icCube client with open-source Cube.js REST API
"""

import base64
import hashlib
import hmac
import os
import logging
import requests
import json
import time
from uuid import uuid4
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

REVENUE_COMPONENTS = {
    "invoiced": "Invoiced",
    "issued": "Issued",
    "periodRevenue": "Period revenue",
    "received": "Received",
    "provisions": "Provisions",
    "adHoc": "Ad hoc",
    "deferrals": "Deferrals",
    "allocation": "Allocation",
    "outstanding": "Outstanding",
    "provisionReversal": "Provision reversal",
    "netCancellation": "Net cancellation",
    "cessions": "Cessions",
    "ceded": "Ceded",
}


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def sign_cube_jwt(
    security_context: Dict[str, Any],
    api_secret: str,
    expires_in_seconds: int = 3600,
) -> str:
    """Create an HS256-signed JWT carrying Cube.js securityContext claims."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = dict(security_context or {})
    payload.setdefault("iat", now)
    payload.setdefault("exp", now + expires_in_seconds)

    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(api_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


@dataclass
class QueryResult:
    """Result of a Cube.js query"""
    success: bool
    summary: str
    data: List[Dict[str, Any]]
    columns: List[str]
    row_count: int
    execution_time_ms: float
    query: Dict[str, Any]
    error: Optional[str] = None

    def table_pivot(self) -> List[Dict[str, Any]]:
        """Return deterministic tabular result rows (equivalent to resultSet.tablePivot())."""
        return [dict(row) for row in (self.data or [])]


class CubeJSClient:
    """Client for Cube.js REST API with JWT securityContext propagation."""

    def __init__(self, config: Dict[str, Any]):
        self.host = config.get('host', 'localhost')
        self.port = config.get('port', 4000)
        self.api_secret = config.get('api_secret', 'cfo-dashboard-secret-key-change-in-production')
        self.auth_token: Optional[str] = config.get('auth_token')
        self.security_context: Optional[Dict[str, Any]] = config.get('security_context')
        self.base_url = f"http://{self.host}:{self.port}"
        self.session = requests.Session()
        self.session.headers.update({
            'Authorization': self._resolve_authorization(),
            'Content-Type': 'application/json'
        })
        self._cubes_cache = None

    def _resolve_authorization(
        self,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        token = auth_token or self.auth_token
        if token:
            raw = token.strip()
            return raw if raw.lower().startswith("bearer ") else f"Bearer {raw}"
        ctx = security_context if security_context is not None else self.security_context
        if ctx:
            return f"Bearer {sign_cube_jwt(ctx, self.api_secret)}"
        return self.api_secret

    def with_security_context(
        self,
        security_context: Optional[Dict[str, Any]] = None,
        auth_token: Optional[str] = None,
    ) -> "CubeJSClient":
        """Create a scoped client propagating the requesting user's JWT / securityContext."""
        return CubeJSClient({
            "host": self.host,
            "port": self.port,
            "api_secret": self.api_secret,
            "auth_token": auth_token,
            "security_context": security_context,
        })

    def test_connection(self) -> bool:
        """Test connection to Cube.js"""
        try:
            response = self.session.get(f"{self.base_url}/readyz", timeout=10)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"Cube.js connection test failed: {e}")
            return False

    def _request(
        self,
        endpoint: str,
        method: str = 'GET',
        json_data: Dict = None,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
        request_id: Optional[str] = None,
    ) -> Dict:
        """Make HTTP request to Cube.js API"""
        url = f"{self.base_url}{endpoint}"
        headers = {
            'Authorization': self._resolve_authorization(auth_token=auth_token, security_context=security_context),
            'Content-Type': 'application/json',
        }
        if request_id:
            headers["x-request-id"] = request_id
        try:
            if method == 'GET':
                response = self.session.get(url, headers=headers, timeout=timeout or 60)
            elif method == 'POST':
                response = self.session.post(url, headers=headers, json=json_data, timeout=timeout or 120)
            else:
                raise ValueError(f"Unsupported method: {method}")

            if not response.ok:
                err_detail = response.text
                try:
                    err_json = response.json()
                    if isinstance(err_json, dict) and err_json.get("error"):
                        err_detail = str(err_json["error"])
                except Exception:
                    pass
                raise requests.exceptions.HTTPError(
                    f"{response.status_code} {response.reason}: {err_detail}",
                    response=response,
                )
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Cube.js request failed: {e}")
            raise

    def get_meta(
        self,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Fetch raw Cube.js metadata from /cubejs-api/v1/meta (equivalent to cubeApi.meta())."""
        return self._request(
            '/cubejs-api/v1/meta',
            method='GET',
            auth_token=auth_token,
            security_context=security_context,
        )

    def get_sql(
        self,
        query: Dict[str, Any],
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Dry-run compile a Cube.js query via POST /cubejs-api/v1/sql without hitting the warehouse."""
        return self._request(
            '/cubejs-api/v1/sql',
            method='POST',
            json_data={'query': query},
            auth_token=auth_token,
            security_context=security_context,
        )

    def list_cubes(self) -> List[str]:
        """List available cubes from Cube.js meta API"""
        try:
            meta = self.get_meta()
            return [cube['name'] for cube in meta.get('cubes', [])]
        except Exception as e:
            logger.error(f"Failed to list cubes: {e}")
            return []

    def get_cube_metadata(self, cube_name: str) -> Optional[Dict]:
        """Get cube metadata (dimensions, measures)"""
        try:
            meta = self.get_meta()
            for cube in meta.get('cubes', []):
                if cube['name'] == cube_name:
                    return cube
            return None
        except Exception as e:
            logger.error(f"Failed to get cube metadata: {e}")
            return None

    def load(
        self,
        query: Dict[str, Any],
        cache: Optional[str] = None,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> QueryResult:
        """Execute a Cube.js query via /cubejs-api/v1/load (equivalent to cubeApi.load())."""
        start_time = time.time()
        try:
            payload: Dict[str, Any] = {'query': query}
            if cache:
                payload['cache'] = cache
            request_id = uuid4().hex
            deadline = time.monotonic() + 120
            attempt = 1
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Cube is still processing the query. Try a narrower period or breakdown.")
                result = self._request(
                    '/cubejs-api/v1/load',
                    method='POST',
                    json_data=payload,
                    auth_token=auth_token,
                    security_context=security_context,
                    timeout=remaining,
                    request_id=f"{request_id}-span-{attempt}",
                )
                if result.get("error") != "Continue wait":
                    break
                attempt += 1
                time.sleep(min(0.2, max(0.0, deadline - time.monotonic())))

            execution_time = (time.time() - start_time) * 1000

            # Parse Cube.js response format
            if result.get("error") or not isinstance(result.get("data"), list):
                raise ValueError(result.get("error") or "Cube returned an invalid data response")
            data = result["data"]
            columns = []

            # Extract column names from query measures/dimensions
            if 'measures' in query:
                columns.extend(query['measures'])
            if 'dimensions' in query:
                columns.extend(query['dimensions'])
            if 'timeDimensions' in query:
                for td in query['timeDimensions']:
                    columns.append(td['dimension'])

            return QueryResult(
                success=True,
                summary=f"Query returned {len(data)} rows",
                data=data,
                columns=columns,
                row_count=len(data),
                execution_time_ms=execution_time,
                query=query
            )
        except Exception as e:
            execution_time = (time.time() - start_time) * 1000
            return QueryResult(
                success=False,
                summary="Query failed",
                data=[],
                columns=[],
                row_count=0,
                execution_time_ms=execution_time,
                query=query,
                error=str(e)
            )

    def execute_query(
        self,
        query: Dict[str, Any],
        cache: Optional[str] = None,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> QueryResult:
        """Execute a Cube.js query (JSON format)"""
        return self.load(
            query=query,
            cache=cache,
            auth_token=auth_token,
            security_context=security_context,
        )

    def execute_mdx(self, mdx: str, cube: str = None) -> QueryResult:
        """Execute MDX query - not directly supported in Cube.js, convert to JSON query"""
        # Cube.js doesn't support MDX natively
        # This is a placeholder - would need MDX to Cube.js query translation
        logger.warning("MDX queries not directly supported in Cube.js. Use JSON query format.")
        return QueryResult(
            success=False,
            summary="MDX not supported in Cube.js",
            data=[],
            columns=[],
            row_count=0,
            execution_time_ms=0,
            query={},
            error="MDX queries not supported. Use Cube.js JSON query format."
        )


# Pre-built query templates for common CFO Dashboard queries
GRANULARITY_DIMENSIONS: Dict[str, List[str]] = {
    "daily": ["Time.dateValue", "Time.fiscalYear"],
    "monthly": ["Time.fiscalYear", "Time.fiscalMonth", "Time.yearMonth", "Time.monthShortName"],
    "quarterly": ["Time.fiscalYear", "Time.fiscalQuarter", "Time.fiscalPeriod"],
    "half_yearly": ["Time.fiscalYear", "Time.fiscalHalfYear", "Time.fiscalYearHalf"],
    "yearly": ["Time.fiscalYear"],
}

GRANULARITY_ORDERS: Dict[str, Dict[str, str]] = {
    "daily": {"Time.dateValue": "asc"},
    "monthly": {"Time.fiscalYear": "asc", "Time.fiscalMonth": "asc"},
    "quarterly": {"Time.fiscalYear": "asc", "Time.fiscalQuarter": "asc"},
    "half_yearly": {"Time.fiscalYear": "asc", "Time.fiscalHalfYear": "asc"},
    "yearly": {"Time.fiscalYear": "asc"},
}

BALANCE_SHEET_PERIOD_FLAGS: Dict[str, Optional[str]] = {
    "daily": None,
    "monthly": "BalanceSheet.isMonthEnd",
    "quarterly": "BalanceSheet.isQuarterEnd",
    "half_yearly": "BalanceSheet.isHalfYearEnd",
    "yearly": "BalanceSheet.isYearEnd",
}


class QueryTemplates:
    """Pre-built Cube.js query templates"""

    @staticmethod
    def normalize_granularity(granularity: Optional[str]) -> str:
        g = (granularity or "quarterly").strip().lower().replace("-", "_")
        if g in ("day", "daily", "day_by_day"):
            return "daily"
        if g in ("month", "monthly"):
            return "monthly"
        if g in ("quarter", "quarterly"):
            return "quarterly"
        if g in ("half", "halfyearly", "half_yearly", "semi_annual", "semiannual"):
            return "half_yearly"
        if g in ("year", "yearly", "annual", "annually"):
            return "yearly"
        return "quarterly"

    @staticmethod
    def executive_summary(cube: str = "Variance", fiscal_year: Optional[int] = None) -> Dict[str, Any]:
        """Executive KPI dashboard - Actual vs Budget vs Forecast + Full P&L by Business Line"""
        fy_filter = (
            {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}
            if fiscal_year
            else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
        )
        return {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.actualClaims",
                f"{cube}.actualExpenses",
                f"{cube}.actualProfit",
                f"{cube}.actualCededPremium",
                f"{cube}.actualNetPremium",
                f"{cube}.actualCededClaims",
                f"{cube}.actualNetClaims",
                f"{cube}.actualInvestmentIncome",
                f"{cube}.actualTaxExpense",
                f"{cube}.actualNetIncome",
                f"{cube}.budgetPremium",
                f"{cube}.budgetClaims",
                f"{cube}.budgetExpenses",
                f"{cube}.budgetProfit",
                f"{cube}.budgetCededPremium",
                f"{cube}.budgetNetPremium",
                f"{cube}.budgetCededClaims",
                f"{cube}.budgetNetClaims",
                f"{cube}.budgetInvestmentIncome",
                f"{cube}.budgetTaxExpense",
                f"{cube}.budgetNetIncome",
                f"{cube}.forecastPremium",
                f"{cube}.forecastClaims",
                f"{cube}.forecastExpenses",
                f"{cube}.forecastProfit",
                f"{cube}.forecastNetPremium",
                f"{cube}.forecastNetClaims",
                f"{cube}.forecastInvestmentIncome",
                f"{cube}.forecastTaxExpense",
                f"{cube}.forecastNetIncome",
                f"{cube}.budgetVarPremium",
                f"{cube}.budgetVarClaims",
                f"{cube}.budgetVarExpenses",
                f"{cube}.budgetVarProfit",
                f"{cube}.budgetVarNetIncome",
                f"{cube}.forecastVarPremium",
                f"{cube}.forecastVarClaims",
                f"{cube}.forecastVarExpenses",
                f"{cube}.forecastVarProfit",
                f"{cube}.forecastVarNetIncome",
                f"{cube}.actualLossRatio",
                f"{cube}.actualCombinedRatio",
                f"{cube}.actualProfitMargin",
                f"{cube}.actualNetLossRatio",
                f"{cube}.actualNetCombinedRatio",
                f"{cube}.budgetLossRatio",
                f"{cube}.budgetCombinedRatio",
                f"{cube}.budgetProfitMargin",
                f"{cube}.forecastLossRatio",
                f"{cube}.forecastCombinedRatio",
                f"{cube}.forecastProfitMargin"
            ],
            "dimensions": [
                "BusinessLine.businessLineName"
            ],
            "filters": [fy_filter],
            "order": {
                "BusinessLine.businessLineName": "asc"
            }
        }

    @staticmethod
    def variance_waterfall(cube: str = "Variance") -> Dict[str, Any]:
        """Portfolio premium bridge totals, aggregated over all available periods."""
        return {
            "measures": [
                f"{cube}.budgetPremium",
                f"{cube}.priceVariance",
                f"{cube}.volumeVariance",
                f"{cube}.mixVariance",
                f"{cube}.fxVariance",
                f"{cube}.otherVariance",
                f"{cube}.actualPremium",
            ],
            "dimensions": [],
            "filters": [],
            "order": {},
        }

    @staticmethod
    def top_customers_by_variance(cube: str = "Variance", top_n: int = 20) -> Dict[str, Any]:
        """Top N customers by absolute budget variance"""
        return {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.budgetPremium",
                f"{cube}.forecastPremium",
                f"{cube}.budgetVarPremium",
                f"{cube}.budgetVarPremiumPct",
                f"{cube}.forecastVarPremium",
                f"{cube}.forecastVarPremiumPct"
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
                f"{cube}.budgetVarPremium": "desc"
            },
            "limit": top_n
        }

    @staticmethod
    def geographic_variance(cube: str = "Variance") -> Dict[str, Any]:
        """Variance by country and business line"""
        return {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.budgetPremium",
                f"{cube}.forecastPremium",
                f"{cube}.budgetVarPremium",
                f"{cube}.budgetVarPremiumPct",
                f"{cube}.forecastVarPremium",
                f"{cube}.forecastVarPremiumPct",
                f"{cube}.actualLossRatio",
                f"{cube}.budgetLossRatio",
                f"{cube}.forecastLossRatio"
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
        }

    @staticmethod
    def europe_usa_variance(fiscal_year: Optional[int] = None) -> Dict[str, Any]:
        filters = [{"or": [
            {"member": "Country.region", "operator": "equals", "values": ["Europe"]},
            {"member": "Country.countryName", "operator": "equals", "values": ["United States of America"]},
        ]}]
        if fiscal_year is not None:
            filters.append({"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]})
        return {
            "measures": [
                "Variance.actualPremium", "Variance.budgetPremium", "Variance.forecastPremium",
                "Variance.budgetVarPremium", "Variance.forecastVarPremium",
            ],
            "dimensions": ["Country.region", "Country.countryName"],
            "filters": filters,
            "order": {"Country.region": "asc", "Country.countryName": "asc"},
        }

    @staticmethod
    def trend_analysis(
        cube: str = "Variance",
        business_line: Optional[str] = "Health",
        granularity: str = "quarterly",
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Time-series trend for Budget, Forecast, Actual & P&L at daily/monthly/quarterly/half_yearly/yearly grain"""
        g = QueryTemplates.normalize_granularity(granularity)
        time_dims = GRANULARITY_DIMENSIONS[g]
        order = dict(GRANULARITY_ORDERS[g])

        filters = [
            {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}
            if fiscal_year
            else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2022"]}
        ]
        if business_line and business_line.lower() != "all":
            filters.insert(0, {
                "member": "BusinessLine.businessLineName",
                "operator": "equals",
                "values": [business_line]
            })
        if country and country.lower() != "all":
            filters.append({
                "member": "Country.countryName",
                "operator": "equals",
                "values": [country]
            })

        return {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.budgetPremium",
                f"{cube}.forecastPremium",
                f"{cube}.actualClaims",
                f"{cube}.budgetClaims",
                f"{cube}.forecastClaims",
                f"{cube}.actualExpenses",
                f"{cube}.budgetExpenses",
                f"{cube}.forecastExpenses",
                f"{cube}.actualProfit",
                f"{cube}.budgetProfit",
                f"{cube}.forecastProfit",
                f"{cube}.actualCededPremium",
                f"{cube}.actualNetPremium",
                f"{cube}.actualCededClaims",
                f"{cube}.actualNetClaims",
                f"{cube}.actualInvestmentIncome",
                f"{cube}.actualTaxExpense",
                f"{cube}.actualNetIncome",
                f"{cube}.budgetNetIncome",
                f"{cube}.forecastNetIncome"
            ],
            "dimensions": [
                *time_dims,
                "BusinessLine.businessLineName"
            ],
            "filters": filters,
            "order": order
        }

    @staticmethod
    def balance_sheet_snapshot(
        business_line: Optional[str] = None,
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        group_by_business_line: bool = True,
    ) -> Dict[str, Any]:
        """Latest Balance Sheet snapshot (Assets, Liabilities, Equity, Solvency) by Business Line"""
        filters = [
            {"member": "BalanceSheet.isLatestSnapshot", "operator": "equals", "values": ["true"]}
        ]
        if fiscal_year:
            filters.append({"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]})
        if business_line and business_line.lower() != "all":
            filters.append({"member": "BusinessLine.businessLineName", "operator": "equals", "values": [business_line]})
        if country and country.lower() != "all":
            filters.append({"member": "Country.countryName", "operator": "equals", "values": [country]})

        return {
            "measures": [
                "BalanceSheet.cashAndEquivalents",
                "BalanceSheet.investmentPortfolio",
                "BalanceSheet.premiumsReceivable",
                "BalanceSheet.reinsuranceRecoverables",
                "BalanceSheet.deferredAcquisitionCosts",
                "BalanceSheet.totalAssets",
                "BalanceSheet.claimsReserves",
                "BalanceSheet.unearnedPremiumReserves",
                "BalanceSheet.reinsurancePayables",
                "BalanceSheet.otherLiabilities",
                "BalanceSheet.totalLiabilities",
                "BalanceSheet.shareholdersEquity",
                "BalanceSheet.requiredSolvencyCapital",
                "BalanceSheet.solvencyRatio",
                "BalanceSheet.budgetTotalAssets",
                "BalanceSheet.budgetClaimsReserves",
                "BalanceSheet.budgetTotalLiabilities",
                "BalanceSheet.budgetEquity",
                "BalanceSheet.forecastTotalAssets",
                "BalanceSheet.forecastClaimsReserves",
                "BalanceSheet.forecastTotalLiabilities",
                "BalanceSheet.forecastEquity",
            ],
            "dimensions": ["BusinessLine.businessLineName"] if group_by_business_line else [],
            "filters": filters,
            "order": {"BusinessLine.businessLineName": "asc"} if group_by_business_line else {},
        }

    @staticmethod
    def balance_sheet_timeseries(
        granularity: str = "quarterly",
        business_line: Optional[str] = None,
        country: Optional[str] = None,
        fiscal_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Balance Sheet snapshots across daily/monthly/quarterly/half_yearly/yearly period ends"""
        g = QueryTemplates.normalize_granularity(granularity)
        time_dims = GRANULARITY_DIMENSIONS[g]
        order = dict(GRANULARITY_ORDERS[g])
        flag_member = BALANCE_SHEET_PERIOD_FLAGS[g]

        filters = [
            {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}
            if fiscal_year
            else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
        ]
        if flag_member:
            filters.append({"member": flag_member, "operator": "equals", "values": ["true"]})
        if business_line and business_line.lower() != "all":
            filters.append({"member": "BusinessLine.businessLineName", "operator": "equals", "values": [business_line]})
        if country and country.lower() != "all":
            filters.append({"member": "Country.countryName", "operator": "equals", "values": [country]})

        return {
            "measures": [
                "BalanceSheet.totalAssets",
                "BalanceSheet.claimsReserves",
                "BalanceSheet.unearnedPremiumReserves",
                "BalanceSheet.totalLiabilities",
                "BalanceSheet.shareholdersEquity",
                "BalanceSheet.requiredSolvencyCapital",
                "BalanceSheet.solvencyRatio",
                "BalanceSheet.budgetEquity",
                "BalanceSheet.forecastEquity",
            ],
            "dimensions": time_dims,
            "filters": filters,
            "order": order,
        }

    @staticmethod
    def policy_drill_through(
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
        limit: int = 100
    ) -> Dict[str, Any]:
        """Policy-level detail with full P&L, claims, and variance bridge components"""
        query = {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.actualClaims",
                f"{cube}.actualExpenses",
                f"{cube}.actualProfit",
                f"{cube}.actualNetPremium",
                f"{cube}.actualNetClaims",
                f"{cube}.actualInvestmentIncome",
                f"{cube}.actualTaxExpense",
                f"{cube}.actualNetIncome",
                f"{cube}.budgetPremium",
                f"{cube}.budgetClaims",
                f"{cube}.budgetExpenses",
                f"{cube}.budgetProfit",
                f"{cube}.budgetNetIncome",
                f"{cube}.forecastPremium",
                f"{cube}.forecastClaims",
                f"{cube}.forecastExpenses",
                f"{cube}.forecastProfit",
                f"{cube}.forecastNetIncome",
                f"{cube}.budgetVarPremium",
                f"{cube}.budgetVarClaims",
                f"{cube}.budgetVarExpenses",
                f"{cube}.budgetVarProfit",
                f"{cube}.forecastVarPremium",
                f"{cube}.forecastVarClaims",
                f"{cube}.forecastVarExpenses",
                f"{cube}.forecastVarProfit",
                f"{cube}.priceVariance",
                f"{cube}.volumeVariance",
                f"{cube}.mixVariance",
                f"{cube}.fxVariance",
                f"{cube}.otherVariance"
            ],
            "dimensions": [
                "Policy.policyNumber",
                "Policy.coverageLevel",
                "Policy.policyStatus",
                "Customer.customerName",
                "Customer.customerSegment",
                "Product.productName",
                "Channel.channelName",
                "Country.countryName",
                "BusinessLine.businessLineName",
                "Time.fiscalYear",
                "Time.fiscalQuarter"
            ],
            "filters": [
                {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}
                if fiscal_year
                else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
            ],
            "order": {
                f"{cube}.actualPremium": "desc"
            },
            "limit": limit
        }

        if policy_number:
            query["filters"].append({
                "member": "Policy.policyNumber",
                "operator": "contains",
                "values": [policy_number]
            })
        if business_line and business_line.lower() != "all":
            query["filters"].append({
                "member": "BusinessLine.businessLineName",
                "operator": "equals",
                "values": [business_line]
            })
        if status and status.lower() != "all":
            query["filters"].append({
                "member": "Policy.policyStatus",
                "operator": "equals",
                "values": [status]
            })
        if country and country.lower() != "all":
            query["filters"].append({
                "member": "Country.countryName",
                "operator": "equals",
                "values": [country]
            })
        if customer and customer.lower() != "all":
            query["filters"].append({
                "member": "Customer.customerName",
                "operator": "equals",
                "values": [customer]
            })
        if fiscal_quarter:
            query["filters"].append({
                "member": "Time.fiscalQuarter",
                "operator": "equals",
                "values": [str(fiscal_quarter)]
            })
        if fiscal_half_year:
            query["filters"].append({
                "member": "Time.fiscalHalfYear",
                "operator": "equals",
                "values": [str(fiscal_half_year)]
            })
        if year_month:
            query["filters"].append({
                "member": "Time.yearMonth",
                "operator": "equals",
                "values": [year_month]
            })
        if date_value:
            query["filters"].append({
                "member": "Time.dateValue",
                "operator": "equals",
                "values": [date_value]
            })

        return query

    @staticmethod
    def variance_bridge_by_dimension(
        cube: str = "Variance",
        dimension: str = "BusinessLine",
        fiscal_year: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Variance bridge (price/volume/mix/fx/other) by dimension"""
        dim_map = {
            "BusinessLine": "BusinessLine.businessLineName",
            "Country": "Country.countryName",
            "Customer": "Customer.customerSegment",
            "Product": "Product.productName",
            "Channel": "Channel.channelName",
            "Company": "Company.companyName",
            "BusinessUnit": "BusinessUnit.buName",
            "Entity": "Entity.entityName",
            "AccountManager": "AccountManager.amName",
            "Office": "Office.officeName",
            "Segment": "Segment.segmentName",
            "Specialty": "Specialty.specialtyName",
            "ProductSpecialty": "ProductSpecialty.psName",
            "MarketSpecialty": "MarketSpecialty.msName",
            "ClosePeriod": "ClosePeriod.periodCode",
            "RevenueType": "RevenueType.revenueTypeName",
            "BusinessType": "BusinessType.businessTypeName",
            "Adjustment": "Adjustment.adjustmentName",
            "Settled": "Settled.settledName",
        }

        dim_name = dim_map.get(dimension, "BusinessLine.businessLineName")
        fy_filter = (
            {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}
            if fiscal_year
            else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
        )

        return {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.budgetPremium",
                f"{cube}.priceVariance",
                f"{cube}.volumeVariance",
                f"{cube}.mixVariance",
                f"{cube}.fxVariance",
                f"{cube}.otherVariance",
                f"{cube}.varianceBridgeTotal"
            ],
            "dimensions": [
                dim_name,
                "Time.fiscalYear",
                "Time.fiscalQuarter"
            ],
            "filters": [fy_filter],
            "order": {
                "Time.fiscalYear": "asc",
                "Time.fiscalQuarter": "asc"
            }
        }

    @staticmethod
    def forecast_accuracy(cube: str = "Variance") -> Dict[str, Any]:
        """Forecast accuracy metrics by business line"""
        return {
            "measures": [
                f"{cube}.forecastAccuracyPremium",
                f"{cube}.forecastAccuracyClaims",
                f"{cube}.forecastAccuracyProfit",
                f"{cube}.actualPremium",
                f"{cube}.forecastPremium",
                f"{cube}.forecastVarPremium"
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
        }

    @staticmethod
    def enterprise_revenue_components(
        cube: str = "Variance",
        dimension: str = "BusinessLine",
        fiscal_year: Optional[int] = None,
        limit: int = 25,
    ) -> Dict[str, Any]:
        """13-component revenue recognition & Prior-Year (YoY) comparison by enterprise dimension."""
        dim_map = {
            "BusinessLine": "BusinessLine.businessLineName",
            "Company": "Company.companyName",
            "BusinessUnit": "BusinessUnit.buName",
            "Entity": "Entity.entityName",
            "AccountManager": "AccountManager.amName",
            "Office": "Office.officeName",
            "Segment": "Segment.segmentName",
            "Specialty": "Specialty.specialtyName",
            "ProductSpecialty": "ProductSpecialty.psName",
            "MarketSpecialty": "MarketSpecialty.msName",
            "RevenueType": "RevenueType.revenueTypeName",
            "BusinessType": "BusinessType.businessTypeName",
            "ClosePeriod": "ClosePeriod.periodCode",
            "Adjustment": "Adjustment.adjustmentName",
            "Settled": "Settled.settledName",
            "ActiveClose": "ActiveClose.activeCloseName",
            "Country": "Country.countryName",
            "Channel": "Channel.channelName",
            "Product": "Product.productName",
        }
        dim_member = dim_map.get(dimension, "BusinessLine.businessLineName")
        filters = [
            {
                "member": "Time.fiscalYear",
                "operator": "equals" if fiscal_year else "gte",
                "values": [str(fiscal_year) if fiscal_year else "2023"],
            }
        ]
        return {
            "measures": [
                f"{cube}.actual",
                f"{cube}.priorYear",
                f"{cube}.priorYearVariance",
                f"{cube}.pctRealVsPriorYear",
                f"{cube}.transactions",
                *(f"{cube}.{component}" for component in REVENUE_COMPONENTS),
            ],
            "dimensions": [dim_member],
            "filters": filters,
            "order": {f"{cube}.actual": "desc"},
            "limit": limit,
        }

    @staticmethod
    def company_revenue_yoy(fiscal_year: int) -> Dict[str, Any]:
        query = QueryTemplates.enterprise_revenue_components(dimension="Company", fiscal_year=fiscal_year, limit=100)
        query["measures"] = [
            "Variance.actual", "Variance.priorYear", "Variance.priorYearGrowthPct",
            *(f"Variance.{component}" for component in REVENUE_COMPONENTS),
        ]
        query["dimensions"] = ["Company.companyName", "Company.companyCode"]
        query["order"]["Company.companyCode"] = "asc"
        return query

    @staticmethod
    def budget_buildup_bridge(
        dimension: str = "BusinessLine",
        fiscal_year: Optional[int] = None,
        limit: int = 25,
    ) -> Dict[str, Any]:
        """Enterprise Budget build-up bridge (Starting Budget -> Net Loss -> New Business -> Total Budget)."""
        dim_map = {
            "BusinessLine": "BusinessLine.businessLineName",
            "LossReason": "LossReason.lossReasonName",
            "Company": "Company.companyName",
            "BusinessUnit": "BusinessUnit.buName",
            "Segment": "Segment.segmentName",
            "Country": "Country.countryName",
        }
        dim_member = dim_map.get(dimension, "BusinessLine.businessLineName")
        return {
            "measures": [
                "Budget.actual",
                "Budget.deferrals",
                "Budget.startingBudget",
                "Budget.priorYearOneOff",
                "Budget.termination",
                "Budget.loss",
                "Budget.unitTransfer",
                "Budget.netLoss",
                "Budget.timing",
                "Budget.fluctuation",
                "Budget.otherAdjustments",
                "Budget.portfolioOneOff",
                "Budget.newBusinessOneOff",
                "Budget.recurringNewBusiness",
                "Budget.newBusiness",
                "Budget.totalPortfolio",
                "Budget.monthlyAdjustment",
                "Budget.totalBudget",
                "Budget.monthlyBudgetTotal",
            ],
            "dimensions": [dim_member],
            "filters": [
                {
                    "member": "Time.fiscalYear",
                    "operator": "equals" if fiscal_year else "gte",
                    "values": [str(fiscal_year) if fiscal_year else "2023"],
                }
            ],
            "order": {"Budget.totalBudget": "desc"},
            "limit": limit,
        }


    @staticmethod
    def budget_buildup_attrition(fiscal_year: int) -> Dict[str, Any]:
        query = QueryTemplates.budget_buildup_bridge(dimension="LossReason", fiscal_year=fiscal_year, limit=100)
        query["dimensions"].append("LossReason.lossCategory")
        query["order"] = {"Budget.netLoss": "desc", "LossReason.lossReasonName": "asc"}
        return query


# Convenience function for direct use
def create_cubejs_client(config: Dict[str, Any] = None) -> CubeJSClient:
    """Create a CubeJSClient with default config"""
    default_config = {
        'host': os.getenv('CUBEJS_HOST', 'localhost'),
        'port': int(os.getenv('CUBEJS_PORT', '4000')),
        'api_secret': os.getenv('CUBEJS_API_SECRET', 'cfo-dashboard-secret-key-change-in-production')
    }

    if config:
        default_config.update(config)

    return CubeJSClient(default_config)


if __name__ == "__main__":
    # Test client
    client = create_cubejs_client()
    print(f"Testing connection to {client.base_url}...")

    if client.test_connection():
        print("✓ Connection successful!")
        cubes = client.list_cubes()
        print(f"Available cubes: {cubes}")

        for cube in cubes:
            meta = client.get_cube_metadata(cube)
            if meta:
                measures = [m['name'] for m in meta.get('measures', [])]
                dimensions = [d['name'] for d in meta.get('dimensions', [])]
                print(f"\n{cube}:")
                print(f"  Measures ({len(measures)}): {measures[:10]}{'...' if len(measures) > 10 else ''}")
                print(f"  Dimensions ({len(dimensions)}): {dimensions}")
    else:
        print("✗ Connection failed!")
