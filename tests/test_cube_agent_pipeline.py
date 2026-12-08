import base64
import hashlib
import hmac
import json
import logging
import unittest
from fastapi.testclient import TestClient

import agent.api as api_module
from agent.services.cube_agent_pipeline import (
    CubeAgentPipeline,
    _enforce_prompt_granularity,
    extract_json_object,
    normalize_cube_query,
    validate_cube_query,
)
from agent.services.cube_metadata_service import CompactSchemaIndex, CubeMetadataService
from agent.tools.cubejs_client import CubeJSClient, QueryResult, sign_cube_jwt


SAMPLE_RAW_META = {
    "cubes": [
        {
            "name": "PortfolioPerformanceView",
            "type": "view",
            "title": "Portfolio Performance & Variance View",
            "description": "Flat semantic view for Actual, Budget, Forecast P&L and Variance by Business Line, Country, and Time.",
            "isVisible": True,
            "public": True,
            "measures": [
                {
                    "name": "PortfolioPerformanceView.actualPremium",
                    "title": "Portfolio Performance View Actual Premium",
                    "shortTitle": "Actual Premium",
                    "description": "Actual gross earned insurance premium.",
                    "type": "number",
                    "format": "currency",
                    "sql": "actual_premium",
                    "isVisible": True,
                },
                {
                    "name": "PortfolioPerformanceView.budgetPremium",
                    "title": "Portfolio Performance View Budget Premium",
                    "shortTitle": "Budget Premium",
                    "description": "Budgeted gross insurance premium.",
                    "type": "number",
                    "format": "currency",
                    "sql": "budget_premium",
                    "isVisible": True,
                },
                {
                    "name": "PortfolioPerformanceView.hiddenInternal",
                    "title": "Hidden Internal",
                    "description": "Should be stripped",
                    "type": "number",
                    "isVisible": False,
                },
            ],
            "dimensions": [
                {
                    "name": "PortfolioPerformanceView.businessLineName",
                    "title": "Business Line",
                    "shortTitle": "Business Line",
                    "description": "Insurance business line (Health, Motor & Fleet, Travel).",
                    "type": "string",
                    "sql": "bl_name",
                    "isVisible": True,
                },
                {
                    "name": "PortfolioPerformanceView.dateValue",
                    "title": "Date",
                    "shortTitle": "Date",
                    "description": "Full calendar date for time-series analysis.",
                    "type": "time",
                    "granularities": [{"name": "day"}, {"name": "month"}, {"name": "quarter"}, {"name": "year"}],
                    "isVisible": True,
                },
                {
                    "name": "PortfolioPerformanceView.fiscalYear",
                    "title": "Fiscal Year",
                    "shortTitle": "Fiscal Year",
                    "description": "Fiscal year number.",
                    "type": "number",
                    "isVisible": True,
                },
            ],
        },
        {
            "name": "BalanceSheetSolvencyView",
            "type": "view",
            "title": "Balance Sheet & Solvency View",
            "description": "Assets, claims reserves, liabilities, shareholders equity, and solvency ratio.",
            "isVisible": True,
            "public": True,
            "measures": [
                {
                    "name": "BalanceSheetSolvencyView.totalAssets",
                    "shortTitle": "Total Assets",
                    "description": "Total balance sheet assets.",
                    "type": "number",
                    "isVisible": True,
                },
                {
                    "name": "BalanceSheetSolvencyView.shareholdersEquity",
                    "shortTitle": "Shareholders' Equity",
                    "description": "Net worth / shareholders equity.",
                    "type": "number",
                    "isVisible": True,
                },
            ],
            "dimensions": [
                {
                    "name": "BalanceSheetSolvencyView.isLatestSnapshot",
                    "shortTitle": "Is Latest Snapshot",
                    "description": "True for latest balance sheet snapshot.",
                    "type": "boolean",
                    "isVisible": True,
                },
            ],
        },
        {
            "name": "Variance",
            "type": "cube",
            "title": "Portfolio Variance & P&L",
            "description": "Actual vs Budget vs Forecast underwriting and P&L cube.",
            "isVisible": True,
            "measures": [
                {
                    "name": "Variance.actualPremium",
                    "shortTitle": "Actual Premium",
                    "description": "Actual gross premium.",
                    "type": "sum",
                    "sql": "actual_premium",
                    "isVisible": True,
                }
            ],
            "dimensions": [
                {
                    "name": "Variance.varianceKey",
                    "shortTitle": "Variance Key",
                    "type": "number",
                    "shown": False,
                }
            ],
        },
        {
            "name": "BusinessLine",
            "type": "cube",
            "title": "Business Line",
            "description": "Insurance business lines.",
            "isVisible": True,
            "measures": [],
            "dimensions": [
                {
                    "name": "BusinessLine.businessLineName",
                    "shortTitle": "Business Line",
                    "description": "Business line name.",
                    "type": "string",
                    "isVisible": True,
                }
            ],
        },
    ]
}


class _StubCubeClient:
    def __init__(self, fail_first_load=False, empty_rows=False, raw_meta=None):
        self.meta_calls = 0
        self.dry_run_calls = []
        self.call_order = []
        self.load_calls = []
        self.fail_first_load = fail_first_load
        self.fail_dry_run = False
        self.empty_rows = empty_rows
        self.raw_meta = raw_meta

    def test_connection(self):
        return True

    def get_meta(self, auth_token=None, security_context=None):
        self.meta_calls += 1
        return self.raw_meta if self.raw_meta is not None else SAMPLE_RAW_META

    def get_sql(self, query, auth_token=None, security_context=None):
        self.dry_run_calls.append({"query": query, "auth_token": auth_token, "security_context": security_context})
        self.call_order.append("dry_run")
        if self.fail_dry_run:
            raise ValueError("invalid compiled SQL")
        return {"sql": {"sql": ["SELECT 1", []]}}

    def load(self, query, cache=None, auth_token=None, security_context=None):
        self.call_order.append("load")
        self.load_calls.append({
            "query": query,
            "auth_token": auth_token,
            "security_context": security_context,
        })
        if self.fail_first_load and len(self.load_calls) == 1:
            return QueryResult(
                success=False,
                summary="Query failed",
                data=[],
                columns=[],
                row_count=0,
                execution_time_ms=4.0,
                query=query,
                error="Cube validation error: invalid sort field",
            )
        if self.empty_rows:
            return QueryResult(True, "Query returned 0 rows", [], [], 0, 2.5, query)
        rows = [
            {
                "PortfolioPerformanceView.businessLineName": "Health",
                "PortfolioPerformanceView.actualPremium": 12_500_000.0,
                "PortfolioPerformanceView.budgetPremium": 11_800_000.0,
            }
        ]
        return QueryResult(
            success=True,
            summary="Query returned 1 rows",
            data=rows,
            columns=list(rows[0].keys()),
            row_count=1,
            execution_time_ms=6.5,
            query=query,
        )

    def execute_query(self, query, cache=None, auth_token=None, security_context=None):
        return self.load(query, cache=cache, auth_token=auth_token, security_context=security_context)


