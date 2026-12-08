import unittest
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient

import agent.api as api_module
from agent.skills.variance_drivers import VarianceDriversSkill
from agent.services.cube_agent_pipeline import CubeAgentPipeline, _remove_unrequested_time_grouping
from agent.services.cube_metadata_service import CompactSchemaIndex
from agent.tools.llm_client import LLMClient, LLMConfig
from agent.tools.cubejs_client import CubeJSClient, QueryResult, REVENUE_COMPONENTS


class _MockCubeJSClient:
    """In-memory mock Cube.js client supporting all cubes and time granularities."""

    def test_connection(self):
        return True

    def list_cubes(self):
        return ["Budget", "Forecast", "Variance", "BalanceSheet"]

    def get_cube_metadata(self, cube_name):
        return {"name": cube_name, "measures": [], "dimensions": []}

    def get_meta(self):
        from agent.services.cube_metadata_service import _FACT_TO_DIMENSION_DEPS
        names = set(_FACT_TO_DIMENSION_DEPS)
        names.update(name for values in _FACT_TO_DIMENSION_DEPS.values() for name in values)
        names.add("EtlBatchLog")
        return {"cubes": [{"name": name} for name in sorted(names)]}

    def get_sql(self, query, **scope):
        return {"sql": {"sql": ["SELECT 1", []]}}

    def execute_query(self, query, cache=None, **scope):
        measures = query.get("measures", [])
        dims = query.get("dimensions", [])

        # BalanceSheet cube queries
        if any(m.startswith("BalanceSheet.") for m in measures):
            if "Time.dateValue" in dims or any(d.startswith("Time.") for d in dims):
                rows = [
                    {
                        "Time.dateValue": "2026-10-15T00:00:00.000",
                        "Time.fiscalYear": 2026,
                        "Time.fiscalMonth": 1,
                        "Time.yearMonth": "2026-10",
                        "Time.fiscalQuarter": 1,
                        "Time.fiscalPeriod": "FY2026-Q1",
                        "Time.fiscalHalfYear": 1,
                        "Time.fiscalYearHalf": "FY2026-H1",
                        "BalanceSheet.totalAssets": 198_000_000.0,
                        "BalanceSheet.claimsReserves": 88_000_000.0,
                        "BalanceSheet.unearnedPremiumReserves": 46_000_000.0,
                        "BalanceSheet.totalLiabilities": 148_000_000.0,
                        "BalanceSheet.shareholdersEquity": 50_000_000.0,
                        "BalanceSheet.requiredSolvencyCapital": 26_000_000.0,
                        "BalanceSheet.solvencyRatio": 1.923,
                    }
                ]
            else:
                rows = [
                    {
                        "BusinessLine.businessLineName": "Health",
                        "BalanceSheet.cashAndEquivalents": 15_000_000.0,
                        "BalanceSheet.investmentPortfolio": 45_000_000.0,
                        "BalanceSheet.premiumsReceivable": 5_000_000.0,
                        "BalanceSheet.reinsuranceRecoverables": 4_000_000.0,
                        "BalanceSheet.deferredAcquisitionCosts": 3_000_000.0,
                        "BalanceSheet.totalAssets": 72_000_000.0,
                        "BalanceSheet.claimsReserves": 30_000_000.0,
                        "BalanceSheet.unearnedPremiumReserves": 16_000_000.0,
                        "BalanceSheet.reinsurancePayables": 2_000_000.0,
                        "BalanceSheet.otherLiabilities": 4_000_000.0,
                        "BalanceSheet.totalLiabilities": 52_000_000.0,
                        "BalanceSheet.shareholdersEquity": 20_000_000.0,
                        "BalanceSheet.requiredSolvencyCapital": 10_000_000.0,
                        "BalanceSheet.solvencyRatio": 2.0,
                    }
                ]
            return QueryResult(True, "ok", rows, measures + dims, len(rows), 3.0, query)

        # Policy drill-down queries
        if "Policy.policyNumber" in dims:
            rows = [
                {
                    "Policy.policyNumber": "POL-HLTH-0001",
                    "Policy.coverageLevel": "Health",
                    "Policy.policyStatus": "Active",
                    "Customer.customerName": "Acme Medical Group",
                    "Customer.customerSegment": "Corporate",
                    "Product.productName": "Group Standard",
                    "Channel.channelName": "Broker",
                    "Country.countryName": "United States of America",
                    "BusinessLine.businessLineName": "Health",
                    "Time.fiscalYear": 2026,
                    "Time.fiscalQuarter": 1,
                    "Variance.actualPremium": 1_250_000.0,
                    "Variance.actualClaims": 780_000.0,
                    "Variance.actualExpenses": 300_000.0,
                    "Variance.actualProfit": 170_000.0,
                    "Variance.actualNetIncome": 145_000.0,
                    "Variance.budgetPremium": 1_200_000.0,
                    "Variance.budgetVarPremium": 50_000.0,
                }
            ]
            return QueryResult(True, "ok", rows, measures + dims, len(rows), 4.0, query)

        # Time-series / executive summary queries on Variance
        rows = [
            {
                "BusinessLine.businessLineName": "Health",
                "Country.countryName": "United States of America",
                "Customer.customerName": "Acme Medical Group",
                "Time.dateValue": "2026-10-15T00:00:00.000",
                "Time.fiscalYear": 2026,
                "Time.fiscalMonth": 1,
                "Time.yearMonth": "2026-10",
                "Time.monthShortName": "Oct",
                "Time.fiscalQuarter": 1,
                "Time.fiscalPeriod": "FY2026-Q1",
                "Time.fiscalHalfYear": 1,
                "Time.fiscalYearHalf": "FY2026-H1",
                "Variance.actualPremium": 12_000_000.0,
                "Variance.budgetPremium": 11_500_000.0,
                "Variance.forecastPremium": 11_800_000.0,
                "Variance.actualCededPremium": 2_160_000.0,
                "Variance.actualNetPremium": 9_840_000.0,
                "Variance.actualClaims": 7_800_000.0,
                "Variance.actualCededClaims": 1_404_000.0,
                "Variance.actualNetClaims": 6_396_000.0,
                "Variance.actualExpenses": 2_880_000.0,
                "Variance.actualProfit": 1_320_000.0,
                "Variance.actualInvestmentIncome": 597_780.0,
                "Variance.actualTaxExpense": 243_973.8,
                "Variance.actualNetIncome": 917_806.2,
                "Variance.budgetVarPremium": 500_000.0,
                "Variance.forecastVarPremium": 200_000.0,
                "Variance.actualLossRatio": 0.65,
                "Variance.actual": 12_000_000.0,
                "Variance.priorYear": 10_800_000.0,
                "Variance.priorYearVariance": 1_200_000.0,
                "Variance.budgetVarPremiumPct": 4.35,
                "Variance.forecastVarPremiumPct": 1.69,
                "Variance.pctRealVsPriorYear": 111.11,
                "Variance.invoiced": 9_600_000.0,
                "Variance.issued": 10_200_000.0,
                "Variance.periodRevenue": 11_800_000.0,
                "Variance.received": 9_100_000.0,
                "Variance.provisions": 480_000.0,
                "Variance.adHoc": 95_000.0,
                "Variance.deferrals": -360_000.0,
                "Variance.allocation": 210_000.0,
                "Variance.outstanding": 500_000.0,
                "Variance.provisionReversal": 120_000.0,
                "Variance.netCancellation": -145_000.0,
                "Variance.cessions": 1_800_000.0,
                "Variance.ceded": 2_160_000.0,
                "Variance.recordCount": 1200,
                "Budget.actual": 11_000_000.0,
                "Budget.startingBudget": 11_200_000.0,
                "Budget.netLoss": -650_000.0,
                "Budget.timing": 90_000.0,
                "Budget.fluctuation": 50_000.0,
                "Budget.otherAdjustments": 40_000.0,
                "Budget.newBusiness": 770_000.0,
                "Budget.totalPortfolio": 10_730_000.0,
                "Budget.totalBudget": 11_500_000.0,
                "Budget.recordCount": 1200,
                "Company.companyCode": "US-HOLD",
                "Company.companyName": "North America Holdings",
                "BusinessUnit.buName": "Commercial P&C",
                "LossReason.lossReasonName": "Price Competition",
                "LossReason.lossCategory": "Market",
                "ClosePeriod.periodCode": "2026-10",
                "ClosePeriod.periodName": "Oct 2026 Close",
                "ClosePeriod.status": "Open",
                "ClosePeriod.isCurrent": True,
                "BudgetVersion.versionCode": "BUD-2026-V1",
                "BudgetVersion.versionName": "FY2026 Approved",
                "BudgetVersion.fiscalYear": 2026,
                "BudgetVersion.versionType": "Approved",
                "BudgetVersion.status": "Locked",
                "BudgetVersion.recordCount": 108720,
                "ForecastVersion.versionCode": "FC-2026-10",
                "ForecastVersion.versionName": "Oct Rolling Forecast",
                "ForecastVersion.fiscalYear": 2026,
                "ForecastVersion.forecastMonth": 10,
                "ForecastVersion.versionType": "Rolling",
                "ForecastVersion.status": "Active",
                "ForecastVersion.recordCount": 108720,
                "EtlBatchLog.startTime": "2026-12-01T00:00:00.000",
                "EtlBatchLog.batchType": "ENTERPRISE_MIGRATION",
                "EtlBatchLog.status": "COMPLETED",
                "EtlBatchLog.triggeredBy": "system",
                "EtlBatchLog.batchCount": 1,
                "EtlBatchLog.totalRecordsProcessed": 108720,
                "EtlBatchLog.totalRecordsUpdated": 108720,
            }
        ]
        return QueryResult(True, "ok", rows, measures + dims, len(rows), 5.0, query)


class _HallucinatingLLMClient:
    active_provider = "ollama"
    is_configured = True

    def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False):
        if json_mode:
            return '{"measures": ["Variance.actualPremium"], "dimensions": ["BusinessLine.businessLineName"]}'
        return "Health actual premium is $888,777,666 (an assumed placeholder)."


class TestAPIIntegration(unittest.TestCase):
    def setUp(self):
        self.mock_client = _MockCubeJSClient()
        api_module.cubejs_client = self.mock_client
        api_module.variance_skill = VarianceDriversSkill(client=self.mock_client, query_runner=api_module._run_dashboard_query)
        self.client = TestClient(api_module.app, raise_server_exceptions=True)

    def test_net_income_explanation_does_not_claim_unreconciled_components_match(self):
        query = {"measures": [
            "Variance.actualNetIncome", "Variance.actualNetPremium", "Variance.actualNetClaims",
            "Variance.actualExpenses", "Variance.actualInvestmentIncome", "Variance.actualTaxExpense",
        ]}
        rows = [{
            "Variance.actualNetIncome": 100,
            "Variance.actualNetPremium": 300,
            "Variance.actualNetClaims": 100,
            "Variance.actualExpenses": 50,
            "Variance.actualInvestmentIncome": 10,
            "Variance.actualTaxExpense": 55,
            "Country.countryName": "Netherlands",
            "Time.fiscalYear": 2025,
            "Time.fiscalQuarter": 1,
        }]

        answer = api_module._net_income_explanation(
            "How was quarterly net income of +$100 in Netherlands calculated? Use actual net income.",
            query,
            rows,
        )

        self.assertIn("do not reconcile", answer)
        self.assertNotIn("matching the net income measure", answer)

    def test_health_endpoint(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "healthy")
        self.assertTrue(body["cubejs_connected"])

    def test_readiness_returns_503_when_cube_is_unavailable(self):
        self.assertEqual(self.client.get("/readyz").status_code, 200)
        with patch.object(self.mock_client, "test_connection", return_value=False):
            self.assertEqual(self.client.get("/readyz").status_code, 503)
            self.assertEqual(self.client.get("/livez").status_code, 200)

    def test_production_disables_mutation_and_unrestricted_queries(self):
        with patch.object(api_module.settings, "production_mode", True):
            for path, payload in (
                ("/llm/config", {"base_url": "https://example.invalid"}),
                ("/query", {"query": {}}),
                ("/analysis/refresh-cubes", {}),
                ("/metadata/sync", {}),
                ("/agent/query/locked", {"question": "Show premium"}),
            ):
                with self.subTest(path=path):
                    self.assertEqual(self.client.post(path, json=payload).status_code, 404)

    def test_dashboard_natural_language_query_preserves_template_and_audits_execution(self):
        question = "Show the quarterly profit and loss trend for all business lines"
        with patch.object(api_module, "_run_five_pillar_query") as five_pillar:
            response = self.client.post("/query/natural-language", json={
                "question": question,
                "context": {
                    "dashboard_template": "trend_analysis",
                    "dashboard_params": {"business_line": "All", "granularity": "quarterly"},
                },
            })

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertTrue(body["grounding_verified"])
        self.assertEqual(body["query_source"], "Deterministic Cube query (dashboard)")
        self.assertEqual(body["query"], api_module.DashboardQueries.trend_analysis(
            business_line="All", granularity="quarterly",
        ))
        five_pillar.assert_not_called()

    def test_dashboard_ask_ai_executes_only_the_query_generated_from_the_question(self):
        question = "I need a portfolio-level calculation of actual premium."
        query = {"measures": ["Variance.actualPremium"]}
        with (
            patch("agent.api.generate_locked_query", return_value={
                "status": "COMPLETE", "query": query,
            }) as generate,
            patch.object(self.mock_client, "get_sql", wraps=self.mock_client.get_sql) as compile_sql,
            patch.object(self.mock_client, "execute_query", wraps=self.mock_client.execute_query) as load,
        ):
            response = self.client.post("/query/natural-language", json={
                "question": question, "context": {"dashboard_agent": True},
            })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertEqual(generate.call_args.args[0].splitlines()[0], question)
        compile_sql.assert_called_once_with(query)
        load.assert_called_once_with(query)
        self.assertEqual(response.json()["query_source"], "Five-pillar agent (enum-locked generation)")

    def test_ask_ai_ranks_clients_by_actual_premium_across_all_business_lines(self):
        with patch("agent.services.ast_guardrail.generate_locked_query") as generate:
            response = self.client.post("/query/natural-language", json={
                "question": "top 3 clients paying heigest premium by any business line?",
                "context": {"dashboard_agent": True},
            })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"], body.get("error"))
        self.assertEqual(body["query"], {
            "measures": ["Variance.actualPremium"],
            "dimensions": ["Customer.customerName", "Customer.customerCode"],
            "order": {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"},
            "limit": 3,
        })
        self.assertTrue(body["pipeline_trace"]["sql_dry_run_passed"])
        generate.assert_not_called()

    def test_ask_ai_ranks_three_clients_within_each_business_line(self):
        group_member = "BusinessLine.businessLineName"

        def load(query):
            if query["measures"] == ["Variance.recordCount"]:
                rows = [{group_member: group} for group in ("Health", "Travel")]
            else:
                group = query["filters"][-1]["values"][0]
                rows = [
                    {group_member: group, "Customer.customerCode": str(i),
                     "Customer.customerName": f"Client {i}", "Variance.actualPremium": 100 - i}
                    for i in range(1, query["limit"] + 1)
                ]
            return QueryResult(True, "OK", rows, list(rows[0]), len(rows), 1.0, query)

        with (
            patch("agent.services.ast_guardrail.generate_locked_query") as generate,
            patch.object(self.mock_client, "get_sql", wraps=self.mock_client.get_sql) as dry_run,
            patch.object(self.mock_client, "execute_query", side_effect=load),
        ):
            response = self.client.post("/query/natural-language", json={
                "question": "top 3 clients paying highest premium for each business line?",
                "context": {"dashboard_agent": True},
            })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"], body.get("error"))
        self.assertEqual(body["query_source"], "Five-pillar agent (business-line ranking)")
        self.assertEqual(
            [(row[group_member], row["rank"]) for row in body["data"]],
            [(group, rank) for group in ("Health", "Travel") for rank in (1, 2, 3)],
        )
        queries = body["pipeline_trace"]["executed_cube_queries"]
        self.assertEqual(dry_run.call_count, 3)
        for group, query in zip(("Health", "Travel"), queries[1:]):
            self.assertEqual(query["limit"], 3)
            self.assertEqual(query["order"], {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"})
            self.assertIn({"member": group_member, "operator": "equals", "values": [group]}, query["filters"])
        generate.assert_not_called()

    def test_ask_ai_forecast_accuracy_uses_a_joinable_query_at_business_line_grain(self):
        def load(query):
            row = {
                "BusinessLine.businessLineName": "Health",
                "Variance.forecastAccuracyPremium": "98.2",
                "Variance.forecastAccuracyClaims": "94.3",
            }
            return QueryResult(True, "OK", [row], list(row), 1, 1.0, query)

        with (
            patch.object(self.mock_client, "get_sql", wraps=self.mock_client.get_sql) as dry_run,
            patch.object(self.mock_client, "execute_query", side_effect=load),
        ):
            response = self.client.post("/query/natural-language", json={
                "question": "What is our forecast accuracy by business line?",
                "context": {"dashboard_agent": True},
            })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"], body.get("error"))
        query = body["query"]
        self.assertEqual(query["dimensions"], ["BusinessLine.businessLineName"])
        self.assertEqual(query["measures"][:3], [
            "Variance.forecastAccuracyPremium",
            "Variance.forecastAccuracyClaims",
            "Variance.forecastAccuracyProfit",
        ])
        dry_run.assert_called_once_with(query)
        self.assertIn("Health", body["answer"])
        self.assertIn("Premium 98.2%, Claims 94.3%", body["answer"])

    def test_ask_ai_net_revenue_loss_making_business_lines_uses_cube_values_without_llm(self):
        question = "net revenue loss making business lines?"
        query = {
            "measures": ["Variance.actualNetPremium", "Variance.actualNetIncome"],
            "dimensions": ["BusinessLine.businessLineName"],
            "order": {"BusinessLine.businessLineName": "asc"},
        }
        rows = [
            {
                "BusinessLine.businessLineName": "Health",
                "Variance.actualNetPremium": 428_663_950.57,
                "Variance.actualNetIncome": 32_743_613.40,
            },
            {
                "BusinessLine.businessLineName": "Motor & Fleet",
                "Variance.actualNetPremium": 805_545_358.71,
                "Variance.actualNetIncome": 61_766_952.62,
            },
        ]
        result = QueryResult(True, "OK", rows, list(rows[0]), len(rows), 1.0, query)
        with (
            patch("agent.services.ast_guardrail.generate_locked_query") as generate,
            patch.object(self.mock_client, "get_sql", wraps=self.mock_client.get_sql) as dry_run,
            patch.object(self.mock_client, "execute_query", return_value=result) as load,
        ):
            response = self.client.post("/query/natural-language", json={
                "question": question, "context": {"dashboard_agent": True},
            })

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"], body.get("error"))
        self.assertEqual(body["query"], query)
        self.assertEqual(body["data"], rows)
        self.assertIn("No returned business line has negative actual net income", body["answer"])
        self.assertIn("Health: net earned premium $428,663,950.57, actual net income $32,743,613.40", body["answer"])
        self.assertEqual(body["question_intent"], "net_revenue_loss_making_business_lines")
        self.assertTrue(body["grounding_verified"])
        self.assertTrue(body["pipeline_trace"]["sql_dry_run_passed"])
        dry_run.assert_called_once_with(query)
        load.assert_called_once_with(query)
        generate.assert_not_called()

    def test_ask_ai_highest_premium_customers_in_health_answers_the_requested_question(self):
        question = "Who are the highest premium paying customers in Health?"
        query = {
            "measures": ["Variance.actualPremium"],
            "dimensions": ["Customer.customerName", "Customer.customerCode"],
            "filters": [{
                "member": "BusinessLine.businessLineName", "operator": "equals", "values": ["Health"],
            }],
            "order": {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"},
            "limit": 10,
        }
        rows = [
            {"Customer.customerName": "Acme Medical", "Customer.customerCode": "ACME",
             "Variance.actualPremium": "1250000.0000"},
            {"Customer.customerName": "Northstar Health", "Customer.customerCode": "NORTH",
             "Variance.actualPremium": "975000.0000"},
        ]
        result = QueryResult(True, "OK", rows, list(rows[0]), len(rows), 1.0, query)
        with (
            patch("agent.services.ast_guardrail.generate_locked_query") as generate,
            patch.object(self.mock_client, "get_sql", wraps=self.mock_client.get_sql) as dry_run,
            patch.object(self.mock_client, "execute_query", return_value=result) as load,
        ):
            response = self.client.post("/query/natural-language", json={
                "question": question, "context": {"dashboard_agent": True},
            })

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"], body.get("error"))
        self.assertEqual(body["query"], query)
        self.assertIn(question, body["answer"])
        self.assertIn("highest premium-paying customers in Health", body["answer"])
        self.assertIn("Acme Medical: actual premium $1,250,000.00", body["answer"])
        self.assertEqual(body["question_intent"], "customer_premium_ranking")
        self.assertTrue(body["grounding_verified"])
        self.assertTrue(body["pipeline_trace"]["sql_dry_run_passed"])
        dry_run.assert_called_once_with(query)
        load.assert_called_once_with(query)
        generate.assert_not_called()

    def test_dashboard_does_not_load_a_query_when_the_sql_dry_run_fails(self):
        with (
            patch.object(api_module, "_run_five_pillar_query") as five_pillar,
            patch.object(self.mock_client, "execute_query", wraps=self.mock_client.execute_query) as load,
        ):
            response = self.client.post("/query/template", json={
                "template": "geographic_variance",
                "params": {"cube": "Variance"},
            })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["query_source"], "Deterministic Cube query (dashboard)")
        five_pillar.assert_not_called()
        load.assert_called_once()

    def test_interactive_question_preserves_metric_and_year_without_calling_ollama(self):
        llm = LLMClient(LLMConfig(provider="ollama"))
        with patch.object(api_module, "_get_llm_client", return_value=llm), patch.object(llm, "chat") as chat:
            response = self.client.post("/query/natural-language", json={
                "question": "What is net income by business line for FY2026?",
                "interactive": True,
            })
        result = response.json()
        self.assertTrue(result["success"])
        self.assertEqual(result["query"]["measures"], ["Variance.actualNetIncome"])
        self.assertEqual(result["query"]["dimensions"], ["BusinessLine.businessLineName"])
        self.assertEqual(result["query"]["filters"][0]["values"], ["2026"])
        chat.assert_not_called()

    def test_company_revenue_question_queries_all_components_and_weights_yoy(self):
        def load_company_rows(query, **kwargs):
            rows = [
                {
                    "Company.companyName": name, "Company.companyCode": name,
                    "Variance.actual": actual, "Variance.priorYear": prior,
                    "Variance.priorYearGrowthPct": ratio,
                    **{f"Variance.{component}": "1.25" for component in REVENUE_COMPONENTS},
                }
                for name, actual, prior, ratio in (
                    ("Large", "220.00", "200.00", "10"),
                    ("Small", "60.00", "50.00", "20"),
                    ("No baseline", "0.00", "0.00", None),
                )
            ]
            return QueryResult(True, "OK", rows, list(rows[0]), len(rows), 1.0, query)

        llm = LLMClient(LLMConfig(provider="ollama"))
        payload = {"question": "Show 13 revenue components and prior year YoY by company for FY2025"}
        with (
            patch.object(api_module, "_get_llm_client", return_value=llm),
            patch.object(llm, "chat") as chat,
            patch.object(self.mock_client, "execute_query", side_effect=load_company_rows),
        ):
            for path in ("/query/natural-language", "/agent/query/locked"):
                with self.subTest(path=path):
                    response = self.client.post(path, json=payload)
                    self.assertEqual(response.status_code, 200)
                    result = response.json()
                    self.assertTrue(result["success"])
                    query = result["query"]
                    self.assertEqual(query["dimensions"], ["Company.companyName", "Company.companyCode"])
                    self.assertEqual(query["filters"], [
                        {"member": "Time.fiscalYear", "operator": "equals", "values": ["2025"]},
                    ])
                    self.assertEqual(
                        set(query["measures"]),
                        {f"Variance.{m}" for m in ("actual", "priorYear", "priorYearGrowthPct", *REVENUE_COMPONENTS)},
                    )
                    self.assertEqual(result["question_intent"], "revenue_yoy")
                    self.assertIn("YoY change +12.00%", result["answer"])
                    self.assertIn("Invoiced $3.75", result["answer"])
                    self.assertIn("unavailable", result["answer"])
                    self.assertNotIn("disabled or unconfigured", result.get("llm_status_note") or "")
        chat.assert_not_called()

    def test_budget_buildup_question_uses_loss_reason_grain_and_budget_measures(self):
        def load_budget_rows(query, **kwargs):
            row = {member: "25.00" for member in query["measures"]}
            row.update({"LossReason.lossReasonName": "Price competition", "LossReason.lossCategory": "Voluntary"})
            return QueryResult(True, "OK", [row], list(row), 1, 1.0, query)

        llm = LLMClient(LLMConfig(provider="ollama"))
        with (
            patch.object(api_module, "_get_llm_client", return_value=llm),
            patch.object(llm, "chat") as chat,
            patch.object(self.mock_client, "execute_query", side_effect=load_budget_rows),
        ):
            result = self.client.post("/query/natural-language", json={
                "question": "Show budget build-up bridge and loss reason attrition for FY2025",
                "interactive": True,
            }).json()
        self.assertTrue(result["success"])
        self.assertEqual(result["query"]["dimensions"], ["LossReason.lossReasonName", "LossReason.lossCategory"])
        self.assertEqual(result["query"]["filters"][0]["values"], ["2025"])
        for measure in ("Budget.startingBudget", "Budget.netLoss", "Budget.newBusiness", "Budget.totalBudget"):
            self.assertIn(measure, result["query"]["measures"])
        self.assertEqual(result["question_intent"], "budget_buildup")
        self.assertIn("Price competition (Voluntary): $25", result["answer"])
        chat.assert_not_called()

    def test_europe_usa_geography_preserves_region_union_and_optional_fiscal_year(self):
        llm = LLMClient(LLMConfig(provider="ollama"))
        with patch.object(api_module, "_get_llm_client", return_value=llm), patch.object(llm, "chat") as chat:
            for suffix in ("", " for FY2025"):
                with self.subTest(suffix=suffix):
                    result = self.client.post("/query/natural-language", json={
                        "question": "Show geographic variance across Europe and USA" + suffix,
                        "interactive": True,
                    }).json()
                    self.assertTrue(result["success"])
                    filters = result["query"]["filters"]
                    self.assertEqual(filters[0], {"or": [
                        {"member": "Country.region", "operator": "equals", "values": ["Europe"]},
                        {"member": "Country.countryName", "operator": "equals", "values": ["United States of America"]},
                    ]})
                    self.assertEqual(filters[1:], [
                        {"member": "Time.fiscalYear", "operator": "equals", "values": ["2025"]},
                    ] if suffix else [])
        chat.assert_not_called()

    def test_top_premium_customers_enforces_limit_per_region_and_preserves_scope(self):
        client = Mock()
        client.get_sql.return_value = {"sql": {"sql": ["SELECT", []]}}

        def load(query, **scope):
            if query["measures"] == ["Variance.recordCount"]:
                rows = [{"Country.region": "Europe"}, {"Country.region": "North America"}]
            else:
                region = query["filters"][-1]["values"][0]
                rows = [
                    {"Country.region": region, "Customer.customerCode": str(rank),
                     "Customer.customerName": f"Customer {rank}", "Variance.actualPremium": str(50 - rank)}
                    for rank in range(1, query["limit"] + 1)
                ]
            return QueryResult(True, "OK", rows, list(rows[0]), len(rows), 1.0, query)

        client.load.side_effect = load
        metadata_service = Mock()
        metadata_service.get_compact_schema.return_value = ([], CompactSchemaIndex(cubes=[]), False)
        llm = Mock()
        pipeline = CubeAgentPipeline(client, metadata_service, llm)
        result = pipeline.run("Top 2 premium paying customer by region for FY2025", security_context={"country": "Germany"})
        self.assertTrue(result.success)
        self.assertEqual([row["rank"] for row in result.data], [1, 2, 1, 2])
        queries = result.pipeline_trace["executed_cube_queries"]
        self.assertEqual(len(queries), 3)
        for query in queries[1:]:
            self.assertEqual(query["limit"], 2)
            self.assertEqual(query["order"], {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"})
            self.assertEqual(query["filters"][0]["values"], ["2025"])
        self.assertEqual(client.get_sql.call_count, 3)
        self.assertEqual(client.load.call_count, 3)
        for call in client.load.call_args_list + client.get_sql.call_args_list:
            self.assertEqual(call.kwargs["security_context"], {"country": "Germany"})
        llm.assert_not_called()

    def test_interactive_ollama_failure_never_executes_a_generic_summary(self):
        llm = LLMClient(LLMConfig(provider="ollama"))
        with (
            patch.object(api_module, "_get_llm_client", return_value=llm),
            patch.object(llm, "chat", side_effect=TimeoutError("timeout")) as chat,
            patch.object(self.mock_client, "execute_query") as execute_query,
        ):
            response = self.client.post("/query/natural-language", json={
                "question": "Show quarterly incurred claims for German corporate customers",
                "interactive": True,
            })
        result = response.json()
        self.assertFalse(result["success"])
        self.assertFalse(result["grounding_verified"])
        self.assertEqual(result["question_intent"], "clarification_needed")
        chat.assert_called_once()
        execute_query.assert_not_called()

    def test_interactive_null_aggregate_is_no_matching_data(self):
        query = {"measures": ["Variance.actualPremium"]}
        data = [{"Variance.actualPremium": None}]
        result = QueryResult(True, "Query returned 1 rows", data, ["Variance.actualPremium"], 1, 1.0, query)
        with patch.object(self.mock_client, "execute_query", return_value=result):
            response = self.client.post("/query/natural-language", json={
                "question": "Show actual premium for Health for FY2099",
                "interactive": True,
            })
        self.assertEqual(response.json()["row_count"], 0)
        self.assertIn("No matching data", response.json()["answer"])

    def test_cube_continue_wait_is_polled_instead_of_reported_as_empty(self):
        client = CubeJSClient({"host": "localhost", "port": 4000, "api_secret": "test"})
        with (
            patch.object(client, "_request", side_effect=[
                {"error": "Continue wait"}, {"data": [{"Variance.actualPremium": "42.00"}]},
            ]) as request,
            patch("agent.tools.cubejs_client.time.sleep"),
        ):
            result = client.load({"measures": ["Variance.actualPremium"]})
        self.assertTrue(result.success)
        self.assertEqual(result.row_count, 1)
        first, second = (call.kwargs["request_id"] for call in request.call_args_list)
        self.assertEqual(first.rsplit("-", 1)[0], second.rsplit("-", 1)[0])

    def test_interactive_grouping_preserves_period_filter_without_splitting_by_date(self):
        query = {
            "dimensions": ["PolicyVarianceView.customerSegment", "PolicyVarianceView.fiscalYear"],
            "timeDimensions": [{
                "dimension": "PolicyVarianceView.dateValue",
                "granularity": "day",
                "dateRange": ["2026-10-01", "2026-10-31"],
            }],
        }
        _remove_unrequested_time_grouping("Break down actual claims by customer segment in October", query)
        self.assertEqual(query["dimensions"], ["PolicyVarianceView.customerSegment"])
        self.assertEqual(query["timeDimensions"][0]["dateRange"], ["2026-10-01", "2026-10-31"])
        self.assertNotIn("granularity", query["timeDimensions"][0])

    def test_timeseries_supports_all_five_granularities(self):
        for g in ("daily", "monthly", "quarterly", "half_yearly", "yearly"):
            resp = self.client.get(f"/analysis/timeseries?granularity={g}")
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["success"])
            self.assertEqual(body["granularity"], g)
            self.assertTrue(body["grounding_verified"])
            self.assertIn("confidence", body)
            self.assertGreater(len(body["pnl_data"]), 0)
            self.assertGreater(len(body["balance_sheet_data"]), 0)

    def test_balance_sheet_endpoint_verifies_identity(self):
        resp = self.client.get("/analysis/balance-sheet?granularity=monthly")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertTrue(body["identity_balanced"])
        self.assertEqual(body["totals"]["BalanceSheet.totalAssets"], 72_000_000.0)

    def test_drilldown_endpoint_returns_policies_and_query(self):
        resp = self.client.post("/analysis/drilldown", json={"business_line": "Health", "limit": 10})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["row_count"], 1)
        self.assertEqual(body["data"][0]["Policy.policyNumber"], "POL-HLTH-0001")
        self.assertTrue(body["grounding_verified"])
        self.assertIn("query", body)

    def test_simulate_endpoint_returns_pnl_claims_and_balance_sheet(self):
        resp = self.client.post(
            "/simulate",
            json={
                "business_line": "Health",
                "granularity": "monthly",
                "premium_rate_change_pct": 8.0,
                "claims_frequency_change_pct": 12.0,
                "reserve_strengthening_pct": 5.0,
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertTrue(body["grounding_verified"])
        self.assertTrue(body["balance_sheet_identity_verified"])
        self.assertGreater(len(body["pnl_statement"]), 5)
        self.assertGreater(len(body["balance_sheet_statement"]), 5)
        self.assertIn("confidence", body)
        self.assertIn("grounded_summary", body)
        self.assertIn("recommended_actions", body)
        self.assertGreaterEqual(len(body["recommended_actions"]["immediate"]), 1)
        self.assertGreaterEqual(len(body["recommended_actions"]["short_term"]), 1)
        self.assertGreaterEqual(len(body["recommended_actions"]["long_term"]), 1)

    def test_insights_endpoint_includes_pnl_balance_sheet_and_confidence(self):
        with patch.object(self.mock_client, "execute_query", wraps=self.mock_client.execute_query) as query:
            resp = self.client.get("/analysis/insights?refresh=true")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["grounding_verified"])
        self.assertIn("confidence", body)
        self.assertIn("balance_sheet", body)
        self.assertEqual(body["total_actual_premium"], 12_000_000.0)
        self.assertIn("Balance Sheet Equity", body["executive_summary"])
        fiscal_filter = {
            "member": "Time.fiscalYear",
            "operator": "equals",
            "values": [str(body["fiscal_year"])],
        }
        for call in query.call_args_list:
            self.assertIn(fiscal_filter, call.args[0]["filters"])

    def test_insights_does_not_publish_zero_totals_on_failure_or_empty_data(self):
        for success, status in ((False, 503), (True, 404)):
            with self.subTest(success=success):
                result = QueryResult(success, "", [], [], 0, 0.0, {})
                with patch.object(self.mock_client, "execute_query", return_value=result):
                    resp = self.client.get("/analysis/insights?refresh=true")
                self.assertEqual(resp.status_code, status)
                self.assertNotIn("overall_status", resp.json())

    def test_insights_endpoint_uses_five_pillar_queries_and_ai_formatted_brief(self):
        class _BriefMockLLM:
            active_provider = "ollama"
            model = "llama3.2"
            is_configured = True

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False, temperature=0.0):
                import json as _json
                if json_mode:
                    if "total assets" in user_prompt.lower():
                        return _json.dumps({
                            "status": "success",
                            "reasoning": "Mapped to BalanceSheet.",
                            "cube_query": {
                                "measures": ["BalanceSheet.totalAssets", "BalanceSheet.claimsReserves", "BalanceSheet.shareholdersEquity"],
                            },
                        })
                    return _json.dumps({
                        "status": "success",
                        "reasoning": "Mapped to Variance.",
                        "cube_query": {
                            "measures": ["Variance.actualPremium", "Variance.budgetPremium", "Variance.forecastPremium"],
                            "dimensions": ["BusinessLine.businessLineName"],
                        },
                    })
                return (
                    "AI Executive Brief: Portfolio Actual Premium is $12,000,000.00 vs Budget $11,200,000.00."
                )

        orig_get_llm = api_module._get_llm_client
        orig_pipeline = api_module.agent_pipeline
        try:
            api_module._get_llm_client = lambda: _BriefMockLLM()
            api_module.agent_pipeline = None
            resp = self.client.get("/analysis/insights?refresh=true")
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["grounding_verified"])
            self.assertEqual(body["query_source"], "Deterministic Cube query (dashboard)")
            self.assertIn("AI Inference", body["answer_source"])
            self.assertIn("AI Executive Brief:", body["executive_summary"])
            self.assertEqual(len(body["cube_queries"]), 2)
        finally:
            api_module._get_llm_client = orig_get_llm
            api_module.agent_pipeline = orig_pipeline

    def test_simulate_uses_ai_agent_for_summary_and_playbook(self):
        class _SimMockLLM:
            active_provider = "ollama"
            model = "llama3.2"
            is_configured = True

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False, temperature=0.0):
                import json as _json
                return _json.dumps({
                    "grounded_summary": (
                        "AI Scenario Summary: Baseline Gross Premium is $12,000,000.00."
                    ),
                    "recommended_actions": {
                        "immediate": [{
                            "priority": "High",
                            "title": "Immediate Claims Triage",
                            "trigger": "Baseline Gross Premium $12,000,000.00",
                            "action": "Monitor Gross Premium of $12,000,000.00.",
                        }],
                        "short_term": [{
                            "priority": "Medium",
                            "title": "Short-Term Rate Calibration",
                            "trigger": "Gross Premium $12,000,000.00",
                            "action": "Review pricing against $12,000,000.00 baseline gross premium.",
                        }],
                        "long_term": [{
                            "priority": "Medium",
                            "title": "Long-Term Treaty Optimization",
                            "trigger": "Portfolio Premium $12,000,000.00",
                            "action": "Align treaty structure to protect $12,000,000.00 gross premium.",
                        }],
                    },
                })

        orig_get_llm = api_module._get_llm_client
        orig_pipeline = api_module.agent_pipeline
        try:
            api_module._get_llm_client = lambda: _SimMockLLM()
            api_module.agent_pipeline = None
            resp = self.client.post("/simulate", json={"claims_frequency_pct": 10.0})
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["grounding_verified"])
            self.assertIn("AI Inference", body["answer_source"])
            self.assertIn("AI Scenario Summary:", body["grounded_summary"])
            self.assertEqual(body["recommended_actions"]["immediate"][0]["title"], "Immediate Claims Triage")
            self.assertEqual(body["recommended_actions"]["short_term"][0]["title"], "Short-Term Rate Calibration")
            self.assertEqual(body["recommended_actions"]["long_term"][0]["title"], "Long-Term Treaty Optimization")
        finally:
            api_module._get_llm_client = orig_get_llm
            api_module.agent_pipeline = orig_pipeline

    def test_llm_config_runtime_switching(self):
        orig_client = api_module.llm_client
        try:
            resp = self.client.post(
                "/llm/config",
                json={
                    "provider": "ollama",
                    "model": "llama3.2",
                    "base_url": "http://host.docker.internal:11434",
                },
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertEqual(body["active_provider"], "ollama")
            self.assertEqual(body["model"], "llama3.2")
            self.assertTrue(body["configured"])

            health = self.client.get("/health").json()
            self.assertEqual(health["ai_provider"], "ollama")
            self.assertEqual(health["ai_model"], "llama3.2")

            # Switch to deterministic-only mode
            off = self.client.post("/llm/config", json={"provider": "none"}).json()
            self.assertEqual(off["active_provider"], "none")
            self.assertFalse(off["configured"])
        finally:
            api_module.llm_client = orig_client

    def test_nl_query_guardrail_rejects_out_of_scope_questions(self):
        off_topic_prompts = [
            "What is the weather in Tokyo?",
            "Best travel destinations in Europe",
            "Health tips for daily running",
            "Write a python script to sort an array",
            "Who won the world cup?",
        ]
        for q in off_topic_prompts:
            resp = self.client.post("/query/natural-language", json={"question": q})
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertFalse(body["success"], msg=f"Should reject off-topic question: {q}")
            self.assertEqual(body["error"], "Question is not related to Variance, Budget and Forcast data")
            self.assertEqual(body["answer"], "Question is not related to Variance, Budget and Forcast data")
            self.assertEqual(body["row_count"], 0)
            self.assertEqual(body["data"], [])
            self.assertEqual(body["query"], {})

    def test_nl_query_guardrail_rejects_llm_out_of_scope_classification(self):
        class _OutOfScopeLLM:
            active_provider = "ollama"
            is_configured = True

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False):
                return '{"out_of_scope": true}'

        orig_get_client = api_module._get_llm_client
        try:
            api_module._get_llm_client = lambda: _OutOfScopeLLM()
            resp = self.client.post(
                "/query/natural-language",
                json={"question": "Show me variance for something unrelated?"},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertFalse(body["success"])
            self.assertEqual(body["error"], "Question is not related to Variance, Budget and Forcast data")
        finally:
            api_module._get_llm_client = orig_get_client

    def test_nl_query_rejects_llm_hallucination_and_uses_grounded_fallback(self):
        orig_get_client = api_module._get_llm_client
        try:
            api_module._get_llm_client = lambda: _HallucinatingLLMClient()
            resp = self.client.post(
                "/query/natural-language",
                json={"question": "Show executive summary by business line"},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["grounding_verified"])
            self.assertNotIn("888,777,666", body["answer"])
            self.assertIn("$12,000,000", body["answer"])
            self.assertIn("Deterministic", body["answer_source"])
            self.assertIn("rejected by grounding verifier", body["llm_status_note"])
            self.assertTrue(body["justification"])
        finally:
            api_module._get_llm_client = orig_get_client

    def test_nl_query_grounded_llm_provenance_and_point_to_point_justification(self):
        class _GroundedLLMClient:
            active_provider = "ollama"
            model = "llama3.2"
            is_configured = True

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False):
                if json_mode:
                    return (
                        '{"measures": ["Variance.actualPremium", "Variance.budgetPremium", '
                        '"Variance.forecastPremium", "Variance.budgetVarPremium"], '
                        '"dimensions": ["BusinessLine.businessLineName"]}'
                    )
                return (
                    "1. Executive Portfolio Summary: Health actual premium is $12,000,000 vs Budget $11,500,000.\n"
                    "   ↳ Basis: Cube.js Variance.actualPremium vs Variance.budgetPremium."
                )

        orig_get_client = api_module._get_llm_client
        try:
            api_module._get_llm_client = lambda: _GroundedLLMClient()
            resp = self.client.post(
                "/query/natural-language",
                json={"question": "Compare actual vs budget premium by business line"},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["success"])
            self.assertTrue(body["grounding_verified"])
            self.assertIn("AI Inference (ollama/llama3.2) -> Cube.js JSON", body["query_source"])
            self.assertIn("AI Inference (ollama/llama3.2) — Grounding Verified", body["answer_source"])
            self.assertIsNone(body["llm_status_note"])
            self.assertIsInstance(body["justification"], list)
            self.assertGreater(len(body["justification"]), 0)
            self.assertIn("basis", body["justification"][0])
        finally:
            api_module._get_llm_client = orig_get_client

    def test_nl_query_extracts_fenced_json_and_rejects_upstream_error_banners(self):
        class _ProseFencedLLMClient:
            active_provider = "anthropic"
            model = "custom-model"
            is_configured = True

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False):
                if json_mode:
                    return (
                        "Here is the Cube.js query for your question:\n"
                        "```json\n"
                        '{"measures": ["Variance.actualPremium", "Variance.budgetPremium"], '
                        '"dimensions": ["BusinessLine.businessLineName"]}\n'
                        "```"
                    )
                return (
                    "1. Premium Comparison: Health Actual Premium is $12,000,000 vs Budget $11,500,000.\n"
                    "   ↳ Basis: Cube.js Variance.actualPremium vs Variance.budgetPremium."
                )

        class _ErrorBannerLLMClient:
            active_provider = "anthropic"
            model = "antigravity/gemini-4-hydrogen-sonar"
            is_configured = True

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False):
                return (
                    "This version of Antigravity is no longer supported. Please download and install "
                    "the latest version at https://antigravity.google/download to continue using Gemini 4."
                )

        orig_get_client = api_module._get_llm_client
        try:
            api_module._get_llm_client = lambda: _ProseFencedLLMClient()
            fenced_resp = self.client.post(
                "/query/natural-language",
                json={"question": "Compare actual vs budget premium by business line"},
            )
            self.assertEqual(fenced_resp.status_code, 200)
            fenced_body = fenced_resp.json()
            self.assertIn("AI Inference (anthropic/custom-model) -> Cube.js JSON", fenced_body["query_source"])
            self.assertIn("AI Inference (anthropic/custom-model) — Grounding Verified", fenced_body["answer_source"])

            api_module._get_llm_client = lambda: _ErrorBannerLLMClient()
            banner_resp = self.client.post(
                "/query/natural-language",
                json={"question": "Show executive summary by business line"},
            )
            self.assertEqual(banner_resp.status_code, 200)
            banner_body = banner_resp.json()
            self.assertNotIn("no longer supported", banner_body["answer"])
            self.assertIn("Deterministic", banner_body["query_source"])
            self.assertIn("Deterministic", banner_body["answer_source"])
            self.assertIn("upstream provider error", banner_body["llm_status_note"])
        finally:
            api_module._get_llm_client = orig_get_client

    def test_nl_query_routes_custom_typed_questions_accurately(self):
        orig_client = api_module.llm_client
        try:
            self.client.post("/llm/config", json={"provider": "none"})
            # Balance Sheet & Solvency question
            bs_resp = self.client.post(
                "/query/natural-language",
                json={"question": "What is our current balance sheet equity and solvency ratio?"},
            )
            self.assertEqual(bs_resp.status_code, 200)
            bs_body = bs_resp.json()
            self.assertTrue(bs_body["success"])
            self.assertIn("BalanceSheet.shareholdersEquity", bs_body["query"]["measures"])
            self.assertIn("Balance Sheet & Solvency Statement", bs_body["answer"])
            self.assertIn("Shareholders' Equity", bs_body["answer"])
            self.assertIn("1.", bs_body["answer"])
            self.assertIn("Basis:", bs_body["answer"])
            self.assertEqual(bs_body["question_intent"], "balance_sheet")
            self.assertIn("Deterministic Intent Router", bs_body["query_source"])
            self.assertIn("Deterministic Point-to-Point Statement Formatter", bs_body["answer_source"])
            self.assertGreater(len(bs_body["justification"]), 0)

            # Claims & Loss Ratio question
            claims_resp = self.client.post(
                "/query/natural-language",
                json={"question": "Show incurred claims and loss ratio for Health in FY2026"},
            )
            self.assertEqual(claims_resp.status_code, 200)
            claims_body = claims_resp.json()
            self.assertTrue(claims_body["success"])
            self.assertIn("Insurance Claims & Loss Ratio Statement", claims_body["answer"])
            self.assertIn("Gross Loss Ratio", claims_body["answer"])
            self.assertEqual(claims_body["question_intent"], "claims")

            # Half-yearly trend question
            trend_resp = self.client.post(
                "/query/natural-language",
                json={"question": "Show half-yearly trend for Travel"},
            )
            self.assertEqual(trend_resp.status_code, 200)
            trend_body = trend_resp.json()
            self.assertTrue(trend_body["success"])
            self.assertIn("Time-Series Trend Comparison", trend_body["answer"])
            self.assertEqual(trend_body["question_intent"], "trend")
        finally:
            api_module.llm_client = orig_client

    def test_nl_query_guardrail_rejects_out_of_scope_questions(self):
        off_topic_prompts = [
            "What is the weather in Tokyo?",
            "Best travel destinations in Europe",
            "Health tips for daily running",
            "Write a python script to sort an array",
            "Who won the world cup?",
        ]
        for q in off_topic_prompts:
            resp = self.client.post("/query/natural-language", json={"question": q})
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertFalse(body["success"], msg=f"Should reject off-topic question: {q}")
            self.assertEqual(body["error"], "Question is not related to Variance, Budget and Forcast data")
            self.assertEqual(body["answer"], "Question is not related to Variance, Budget and Forcast data")
            self.assertEqual(body["row_count"], 0)
            self.assertEqual(body["data"], [])
            self.assertEqual(body["query"], {})

    def test_nl_query_guardrail_rejects_llm_out_of_scope_classification(self):
        class _OutOfScopeLLM:
            active_provider = "ollama"
            is_configured = True

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False):
                return '{"out_of_scope": true}'

        orig_get_client = api_module._get_llm_client
        try:
            api_module._get_llm_client = lambda: _OutOfScopeLLM()
            resp = self.client.post(
                "/query/natural-language",
                json={"question": "Show me variance for something unrelated?"},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertFalse(body["success"])
            self.assertEqual(body["error"], "Question is not related to Variance, Budget and Forcast data")
        finally:
            api_module._get_llm_client = orig_get_client

    def test_enterprise_overview_and_templates_and_nl_routing(self):
        # 1. List templates includes enterprise templates
        t_resp = self.client.get("/query/templates")
        self.assertEqual(t_resp.status_code, 200)
        template_names = {t["name"] for t in t_resp.json()["templates"]}
        self.assertIn("enterprise_revenue_components", template_names)
        self.assertIn("budget_buildup_bridge", template_names)

        # 2. Enterprise overview endpoint returns 13 revenue components, YoY, buildup, and governance
        ov_resp = self.client.get("/analysis/enterprise/overview?dimension=Company")
        self.assertEqual(ov_resp.status_code, 200)
        ov = ov_resp.json()
        self.assertEqual(ov["dimension"], "Company")
        self.assertEqual(len(ov["revenue_components"]), 13)
        self.assertEqual(len(ov["budget_buildup"]), 7)
        self.assertEqual(ov["yoy_summary"]["prior_year"], 10_800_000.0)
        self.assertIn("Company", ov["available_dimensions"])
        self.assertIn("ClosePeriod", ov["available_dimensions"])
        self.assertGreaterEqual(len(ov["governance"]["close_periods"]), 1)
        self.assertGreaterEqual(len(ov["governance"]["etl_batches"]), 1)
        self.assertTrue(ov["grounding_verified"])

        # 3. VarianceDriversSkill accepts enterprise dimensions via endpoint
        vd_resp = self.client.post(
            "/analysis/variance-drivers",
            json={"dimensions": ["Company", "BusinessUnit"], "top_n": 5},
        )
        self.assertEqual(vd_resp.status_code, 200)
        vd = vd_resp.json()
        self.assertIn("Company", vd["dimensions_analyzed"])
        self.assertIn("BusinessUnit", vd["dimensions_analyzed"])
        self.assertGreaterEqual(len(vd["drivers_by_dimension"]["Company"]), 1)

        # 4. NL deterministic routing supports enterprise prompts
        orig_get_client = api_module._get_llm_client
        try:
            api_module._get_llm_client = lambda: None
            rev_nl = self.client.post(
                "/query/natural-language",
                json={"question": "Show 13 revenue components and prior year YoY by company"},
            )
            self.assertEqual(rev_nl.status_code, 200)
            self.assertTrue(rev_nl.json()["success"])
            self.assertIn("Company.companyName", rev_nl.json()["query"]["dimensions"])

            buildup_nl = self.client.post(
                "/query/natural-language",
                json={"question": "Show budget build-up bridge with starting budget and new business"},
            )
            self.assertEqual(buildup_nl.status_code, 200)
            self.assertTrue(buildup_nl.json()["success"])
            self.assertIn("Budget.startingBudget", buildup_nl.json()["query"]["measures"])
        finally:
            api_module._get_llm_client = orig_get_client


if __name__ == "__main__":
    unittest.main()