class _RecordingLLM:
    active_provider = "openai_compatible"
    model = "gpt-4o-mini"
    is_configured = True

    def __init__(self, stage2_responses, stage4_response):
        self.stage2_responses = list(stage2_responses)
        self.stage4_response = stage4_response
        self.calls = []

    def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False, temperature=None):
        self.calls.append({
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "max_tokens": max_tokens,
            "json_mode": json_mode,
            "temperature": temperature,
        })
        if json_mode:
            return self.stage2_responses.pop(0)
        return self.stage4_response


class TestCubeAgentPipeline(unittest.TestCase):
    def test_stage1_strips_sql_caches_with_ttl_and_filters_by_token_budget(self):
        client = _StubCubeClient()
        svc = CubeMetadataService(cube_client=client, ttl_seconds=60.0, default_max_tokens=5000)

        cubes, idx, cache_hit = svc.get_compact_schema()
        self.assertFalse(cache_hit)
        self.assertEqual(client.meta_calls, 1)

        # Ensure SQL & hidden members are stripped
        serialized = json.dumps(cubes)
        self.assertNotIn('"sql"', serialized)
        self.assertNotIn("hiddenInternal", serialized)
        self.assertNotIn("varianceKey", serialized)
        self.assertIn("PortfolioPerformanceView.actualPremium", idx.measure_names)
        self.assertIn("PortfolioPerformanceView.dateValue", idx.time_dimension_granularities)

        # Second call hits TTL cache
        _, _, cache_hit_2 = svc.get_compact_schema()
        self.assertTrue(cache_hit_2)
        self.assertEqual(client.meta_calls, 1)

        # Tight token budget triggers semantic filtering to top-K relevant Cube/View
        opt = svc.get_optimized_context(
            user_prompt="What are total assets and shareholders equity on the balance sheet?",
            max_tokens=350,
            top_k=1,
        )
        self.assertTrue(opt.filtered)
        self.assertEqual(opt.selected_cubes, ["BalanceSheetSolvencyView"])

        # Dimension-keyword prompts (e.g. "Motor & Fleet") must never evict Views/Cubes in favor of measure-less BusinessLine
        opt_bl = svc.get_optimized_context(
            user_prompt="Show quarterly trend for Motor & Fleet",
            max_tokens=500,
            top_k=1,
        )
        self.assertTrue(opt_bl.filtered)
        self.assertEqual(opt_bl.selected_cubes, ["PortfolioPerformanceView"])
        self.assertTrue(any(c.get("measures") for c in opt_bl.cubes))

        # Customer profitability + claims prompt (with typo) must select PortfolioPerformanceView, not BalanceSheet
        opt_cust = svc.get_optimized_context(
            user_prompt="Who are the most proffittable customers who made less claims across all streams?",
            max_tokens=500,
            top_k=1,
        )
        self.assertEqual(opt_cust.selected_cubes, ["PortfolioPerformanceView"])

    def test_stage2_validator_blocks_hallucinations_and_raw_sql(self):
        client = _StubCubeClient()
        svc = CubeMetadataService(cube_client=client)
        _, idx, _ = svc.get_compact_schema()

        ok_q = {
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "dimensions": ["PortfolioPerformanceView.businessLineName"],
            "timeDimensions": [{"dimension": "PortfolioPerformanceView.dateValue", "granularity": "quarter"}],
        }
        valid, errs = validate_cube_query(ok_q, idx)
        self.assertTrue(valid, msg=f"Unexpected errors: {errs}")

        bad_q = {
            "measures": ["PortfolioPerformanceView.inventedMetric"],
            "sql": "SELECT * FROM fact_variance",
            "timeDimensions": [{"dimension": "PortfolioPerformanceView.dateValue", "granularity": "century"}],
        }
        valid2, errs2 = validate_cube_query(bad_q, idx)
        self.assertFalse(valid2)
        self.assertTrue(any("Forbidden raw SQL" in e for e in errs2))
        self.assertTrue(any("Hallucinated measure" in e for e in errs2))
        self.assertTrue(any("Invalid granularity" in e for e in errs2))

        # Minor LLM casing/whitespace/null quirks should normalize cleanly before validation
        quirky_q = normalize_cube_query({
            " Measures": [" PortfolioPerformanceView.actualPremium "],
            "Dimensions": ["PortfolioPerformanceView.businessLineName"],
            "timeDimensions": [{"name": "PortfolioPerformanceView.dateValue", "granularities": ["year"]}],
            "Filters": [
                {"name": "PortfolioPerformanceView.businessLineName", "operator": "eq", "values": [2024]},
                {"or": [{"businessLineName": "Travel"}], "dimension": "PortfolioPerformanceView.businessLineName", "value": "null"},
            ],
            "Order": [{"dimension": "actualPremium"}, {"ascending": False}],
            "Limit": None,
        })
        valid3, errs3 = validate_cube_query(quirky_q, idx)
        self.assertTrue(valid3, msg=f"Unexpected errors: {errs3}")
        self.assertEqual(quirky_q["timeDimensions"][0]["dimension"], "PortfolioPerformanceView.dateValue")
        self.assertEqual(quirky_q["timeDimensions"][0]["granularity"], "year")
        self.assertEqual(quirky_q["filters"][0]["member"], "PortfolioPerformanceView.businessLineName")
        self.assertEqual(quirky_q["filters"][0]["operator"], "equals")
        self.assertEqual(quirky_q["filters"][0]["values"], ["2024"])
        self.assertEqual(list(quirky_q["filters"][1].keys()), ["or"])
        self.assertEqual(quirky_q["filters"][1]["or"][0]["operator"], "equals")
        self.assertEqual(quirky_q["filters"][1]["or"][0]["values"], ["Travel"])
        self.assertEqual(quirky_q["order"], {"PortfolioPerformanceView.actualPremium": "desc"})
        self.assertNotIn("limit", quirky_q)

        missing_vals_ok, missing_vals_errs = validate_cube_query(
            {"measures": ["PortfolioPerformanceView.actualPremium"], "filters": [{"member": "PortfolioPerformanceView.businessLineName", "operator": "equals"}]},
            idx,
        )
        self.assertFalse(missing_vals_ok)
        self.assertTrue(any("non-empty 'values'" in e for e in missing_vals_errs))

        # Stray sibling keys inside leaf filters (e.g. {"dimension": ..., "region": "North America"}) are stripped; empty values [""] fail validation
        stray_filter_q = normalize_cube_query({
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "filters": [{"dimension": "PortfolioPerformanceView.countryName", "region": "North America", "operator": "equals", "values": [""]}],
        })
        self.assertNotIn("region", stray_filter_q["filters"][0])
        self.assertEqual(stray_filter_q["filters"][0]["values"], [])
        stray_ok, stray_errs = validate_cube_query(stray_filter_q, idx)
        self.assertFalse(stray_ok)
        self.assertTrue(any("non-empty 'values'" in e for e in stray_errs))

        # Null placeholder order objects like {"asc": None, "desc": None} normalize away cleanly
        null_order_q = normalize_cube_query({
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "dimensions": [{"name": "PortfolioPerformanceView.businessLineName"}],
            "order": {"asc": None, "desc": None},
        })
        null_order_ok, null_order_errs = validate_cube_query(null_order_q, idx)
        self.assertTrue(null_order_ok, msg=f"Unexpected errors: {null_order_errs}")
        self.assertEqual(null_order_q["dimensions"], ["PortfolioPerformanceView.businessLineName"])
        self.assertNotIn("order", null_order_q)

        list_dir_order_q = normalize_cube_query({
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "order": {"desc": ["PortfolioPerformanceView.actualPremium"], "asc": None},
        })
        list_dir_ok, list_dir_errs = validate_cube_query(list_dir_order_q, idx)
        self.assertTrue(list_dir_ok, msg=f"Unexpected errors: {list_dir_errs}")
        self.assertEqual(list_dir_order_q["order"], {"PortfolioPerformanceView.actualPremium": "desc"})

        # Expression-metadata order lists and syntax-corrupted order keys strip cleanly
        expr_order_q = normalize_cube_query({
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "order": [{"expression": "1", "label": "", "type": "number"}],
        })
        self.assertTrue(validate_cube_query(expr_order_q, idx)[0])
        self.assertNotIn("order", expr_order_q)

        corrupt_order_q = normalize_cube_query({
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "order": {"},": "-> prose tail"},
        })
        self.assertTrue(validate_cube_query(corrupt_order_q, idx)[0])
        self.assertNotIn("order", corrupt_order_q)

        # extract_json_object extracts only the first valid JSON object before trailing braces/prose
        parsed_first = extract_json_object('{"measures":["PortfolioPerformanceView.actualPremium"]} -> Note: {"ignored": 1}')
        self.assertEqual(parsed_first, {"measures": ["PortfolioPerformanceView.actualPremium"]})

        # Empty placeholder filter stubs like {"or": [{"dimension": "..."}, {"dimension": "..."}]} strip cleanly
        empty_stub_filter_q = normalize_cube_query({
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "dimensions": ["PortfolioPerformanceView.businessLineName"],
            "filters": [{"or": [{"dimension": "PortfolioPerformanceView.businessLineName"}]}],
        })
        self.assertEqual(empty_stub_filter_q["filters"], [])
        self.assertTrue(validate_cube_query(empty_stub_filter_q, idx)[0])

        # Stringified dict filter values unwrap cleanly
        wrapped_val_q = normalize_cube_query({
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "filters": [{"member": "PortfolioPerformanceView.businessLineName", "operator": "equals", "values": ["{'value': 'Health'}"]}],
        })
        self.assertEqual(wrapped_val_q["filters"][0]["values"], ["Health"])

        # Unprefixed valid measures/dimensions resolve safely when candidate prefix matches schema_index
        unprefixed_q = normalize_cube_query(
            {"measures": ["actualPremium"], "dimensions": ["businessLineName"]},
            schema_index=idx,
            candidate_prefixes=["PortfolioPerformanceView"],
        )
        valid4, errs4 = validate_cube_query(unprefixed_q, idx)
        self.assertTrue(valid4, msg=f"Unexpected errors: {errs4}")
        self.assertEqual(unprefixed_q["measures"], ["PortfolioPerformanceView.actualPremium"])
        self.assertEqual(unprefixed_q["dimensions"], ["PortfolioPerformanceView.businessLineName"])

        # Truly nonexistent unprefixed member must NOT be resolved and must fail validation
        hallucinated_unprefixed = normalize_cube_query(
            {"measures": ["doesNotExistAnywhere"]},
            schema_index=idx,
            candidate_prefixes=["PortfolioPerformanceView"],
        )
        valid5, _ = validate_cube_query(hallucinated_unprefixed, idx)
        self.assertFalse(valid5)

        # Wrong cube prefix on a valid member resolves to selected View, while fake suffix still fails
        cross_prefix = normalize_cube_query(
            {"measures": ["Variance.budgetPremium"], "dimensions": ["Variance.businessLineName"]},
            schema_index=idx,
            candidate_prefixes=["PortfolioPerformanceView"],
        )
        valid6, errs6 = validate_cube_query(cross_prefix, idx)
        self.assertTrue(valid6, msg=f"Unexpected errors: {errs6}")
        self.assertEqual(cross_prefix["measures"], ["PortfolioPerformanceView.budgetPremium"])
        self.assertEqual(cross_prefix["dimensions"], ["PortfolioPerformanceView.businessLineName"])

        fake_suffix = normalize_cube_query(
            {"measures": ["PortfolioPerformanceView.actualPremium"], "dimensions": ["Variance.timePeriod"]},
            schema_index=idx,
            candidate_prefixes=["PortfolioPerformanceView"],
        )
        valid7, errs7 = validate_cube_query(fake_suffix, idx)
        self.assertFalse(valid7)
        self.assertTrue(any("timePeriod" in e for e in errs7))

        # Non-time dimension inside timeDimensions is blocked by validate_cube_query when unmapped
        bad_td = {
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "timeDimensions": [{"dimension": "PortfolioPerformanceView.fiscalYear", "granularity": "year"}],
        }
        valid8, errs8 = validate_cube_query(bad_td, idx)
        self.assertFalse(valid8)
        self.assertTrue(any("not a time-type dimension" in e for e in errs8))

        # normalize_cube_query remaps non-time dimension in timeDimensions to that View's time dimension
        fixed_td = normalize_cube_query(bad_td, schema_index=idx, candidate_prefixes=["PortfolioPerformanceView"])
        valid9, errs9 = validate_cube_query(fixed_td, idx)
        self.assertTrue(valid9, msg=f"Unexpected errors: {errs9}")
        self.assertEqual(fixed_td["timeDimensions"][0]["dimension"], "PortfolioPerformanceView.dateValue")

        # List of 1-key dicts in order merges cleanly
        list_dict_order = normalize_cube_query({
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "dimensions": ["PortfolioPerformanceView.fiscalYear", "PortfolioPerformanceView.businessLineName"],
            "order": [{"PortfolioPerformanceView.fiscalYear": "asc"}, {"PortfolioPerformanceView.businessLineName": "desc"}],
        })
        valid10, errs10 = validate_cube_query(list_dict_order, idx)
        self.assertTrue(valid10, msg=f"Unexpected errors: {errs10}")
        self.assertEqual(
            list_dict_order["order"],
            {"PortfolioPerformanceView.fiscalYear": "asc", "PortfolioPerformanceView.businessLineName": "desc"},
        )

        # Swapped direction-keyed order {"asc": "member"} normalizes cleanly
        swapped_order = normalize_cube_query(
            {"measures": ["PortfolioPerformanceView.budgetPremium"], "order": [{"asc": "budgetPremium"}]},
            schema_index=idx,
            candidate_prefixes=["PortfolioPerformanceView"],
        )
        valid11, errs11 = validate_cube_query(swapped_order, idx)
        self.assertTrue(valid11, msg=f"Unexpected errors: {errs11}")
        self.assertEqual(swapped_order["order"], {"PortfolioPerformanceView.budgetPremium": "asc"})

    def test_stage3_jwt_signing_and_self_correction_retry_loop(self):
        # Verify JWT HS256 token payload & signature compatibility with Cube.js checkAuth
        secret = "test-secret-123"
        token = sign_cube_jwt({"tenantId": "acme", "businessLine": "Health"}, secret)
        parts = token.split(".")
        self.assertEqual(len(parts), 3)
        expected_sig = base64.urlsafe_b64encode(
            hmac.new(secret.encode(), f"{parts[0]}.{parts[1]}".encode(), hashlib.sha256).digest()
        ).rstrip(b"=").decode()
        self.assertEqual(parts[2], expected_sig)

        # Stage 2 returns hallucinated field first, then repairs on single retry
        client = _StubCubeClient()
        svc = CubeMetadataService(cube_client=client)
        llm = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "measures": ["PortfolioPerformanceView.nonExistentField"],
                    "dimensions": ["PortfolioPerformanceView.businessLineName"],
                }),
                json.dumps({
                    "measures": [
                        "PortfolioPerformanceView.actualPremium",
                        "PortfolioPerformanceView.budgetPremium",
                    ],
                    "dimensions": ["PortfolioPerformanceView.businessLineName"],
                }),
            ],
            stage4_response="Health actual premium is $12,500,000 vs budget $11,800,000.",
        )

        pipeline = CubeAgentPipeline(
            cube_client=client,
            metadata_service=svc,
            llm_provider=lambda: llm,
        )
        res = pipeline.run(
            question="Show Health actual premium and budget premium in USD",
            security_context={"tenantId": "acme", "businessLine": "Health"},
        )

        self.assertTrue(res.success)
        self.assertTrue(res.grounding_verified)
        self.assertTrue(res.pipeline_trace["retry_attempted"])
        self.assertEqual(
            res.pipeline_trace["repaired_cube_query"]["measures"],
            ["PortfolioPerformanceView.actualPremium", "PortfolioPerformanceView.budgetPremium"],
        )
        self.assertEqual(res.pipeline_trace["security_context_applied"]["tenantId"], "acme")
        self.assertEqual(res.answer, "Health actual premium is $12,500,000 vs budget $11,800,000.")

        # Verify temperature=0.0 & json_mode=True were passed in Stage 2 and temperature=0.0 in Stage 4
        self.assertEqual(llm.calls[0]["temperature"], 0.0)
        self.assertTrue(llm.calls[0]["json_mode"])
        self.assertEqual(llm.calls[2]["temperature"], 0.0)
        self.assertFalse(llm.calls[2]["json_mode"])
        # Verify Stage 4 received all 3 required inputs + preformatted verbatim values
        self.assertIn("1. Original User Prompt:", llm.calls[2]["user_prompt"])
        self.assertIn("2. Executed Cube JSON Query:", llm.calls[2]["user_prompt"])
        self.assertIn("3. Deterministic Result Data", llm.calls[2]["user_prompt"])
        self.assertIn("preformatted_rows", llm.calls[2]["user_prompt"])
        self.assertIn("$12,500,000.00", llm.calls[2]["user_prompt"])
        self.assertIn("ROLE:", llm.calls[0]["system_prompt"])
        self.assertIn("DOs & DON'Ts", llm.calls[0]["system_prompt"])
        self.assertIn("ROLE:", llm.calls[2]["system_prompt"])
        self.assertIn("STRICT GUARDRAILS", llm.calls[2]["system_prompt"])

    def test_stage3_retries_once_on_cube_load_validation_error(self):
        client = _StubCubeClient(fail_first_load=True)
        svc = CubeMetadataService(cube_client=client)
        llm = _RecordingLLM(
            stage2_responses=[
                json.dumps({"measures": ["PortfolioPerformanceView.actualPremium"]}),
                json.dumps({
                    "measures": ["PortfolioPerformanceView.actualPremium"],
                    "dimensions": ["PortfolioPerformanceView.businessLineName"],
                }),
            ],
            stage4_response="Actual premium for Health is $12,500,000.",
        )
        pipeline = CubeAgentPipeline(cube_client=client, metadata_service=svc, llm_provider=lambda: llm)
        res = pipeline.run("What is Health actual premium?")
        self.assertTrue(res.success)
        self.assertEqual(len(client.load_calls), 2)
        self.assertTrue(res.pipeline_trace["retry_attempted"])
        self.assertIn("Self-Corrected", res.query_source)

    def test_stage3_dry_runs_every_query_before_loading_cube_rows(self):
        client = _StubCubeClient()
        svc = CubeMetadataService(cube_client=client)
        llm = _RecordingLLM(
            stage2_responses=[json.dumps({"measures": ["PortfolioPerformanceView.actualPremium"]})],
            stage4_response="Health actual premium is $12,500,000.",
        )
        pipeline = CubeAgentPipeline(cube_client=client, metadata_service=svc, llm_provider=lambda: llm)

        result = pipeline.run("What is Health actual premium?")

        self.assertTrue(result.success)
        self.assertEqual(client.call_order, ["dry_run", "load"])
        self.assertTrue(result.pipeline_trace["sql_dry_run_passed"])
        self.assertEqual(len(result.pipeline_trace["sql_dry_runs"]), 1)
        self.assertTrue(result.pipeline_trace["sql_dry_runs"][0]["passed"])
        self.assertEqual(result.pipeline_trace["executed_cube_queries"], [result.query])

    def test_stage3_skips_cube_load_when_sql_dry_run_fails(self):
        client = _StubCubeClient()
        client.fail_dry_run = True
        svc = CubeMetadataService(cube_client=client)
        llm = _RecordingLLM(
            stage2_responses=[json.dumps({"measures": ["PortfolioPerformanceView.actualPremium"]})],
            stage4_response="This answer must not be used.",
        )
        pipeline = CubeAgentPipeline(cube_client=client, metadata_service=svc, llm_provider=lambda: llm)

        result = pipeline.run("What is Health actual premium?")

        self.assertFalse(result.success)
        self.assertEqual(client.call_order, ["dry_run"])
        self.assertEqual(client.load_calls, [])
        self.assertFalse(result.pipeline_trace["sql_dry_run_passed"])
        self.assertEqual(result.pipeline_trace["sql_dry_runs"][0]["error"], "invalid compiled SQL")

    def test_stage2_unanswerable_and_stage4_empty_or_irrelevant_fallbacks(self):
        client = _StubCubeClient()
        svc = CubeMetadataService(cube_client=client)
        unans_llm = _RecordingLLM(
            stage2_responses=[json.dumps({"error": "UNANSWERABLE", "reason": "No weather data in semantic model."})],
            stage4_response="",
        )
        pipeline = CubeAgentPipeline(cube_client=client, metadata_service=svc, llm_provider=lambda: unans_llm)
        unans_res = pipeline.run("What is tomorrow's weather forecast?")
        self.assertFalse(unans_res.success)
        self.assertEqual(unans_res.error, "No weather data in semantic model.")
        self.assertEqual(len(client.load_calls), 0)

        # Empty result fallback in Stage 4
        empty_client = _StubCubeClient(empty_rows=True)
        empty_svc = CubeMetadataService(cube_client=empty_client)
        ok_query_llm = _RecordingLLM(
            stage2_responses=[json.dumps({"measures": ["PortfolioPerformanceView.actualPremium"]})],
            stage4_response="Should not be called on empty dataset",
        )
        empty_pipeline = CubeAgentPipeline(
            cube_client=empty_client, metadata_service=empty_svc, llm_provider=lambda: ok_query_llm
        )
        empty_res = empty_pipeline.run("Show actual premium")
        self.assertFalse(empty_res.pipeline_trace["relevance_check"]["relevant"])
        self.assertIn("No matching data was found", empty_res.answer)

        # Irrelevant dataset flagged by Stage 4 LLM
        irr_llm = _RecordingLLM(
            stage2_responses=[json.dumps({"measures": ["PortfolioPerformanceView.actualPremium"]})],
            stage4_response="IRRELEVANT: Returned portfolio rows do not contain policy cancellation dates.",
        )
        irr_pipeline = CubeAgentPipeline(cube_client=client, metadata_service=svc, llm_provider=lambda: irr_llm)
        irr_res = irr_pipeline.run("List policy cancellation dates")
        self.assertFalse(irr_res.pipeline_trace["relevance_check"]["relevant"])
        self.assertIn("No matching data was found", irr_res.answer)

    def test_stage2_connection_error_falls_back_gracefully_without_500(self):
        class _UnreachableLLM:
            active_provider = "openai_compatible"
            model = "llama3.2"
            is_configured = True

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False, temperature=0.0):
                raise ConnectionError("Connection refused to host.docker.internal:11434")

        stub_client = _StubCubeClient()
        orig_client = api_module.cubejs_client
        orig_get_llm = api_module._get_llm_client
        try:
            api_module.cubejs_client = stub_client
            api_module._get_llm_client = lambda: _UnreachableLLM()
            test_client = TestClient(api_module.app, raise_server_exceptions=True)

            resp = test_client.post(
                "/query/natural-language",
                json={"question": "Show executive summary by business line"},
            )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["success"])
            self.assertTrue(body["grounding_verified"])
            self.assertIn("Deterministic", body["query_source"])
            self.assertIn("Deterministic", body["answer_source"])
            self.assertIn("unavailable for query framing", body["llm_status_note"])
        finally:
            api_module.cubejs_client = orig_client
            api_module._get_llm_client = orig_get_llm

    def test_view_prefixed_formatter_avoids_zero_placeholders(self):
        from agent.skills.grounding import build_fact_pack
        from agent.skills.nl_formatter import build_point_to_point_answer_and_justification

        rows = [
            {
                "PortfolioPerformanceView.customerName": "Dominguez Ltd",
                "PortfolioPerformanceView.budgetVarPremium": "998151.4900",
            },
            {
                "PortfolioPerformanceView.customerName": "Williams-Olson",
                "PortfolioPerformanceView.budgetVarPremium": "990105.3800",
            },
        ]
        query = {
            "measures": ["PortfolioPerformanceView.budgetVarPremium"],
            "dimensions": ["PortfolioPerformanceView.customerName"],
            "order": {"PortfolioPerformanceView.budgetVarPremium": "desc"},
            "limit": 10,
        }
        pack = build_fact_pack(rows, [query])
        text, _, intent = build_point_to_point_answer_and_justification(
            "What are the top 10 customers by budget variance?",
            rows,
            query,
            pack,
        )
        self.assertEqual(intent, "customers")
        self.assertIn("Dominguez Ltd: $998,151", text)
        self.assertIn("Williams-Olson: $990,105", text)
        self.assertIn("$1,988,257", text)
        self.assertNotIn("Portfolio: $0", text)

    def test_end_to_end_router_integration_and_audit_logging(self):
        stub_client = _StubCubeClient()
        llm = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "measures": [
                        "PortfolioPerformanceView.actualPremium",
                        "PortfolioPerformanceView.budgetPremium",
                    ],
                    "dimensions": ["PortfolioPerformanceView.businessLineName"],
                })
            ],
            stage4_response="Health: Actual Premium = $12,500,000; Budget Premium = $11,800,000.",
        )

        orig_client = api_module.cubejs_client
        orig_get_llm = api_module._get_llm_client
        try:
            api_module.cubejs_client = stub_client
            api_module._get_llm_client = lambda: llm
            test_client = TestClient(api_module.app, raise_server_exceptions=True)

            # Stage 1 compact schema endpoint
            meta_resp = test_client.get("/cubes/schema/compact?prompt=actual+premium")
            self.assertEqual(meta_resp.status_code, 200)
            self.assertGreaterEqual(meta_resp.json()["total_cubes"], 4)

            contracts_resp = test_client.get("/agent/contracts")
            self.assertEqual(contracts_resp.status_code, 200)
            contracts = contracts_resp.json()
            self.assertIn("global_execution_policy", contracts)
            self.assertTrue(contracts["global_execution_policy"]["sandbox_mode"])
            self.assertFalse(contracts["global_execution_policy"]["web_search_enabled"])
            self.assertIn("Expert Cube Data Business Analyst", contracts["global_execution_policy"]["role"])
            for stage_key in ("stage_2_query_generator", "stage_4_relevance_formatter"):
                self.assertIn(stage_key, contracts)
                self.assertIn("Expert Cube Data Business Analyst", contracts[stage_key]["role"])
                self.assertIn("web search disabled", contracts[stage_key]["role"].lower())
                for field_key in ("role", "dos", "donts", "guardrails", "input_schema", "output_schema"):
                    self.assertIn(field_key, contracts[stage_key])
                    self.assertTrue(contracts[stage_key][field_key])

            # Intercepted prompt via /agent/query with JWT header & security_context
            with self.assertLogs("agent.services.cube_agent_pipeline", level=logging.INFO) as cm:
                resp = test_client.post(
                    "/agent/query",
                    headers={"Authorization": "Bearer custom-user-jwt"},
                    json={
                        "question": "Return exact format: Health: Actual Premium vs Budget Premium",
                        "security_context": {"tenantId": "eu-health", "businessLine": "Health"},
                    },
                )
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertTrue(body["success"])
            self.assertTrue(body["grounding_verified"])
            self.assertEqual(body["answer"], "Health: Actual Premium = $12,500,000; Budget Premium = $11,800,000.")
            self.assertIn("pipeline_trace", body)
            self.assertEqual(
                body["pipeline_trace"]["intercepted_prompt"],
                "Return exact format: Health: Actual Premium vs Budget Premium",
            )
            self.assertTrue(body["pipeline_trace"]["relevance_check"]["relevant"])
            self.assertTrue(body["pipeline_trace"]["security_context_applied"]["has_jwt_token"])
            self.assertTrue(any("CubeAgentPipeline Audit" in log for log in cm.output))
        finally:
            api_module.cubejs_client = orig_client
            api_module._get_llm_client = orig_get_llm

    def test_stage4_self_correction_retry_and_quarterly_granularity_enforcement(self):
        # 1. Quarterly prompt replaces raw daily dateValue with fiscalYear + fiscalQuarter
        idx = CompactSchemaIndex(
            cubes=[],
            dimension_names={
                "PortfolioPerformanceView.businessLineName",
                "PortfolioPerformanceView.dateValue",
                "PortfolioPerformanceView.fiscalYear",
                "PortfolioPerformanceView.fiscalQuarter",
                "PortfolioPerformanceView.fiscalYearHalf",
            }
        )
        raw_q = {
            "measures": ["PortfolioPerformanceView.actualPremium"],
            "dimensions": ["PortfolioPerformanceView.businessLineName", "PortfolioPerformanceView.fiscalYearHalf", "PortfolioPerformanceView.dateValue"],
            "order": {"PortfolioPerformanceView.fiscalYearHalf": "desc"},
        }
        enforced = _enforce_prompt_granularity(raw_q, "Show quarterly trend for Motor & Fleet", schema_index=idx)
        self.assertEqual(
            enforced["dimensions"],
            ["PortfolioPerformanceView.businessLineName", "PortfolioPerformanceView.fiscalYear", "PortfolioPerformanceView.fiscalQuarter"],
        )
        self.assertEqual(
            enforced["order"],
            {"PortfolioPerformanceView.fiscalYear": "asc", "PortfolioPerformanceView.fiscalQuarter": "asc"},
        )

        # Mixing disjoint fact cubes (Budget + Variance) must fail pre-execution validation
        disjoint_ok, disjoint_errs = validate_cube_query(
            {"measures": ["Budget.budgetPremium", "Variance.actualPremium"]},
            CompactSchemaIndex(cubes=[], measure_names={"Budget.budgetPremium", "Variance.actualPremium"}),
        )
        self.assertFalse(disjoint_ok)
        self.assertTrue(any("disjoint fact cubes" in e for e in disjoint_errs))

        # 2. Stage 4 1-shot grounding retry recovers when initial narrative has an ungrounded number
        client = _StubCubeClient()
        svc = CubeMetadataService(cube_client=client)

        class _RetryStage4LLM:
            active_provider = "ollama"
            model = "llama3.2"
            is_configured = True

            def __init__(self):
                self.n = 0

            def chat(self, system_prompt, user_prompt, max_tokens=500, json_mode=False, temperature=0.0):
                self.n += 1
                if json_mode:
                    return json.dumps({
                        "measures": ["PortfolioPerformanceView.actualPremium"],
                        "dimensions": ["PortfolioPerformanceView.businessLineName"],
                    })
                if self.n == 2:
                    return "Health premium is $19,286.10."
                return "Health actual premium is $12,500,000.00."

        pipeline = CubeAgentPipeline(cube_client=client, metadata_service=svc, llm_provider=lambda: _RetryStage4LLM())
        res = pipeline.run("Show Health actual premium")
        self.assertTrue(res.success)
        self.assertTrue(res.grounding_verified)
        self.assertIn("Self-Corrected", res.answer_source)
        self.assertEqual(res.answer, "Health actual premium is $12,500,000.00.")

    def test_semantic_data_query_agent_prompt_and_schemas(self):
        client = _StubCubeClient()
        svc = CubeMetadataService(cube_client=client)

        # 1. Success Schema: {"status": "success", "reasoning": "...", "cube_query": {...}}
        llm_ok = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "status": "success",
                    "reasoning": "Mapped actual premium to PortfolioPerformanceView.actualPremium grouped by businessLineName.",
                    "cube_query": {
                        "measures": ["PortfolioPerformanceView.actualPremium"],
                        "dimensions": ["PortfolioPerformanceView.businessLineName"],
                        "timeDimensions": [],
                        "filters": [],
                        "segments": [],
                        "order": {"PortfolioPerformanceView.actualPremium": "desc"},
                        "limit": 100,
                    },
                })
            ],
            stage4_response="Health actual premium is $12,500,000.00.",
        )
        pipeline_ok = CubeAgentPipeline(cube_client=client, metadata_service=svc, llm_provider=lambda: llm_ok)
        res_ok = pipeline_ok.run("Show actual premium by business line")
        self.assertTrue(res_ok.success)
        self.assertTrue(res_ok.grounding_verified)
        self.assertEqual(res_ok.answer, "Health actual premium is $12,500,000.00.")
        self.assertIn("Semantic Data Query Agent", llm_ok.calls[0]["system_prompt"])
        self.assertIn("<cube_metadata>", llm_ok.calls[0]["system_prompt"])
        self.assertIn("<user_prompt>", llm_ok.calls[0]["user_prompt"])
        self.assertIn("4. Semantic Query Mapping Reasoning:", llm_ok.calls[1]["user_prompt"])
        self.assertEqual(
            res_ok.pipeline_trace["stage2_reasoning"],
            "Mapped actual premium to PortfolioPerformanceView.actualPremium grouped by businessLineName.",
        )

        # 2. Clarification Schema: {"status": "clarification_needed", "message": "..."}
        client_clarify = _StubCubeClient()
        llm_clarify = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "status": "clarification_needed",
                    "message": "Please clarify whether you want PortfolioPerformanceView.actualPremium or PortfolioPerformanceView.budgetPremium.",
                })
            ],
            stage4_response="Should not run",
        )
        pipeline_clarify = CubeAgentPipeline(cube_client=client_clarify, metadata_service=svc, llm_provider=lambda: llm_clarify)
        res_clarify = pipeline_clarify.run("Show me the premium")
        self.assertFalse(res_clarify.success)
        self.assertEqual(res_clarify.question_intent, "intent_unverified")
        self.assertIn("could not validate two materially different Cube interpretations", res_clarify.answer)
        self.assertEqual(len(client_clarify.load_calls), 0)

        # 3. Unsupported Request Schema: {"status": "unsupported_request", "message": "..."}
        client_unsup = _StubCubeClient()
        llm_unsup = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "status": "unsupported_request",
                    "message": "Employee headcount is not available in the Cube.js semantic metadata.",
                })
            ],
            stage4_response="Should not run",
        )
        pipeline_unsup = CubeAgentPipeline(cube_client=client_unsup, metadata_service=svc, llm_provider=lambda: llm_unsup)
        res_unsup = pipeline_unsup.run("What is total employee headcount?")
        self.assertFalse(res_unsup.success)
        self.assertEqual(res_unsup.question_intent, "unsupported_request")
        self.assertIn("Employee headcount", res_unsup.answer)
        self.assertEqual(len(client_unsup.load_calls), 0)

        # 4. dateRange & segment validation
        idx = CompactSchemaIndex(
            cubes=[],
            measure_names={"Orders.totalRevenue"},
            dimension_names={"Orders.createdAt", "Users.country"},
            segment_names={"Orders.completed"},
            time_dimension_granularities={"Orders.createdAt": {"day", "month"}},
            cube_names={"Orders", "Users"},
        )
        ok_q, errs_q = validate_cube_query(
            {
                "measures": ["Orders.totalRevenue"],
                "dimensions": ["Users.country"],
                "timeDimensions": [{"dimension": "Orders.createdAt", "dateRange": "last 30 days", "granularity": "day"}],
                "segments": ["Orders.completed"],
                "order": {"Orders.totalRevenue": "desc"},
                "limit": 100,
            },
            idx,
        )
        self.assertTrue(ok_q, errs_q)

        # 5. Embedded comparison operator in numeric filter value ("< 0" -> operator "lt", values ["0"])
        norm_cmp = normalize_cube_query(
            {
                "measures": ["PortfolioPerformanceView.actualPremium"],
                "filters": [
                    {"member": "PortfolioPerformanceView.mixVariance", "operator": "equals", "values": ["< 0"]},
                    {"member": "PortfolioPerformanceView.actualPremium", "operator": "gte", "values": [">= 1000.5"]},
                ],
            }
        )
        self.assertEqual(
            norm_cmp["filters"],
            [
                {"member": "PortfolioPerformanceView.mixVariance", "operator": "lt", "values": ["0"]},
                {"member": "PortfolioPerformanceView.actualPremium", "operator": "gte", "values": ["1000.5"]},
            ],
        )

        # 6. Empty or malformed dateRange normalization
        norm_td = normalize_cube_query(
            {
                "measures": ["PortfolioPerformanceView.actualPremium"],
                "timeDimensions": [
                    {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": [], "granularity": "quarter"},
                    {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": "2025"},
                    {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": ["last 30 days"]},
                ],
            }
        )
        self.assertEqual(
            norm_td["timeDimensions"],
            [
                {"dimension": "PortfolioPerformanceView.dateValue", "granularity": "quarter"},
                {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": ["2025-01-01", "2025-12-31"]},
                {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": "last 30 days"},
            ],
        )


        # 7. Ranking pseudo-operators ('max'/'min') in filters are dropped and '-1' order maps to 'desc'
        norm_rank = normalize_cube_query(
            {
                "measures": ["PortfolioPerformanceView.actualProfit", "PortfolioPerformanceView.actualLossRatio"],
                "dimensions": ["PortfolioPerformanceView.businessLineName"],
                "filters": [
                    {"member": "PortfolioPerformanceView.actualProfit", "operator": "max"},
                    {"member": "PortfolioPerformanceView.actualLossRatio", "operator": "min"},
                ],
                "order": {"PortfolioPerformanceView.actualProfit": "-1"},
            }
        )
        self.assertEqual(norm_rank["filters"], [])
        self.assertEqual(norm_rank["order"], {"PortfolioPerformanceView.actualProfit": "desc"})

        # 8. Malformed filter stubs missing member/dimension are dropped
        norm_stubs = normalize_cube_query(
            {
                "measures": ["PortfolioPerformanceView.actualLossRatio"],
                "dimensions": ["PortfolioPerformanceView.businessLineName"],
                "filters": [
                    {"operator": "equals", "values": ["Health"]},
                ],
            }
        )
        self.assertEqual(norm_stubs["filters"], [])

        # 9. Non-date numeric dateRange pairs like [1, 4] or "[1, 4]" are stripped; "[2025, 2026]" expands to ISO dates
        norm_bad_dr = normalize_cube_query(
            {
                "measures": ["PortfolioPerformanceView.actualPremium"],
                "timeDimensions": [
                    {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": [1, 4], "granularity": "quarter"},
                    {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": "[1, 4]", "granularity": "quarter"},
                    {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": "[2025, 2026]", "granularity": "year"},
                ],
            }
        )
        self.assertEqual(
            norm_bad_dr["timeDimensions"],
            [
                {"dimension": "PortfolioPerformanceView.dateValue", "granularity": "quarter"},
                {"dimension": "PortfolioPerformanceView.dateValue", "granularity": "quarter"},
                {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": ["2025-01-01", "2026-12-31"], "granularity": "year"},
            ],
        )

        # 10. Stage 1 selects PolicyVarianceView for policy ranking prompts
        raw_policy_meta = {
            "cubes": [
                SAMPLE_RAW_META["cubes"][0],
                {
                    "name": "PolicyVarianceView",
                    "type": "view",
                    "title": "Policy Variance View",
                    "description": "Policy-level actual, budget, and forecast variance.",
                    "isVisible": True,
                    "public": True,
                    "measures": [
                        {"name": "PolicyVarianceView.actualProfit", "shortTitle": "Actual Profit", "type": "number", "isVisible": True},
                    ],
                    "dimensions": [
                        {"name": "PolicyVarianceView.policyNumber", "shortTitle": "Policy Number", "type": "string", "isVisible": True},
                    ],
                },
            ]
        }
        pol_client = _StubCubeClient(raw_meta=raw_policy_meta)
        pol_svc = CubeMetadataService(cube_client=pol_client)
        pol_tokens = {"top", "10", "policies", "by", "actual", "profit"}
        score_portfolio = pol_svc._score_cube(raw_policy_meta["cubes"][0], pol_tokens)
        score_policy = pol_svc._score_cube(raw_policy_meta["cubes"][1], pol_tokens)
        self.assertGreater(score_policy, score_portfolio)

        # 11. Stage 2 strips filters that echo a dimension's metadata title/description
        raw_budget_meta = {
            "cubes": [
                {
                    "name": "BudgetPlanningView",
                    "type": "view",
                    "title": "Budget Planning View",
                    "description": "Budget build-up and loss reasons.",
                    "isVisible": True,
                    "public": True,
                    "measures": [
                        {"name": "BudgetPlanningView.startingBudget", "shortTitle": "Starting Budget", "type": "number", "isVisible": True},
                        {"name": "BudgetPlanningView.totalBudget", "shortTitle": "Total Budget", "type": "number", "isVisible": True},
                    ],
                    "dimensions": [
                        {
                            "name": "BudgetPlanningView.lossReasonName",
                            "title": "Loss Reason",
                            "shortTitle": "Loss Reason",
                            "description": "Attrition loss reason name.",
                            "type": "string",
                            "isVisible": True,
                        },
                        {
                            "name": "BudgetPlanningView.lossCategory",
                            "title": "Loss Category",
                            "shortTitle": "Loss Category",
                            "description": "Voluntary vs Involuntary attrition classification",
                            "type": "string",
                            "isVisible": True,
                        },
                    ],
                }
            ]
        }
        b_client = _StubCubeClient(raw_meta=raw_budget_meta)
        b_svc = CubeMetadataService(cube_client=b_client)
        b_llm = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "status": "success",
                    "reasoning": "Mapped to BudgetPlanningView.",
                    "cube_query": {
                        "measures": ["BudgetPlanningView.startingBudget", "BudgetPlanningView.totalBudget"],
                        "dimensions": ["BudgetPlanningView.lossReasonName", "BudgetPlanningView.lossCategory"],
                        "filters": [
                            {"dimension": "BudgetPlanningView.lossReasonName", "operator": "equals", "values": ["Loss Reason"]},
                            {"dimension": "BudgetPlanningView.lossCategory", "operator": "equals", "values": ["Voluntary vs Involuntary attrition classification"]},
                        ],
                        "limit": 15,
                    },
                })
            ],
            stage4_response="Starting budget is $12,500,000.00.",
        )
        b_pipe = CubeAgentPipeline(cube_client=b_client, metadata_service=b_svc, llm_provider=lambda: b_llm)
        b_res = b_pipe.run("Show starting budget and total budget by loss reason")
        self.assertTrue(b_res.success)
        self.assertEqual(b_client.load_calls[0]["query"].get("filters", []), [])

        # 12. FY2025 dateRange expands to Oct-Sep fiscal year ISO date pair
        norm_fy = normalize_cube_query(
            {
                "measures": ["PortfolioPerformanceView.actualPremium"],
                "timeDimensions": [
                    {"dimension": "PortfolioPerformanceView.dateValue", "dateRange": "fy2025"},
                ],
            }
        )
        self.assertEqual(
            norm_fy["timeDimensions"],
            [{"dimension": "PortfolioPerformanceView.dateValue", "dateRange": ["2024-10-01", "2025-09-30"]}],
        )

        # 13. Explicitly named actual/budget premium measures are preserved even if Stage 2 LLM omits them
        exp_llm = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "status": "success",
                    "reasoning": "Mapped to PortfolioPerformanceView.",
                    "cube_query": {
                        "measures": ["PortfolioPerformanceView.budgetPremium"],
                        "dimensions": ["PortfolioPerformanceView.businessLineName"],
                    },
                })
            ],
            stage4_response="Health actual premium is $12,500,000.00 vs budget $11,800,000.00.",
        )
        exp_client = _StubCubeClient()
        exp_svc = CubeMetadataService(cube_client=exp_client)
        exp_pipe = CubeAgentPipeline(cube_client=exp_client, metadata_service=exp_svc, llm_provider=lambda: exp_llm)
        exp_res = exp_pipe.run("Compare actual premium and budget premium by business line")
        self.assertTrue(exp_res.success)
        self.assertIn("PortfolioPerformanceView.actualPremium", exp_client.load_calls[0]["query"]["measures"])
        self.assertIn("PortfolioPerformanceView.budgetPremium", exp_client.load_calls[0]["query"]["measures"])

        # 14. inDateRange filter with non-date values like ["customer 1", "customer 2"] is dropped
        norm_indate = normalize_cube_query(
            {
                "measures": ["PortfolioPerformanceView.budgetVarPremium"],
                "dimensions": ["PortfolioPerformanceView.customerName"],
                "filters": [
                    {"member": "PortfolioPerformanceView.customerName", "operator": "inDateRange", "values": ["customer 1", "customer 2"]},
                ],
            }
        )
        self.assertEqual(norm_indate["filters"], [])

        # 15. Unrequested dateValue == today's date filter is stripped when prompt doesn't ask for today
        from datetime import date as _date
        today_iso = _date.today().isoformat()
        t_llm = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "status": "success",
                    "reasoning": "Mapped to PortfolioPerformanceView.",
                    "cube_query": {
                        "measures": ["PortfolioPerformanceView.budgetPremium"],
                        "dimensions": ["PortfolioPerformanceView.businessLineName"],
                        "filters": [
                            {"dimension": "PortfolioPerformanceView.dateValue", "operator": "equals", "values": [today_iso]},
                        ],
                    },
                })
            ],
            stage4_response="Health budget premium is $11,800,000.00.",
        )
        t_client = _StubCubeClient()
        t_svc = CubeMetadataService(cube_client=t_client)
        t_pipe = CubeAgentPipeline(cube_client=t_client, metadata_service=t_svc, llm_provider=lambda: t_llm)
        t_res = t_pipe.run("What are the top 10 business lines by budget premium?")
        self.assertTrue(t_res.success)
        self.assertEqual(t_client.load_calls[0]["query"].get("filters", []), [])

        # 16. Unrequested small limit (<20) on non-top-N breakdown is raised to 100 so regions/countries aren't truncated
        geo_llm = _RecordingLLM(
            stage2_responses=[
                json.dumps({
                    "status": "success",
                    "reasoning": "Mapped to PortfolioPerformanceView.",
                    "cube_query": {
                        "measures": ["PortfolioPerformanceView.actualPremium"],
                        "dimensions": ["PortfolioPerformanceView.businessLineName"],
                        "limit": 5,
                    },
                })
            ],
            stage4_response="Health actual premium is $12,500,000.00.",
        )
        geo_client = _StubCubeClient()
        geo_svc = CubeMetadataService(cube_client=geo_client)
        geo_pipe = CubeAgentPipeline(cube_client=geo_client, metadata_service=geo_svc, llm_provider=lambda: geo_llm)
        geo_res = geo_pipe.run("Show geographic variance across Europe and USA")
        self.assertTrue(geo_res.success)
        self.assertEqual(geo_client.load_calls[0]["query"]["limit"], 100)


if __name__ == "__main__":
    unittest.main()
