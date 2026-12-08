#!/usr/bin/env python3
"""
Verification & Dry-Run Test Suite for the 5-Pillar Local-First Cube.js AI Agent.
"""

from __future__ import annotations

from typing import Any, Dict, List

from agent.services.ast_guardrail import dry_run_and_execute, validate_query_ast
from agent.services.locked_schema_builder import build_locked_json_schema
from agent.services.redis_metadata_store import OllamaEmbeddingClient, RedisMetadataStore


SAMPLE_CUBES: List[Dict[str, Any]] = [
    {
        "name": "Budget",
        "title": "Budget",
        "description": "Annual financial budget measures",
        "measures": [
            {"name": "Budget.totalAmount", "title": "Total Budget", "description": "Sum of budget", "type": "number"},
        ],
        "dimensions": [
            {
                "name": "Budget.scenario",
                "title": "Scenario",
                "description": "Budget scenario",
                "type": "string",
                "allowedValues": ["Base", "Stretch"],
            }
        ],
        "timeDimensions": [
            {"name": "Budget.createdAt", "title": "Created At", "description": "Timestamp", "type": "time"}
        ],
        "joins": [{"target": "Country", "relationship": "belongsTo"}],
    },
    {
        "name": "Country",
        "title": "Country",
        "description": "Country dimension",
        "measures": [],
        "dimensions": [
            {
                "name": "Country.region",
                "title": "Region",
                "description": "Geographic region",
                "type": "string",
                "allowedValues": ["NA", "EMEA", "APAC"],
            }
        ],
        "timeDimensions": [],
        "joins": [],
    },
    {
        "name": "UnrelatedAuditLog",
        "title": "Audit Log",
        "description": "Disconnected system audit log",
        "measures": [
            {"name": "UnrelatedAuditLog.count", "title": "Log Count", "description": "Count", "type": "number"}
        ],
        "dimensions": [],
        "timeDimensions": [],
        "joins": [],
    },
]


class _FakeCubeJSClient:
    def __init__(self, fail_sql_times: int = 0) -> None:
        self.fail_sql_times = fail_sql_times
        self.sql_calls: List[Dict[str, Any]] = []
        self.load_calls: List[Dict[str, Any]] = []

    def get_sql(self, query: Dict[str, Any]) -> Dict[str, Any]:
        self.sql_calls.append(query)
        if len(self.sql_calls) <= self.fail_sql_times:
            raise RuntimeError("Cube.js SQL compilation error: invalid join path")
        return {"sql": {"sql": ["SELECT 1", []]}}

    def execute_query(self, query: Dict[str, Any]) -> Dict[str, Any]:
        self.load_calls.append(query)
        return {"data": [{"Budget.totalAmount": 1000}]}


def test_build_locked_json_schema_enforces_enums_and_allowed_values() -> None:
    schema = build_locked_json_schema(SAMPLE_CUBES)

    assert schema["properties"]["status"]["enum"] == ["COMPLETE", "AMBIGUOUS", "UNSUPPORTED"]
    assert "clarification_needed" in schema["required"]

    q_props = schema["properties"]["query"]["properties"]
    assert q_props["measures"]["items"]["enum"] == ["Budget.totalAmount", "UnrelatedAuditLog.count"]
    assert q_props["dimensions"]["items"]["enum"] == ["Budget.scenario", "Country.region"]
    assert q_props["timeDimensions"]["items"]["properties"]["dimension"]["enum"] == ["Budget.createdAt"]

    filter_branches = q_props["filters"]["items"]["anyOf"]
    assert len(filter_branches) == 3
    scenario_branch = next(b for b in filter_branches if b["properties"]["member"]["enum"] == ["Budget.scenario"])
    assert scenario_branch["properties"]["values"]["items"]["enum"] == ["Base", "Stretch"]
    assert filter_branches[-1]["properties"]["member"]["enum"] == ["Budget.createdAt"]
    sort_fields = q_props["order"]["items"]["properties"]
    assert "Budget.totalAmount" in sort_fields["member"]["enum"]
    assert sort_fields["direction"]["enum"] == ["asc", "desc"]


def test_ambiguous_and_unsupported_escape_hatch() -> None:
    client = _FakeCubeJSClient()

    def ambiguous_gen(prompt: str, cubes: List[Dict[str, Any]], correction_error: str | None = None) -> Dict[str, Any]:
        return {
            "status": "AMBIGUOUS",
            "clarification_needed": "Please specify which metric (Budget or Forecast) you want.",
            "query": {},
        }

    res_amb = dry_run_and_execute("Show me the numbers", SAMPLE_CUBES, client, llm_generator=ambiguous_gen)
    assert res_amb["success"] is False
    assert res_amb["status"] == "AMBIGUITY_UNVERIFIED"
    assert "at least two distinct candidate_queries" in res_amb["error"]
    assert len(client.sql_calls) == 0
    assert len(client.load_calls) == 0

    def unsupported_gen(prompt: str, cubes: List[Dict[str, Any]], correction_error: str | None = None) -> Dict[str, Any]:
        return {
            "status": "UNSUPPORTED",
            "clarification_needed": "Weather data is not available in the Cube.js semantic layer.",
            "query": {},
        }

    res_unsup = dry_run_and_execute("What is the weather in NYC?", SAMPLE_CUBES, client, llm_generator=unsupported_gen)
    assert res_unsup["success"] is False
    assert res_unsup["status"] == "UNSUPPORTED"
    assert len(client.load_calls) == 0


def test_ast_guardrail_rejects_disconnected_cubes_and_invalid_filter_values() -> None:
    cubes_by_name = {c["name"]: c for c in SAMPLE_CUBES}

    # Connected: Budget -> Country
    ok, errors = validate_query_ast(
        {
            "measures": ["Budget.totalAmount"],
            "dimensions": ["Country.region"],
            "filters": [{"member": "Country.region", "operator": "equals", "values": ["EMEA"]}],
        },
        cubes_by_name,
    )
    assert ok is True
    assert errors == []

    # Disconnected: Budget + UnrelatedAuditLog
    ok_disc, errors_disc = validate_query_ast(
        {
            "measures": ["Budget.totalAmount", "UnrelatedAuditLog.count"],
        },
        cubes_by_name,
    )
    assert ok_disc is False
    assert any("Disconnected cubes" in e for e in errors_disc)

    # Invalid allowedValues
    ok_val, errors_val = validate_query_ast(
        {
            "measures": ["Budget.totalAmount"],
            "filters": [{"member": "Budget.scenario", "operator": "equals", "values": ["InvalidScenario"]}],
        },
        cubes_by_name,
    )
    assert ok_val is False
    assert any("allowedValues" in e for e in errors_val)

    ok_nested, errors_nested = validate_query_ast(
        {"measures": ["Budget.totalAmount"], "filters": [{"or": [
            {"member": "Country.region", "operator": "equals", "values": ["EMEA"]},
            {"member": "UnrelatedAuditLog.status", "operator": "equals", "values": ["OK"]},
        ]}]},
        cubes_by_name,
    )
    assert ok_nested is False
    assert any("Disconnected cubes" in error for error in errors_nested)


def test_sql_dry_run_self_correction_retry_and_load_gating() -> None:
    # Fails /v1/sql once, succeeds on 2nd attempt -> /v1/load called once
    client = _FakeCubeJSClient(fail_sql_times=1)
    seen_errors: List[str | None] = []

    def retrying_gen(prompt: str, cubes: List[Dict[str, Any]], correction_error: str | None = None) -> Dict[str, Any]:
        seen_errors.append(correction_error)
        return {
            "status": "COMPLETE",
            "clarification_needed": "",
            "query": {
                "measures": ["Budget.totalAmount"],
                "dimensions": ["Country.region"],
            },
        }

    res = dry_run_and_execute("Total budget by region", SAMPLE_CUBES, client, llm_generator=retrying_gen, max_retries=2)
    assert res["success"] is True
    assert res["attempts"] == 2
    assert seen_errors[0] is None
    assert "invalid join path" in (seen_errors[1] or "")
    assert len(client.sql_calls) == 2
    assert len(client.load_calls) == 1


def test_redis_metadata_store_hybrid_search_and_neighbors() -> None:
    store = RedisMetadataStore(
        redis_url="redis://localhost:6399/0",
        embedding_client=OllamaEmbeddingClient(base_url="http://localhost:11439"),
    )
    for c in SAMPLE_CUBES:
        c_copy = dict(c)
        c_copy["searchText"] = f"{c['name']} {c['description']}"
        c_copy["embedding"] = []
        store.upsert_cube(c_copy)

    hits = store.hybrid_search("budget scenario", limit=1)
    assert len(hits) == 1
    assert hits[0]["name"] == "Budget"

    neighbors = store.get_neighbors(["Budget"], hops=1)
    names = [n["name"] for n in neighbors]
    assert "Budget" in names
    assert "Country" in names
    assert "UnrelatedAuditLog" not in names


def test_graphql_schema_search_and_get_cube() -> None:
    from agent.graphql_server import create_graphql_schema

    store = RedisMetadataStore(
        redis_url="redis://localhost:6399/0",
        embedding_client=OllamaEmbeddingClient(base_url="http://localhost:11439"),
    )
    for c in SAMPLE_CUBES:
        c_copy = dict(c)
        c_copy["searchText"] = f"{c['name']} {c['description']}"
        c_copy["embedding"] = []
        store.upsert_cube(c_copy)

    schema = create_graphql_schema(store)
    res_search = schema.execute_sync(
        '{ searchRelevantCubes(prompt: "budget", limit: 1) { name measures { name } dimensions { name allowedValues } joins { target } } }'
    )
    assert res_search.errors is None
    cubes = res_search.data["searchRelevantCubes"]
    cube_names = [c["name"] for c in cubes]
    assert "Budget" in cube_names
    assert "Country" in cube_names  # 1-hop join neighbor included
    assert "UnrelatedAuditLog" not in cube_names

    res_get = schema.execute_sync('{ getCubeByName(name: "Country") { name dimensions { name allowedValues } } }')
    assert res_get.errors is None
    assert res_get.data["getCubeByName"]["name"] == "Country"
    assert res_get.data["getCubeByName"]["dimensions"][0]["allowedValues"] == ["NA", "EMEA", "APAC"]


def test_nl_formatter_does_not_format_fiscal_quarter_as_currency() -> None:
    from agent.skills.grounding import build_fact_pack
    from agent.skills.nl_formatter import build_point_to_point_answer_and_justification

    rows = [
        {"BudgetPlanningView.customerName": "Alicia Roberts", "BudgetPlanningView.fiscalQuarter": 1},
        {"BudgetPlanningView.customerName": "Alicia Roberts", "BudgetPlanningView.fiscalQuarter": 2},
        {"BudgetPlanningView.customerName": "Allen LLC", "BudgetPlanningView.fiscalQuarter": 1},
    ]
    query = {
        "dimensions": ["BudgetPlanningView.customerName", "BudgetPlanningView.fiscalQuarter"],
        "measures": [],
    }
    fact_pack = build_fact_pack(rows, [query])
    answer, _, _ = build_point_to_point_answer_and_justification(
        "List all customers who contributed to match forecasts to budgeted?",
        rows,
        query,
        fact_pack,
    )
    assert "fiscalQuarter=$" not in answer
    assert "$250" not in answer
    assert "Alicia Roberts" in answer


def test_explicit_semantic_view_scope_prevents_generic_record_count_clarification() -> None:
    from agent.services.semantic_ambiguity import _measure_options

    measure = lambda name: {"name": f"{name}.recordCount", "title": "Record Count", "type": "number"}
    catalog = [
        {"name": name, "title": name, "type": "cube", "measures": [measure(name)], "dimensions": []}
        for name in ("Variance", "Budget", "Forecast")
    ]
    catalog.append({
        "name": "PolicyVarianceView", "title": "Policy Variance View", "type": "view",
        "measures": [measure("PolicyVarianceView")], "dimensions": [],
    })

    ambiguity = _measure_options(
        "Break down record count for the Policy Variance View, grouped by channel and region.",
        catalog,
        "",
    )

    assert ambiguity is None


def test_business_term_fuzzy_matcher_with_typos_and_synonyms() -> None:
    from agent.services.business_term_matcher import BusinessTermMatcher

    matcher = BusinessTermMatcher(enable_remote_embeddings=False)
    matcher.register_cubes(SAMPLE_CUBES)

    matches = matcher.match("List top 5 customers paying hieght premium by country", top_k=5)
    matched_members = [m.member for m in matches]
    assert "Variance.actualPremium" in matched_members
    assert "Customer.customerName" in matched_members
    assert "Country.countryName" in matched_members
    for m in matches:
        assert {"all-MiniLM", "bge-large", "e5-large", "fuzzy"}.issubset(m.model_scores.keys())


def test_cube_query_grammar_lark_antlr_pyparsing() -> None:
    from agent.services.cube_query_grammar import validate_cube_query_grammar

    valid_q = {
        "measures": ["Variance.actualPremium"],
        "dimensions": ["Customer.customerName", "Country.countryName"],
        "filters": [{"member": "Country.region", "operator": "equals", "values": ["EMEA"]}],
        "limit": 5,
    }
    ok, details = validate_cube_query_grammar(valid_q)
    assert ok is True
    assert details["lark"] is True
    assert details["antlr"] is True
    assert details["pyparsing"] is True
    assert details["errors"] == []

    invalid_q = {
        "measures": ["NotAValidMemberWithoutDot"],
        "filters": [{"member": "Country.region", "operator": "bogusOp", "values": ["EMEA"]}],
        "unknownKey": 123,
    }
    bad_ok, bad_details = validate_cube_query_grammar(invalid_q)
    assert bad_ok is False
    assert bad_details["lark"] is False
    assert bad_details["antlr"] is False
    assert bad_details["pyparsing"] is False
    assert len(bad_details["errors"]) == 3

def test_graphql_refreshes_redis_before_returning_metadata(monkeypatch):
    import json
    from contextlib import nullcontext
    from unittest.mock import Mock

    from agent.graphql_server import GraphQLMetadataReader, create_graphql_schema
    from agent.services import redis_metadata_store as storage

    documents = {}
    redis_client = Mock()
    redis_client.lock.side_effect = lambda *args, **kwargs: nullcontext()
    redis_client.scan_iter.side_effect = lambda **kwargs: list(documents)
    redis_client.keys.side_effect = lambda pattern: list(documents)
    redis_client.execute_command.side_effect = lambda command, key: documents.get(key)
    batch = Mock()
    batch.execute_command.side_effect = lambda cmd, key, path, value: documents.update({key: value})
    batch.delete.side_effect = lambda *keys: [documents.pop(key) for key in keys]
    redis_client.pipeline.return_value = nullcontext(batch)
    monkeypatch.setattr(storage.redis.Redis, "from_url", lambda *args, **kwargs: redis_client)

    embeddings = Mock()
    embeddings.embed.return_value = []
    store = RedisMetadataStore(embedding_client=embeddings)
    client = Mock()
    cube = {"name": "Budget", "title": "Original"}
    client.get_meta.return_value = {"cubes": [cube]}
    schema = create_graphql_schema(store, lambda: client)
    reader = GraphQLMetadataReader(schema)
    assert reader.list_all_cubes()[0]["title"] == "Original"
    assert json.loads(documents["cube:Budget"])["title"] == "Original"

    query = '{ cubeCatalog { name } getCubeByName(name: "Budget") { title } }'
    assert schema.execute_sync(query, context_value={}).errors is None
    assert client.get_meta.call_count == 2
    assert embeddings.embed.call_count == 1
    cube["title"] = "Revised"
    assert reader.get_neighbors(["Budget"], 1)[0]["title"] == "Revised"
    assert json.loads(documents["cube:Budget"])["title"] == "Revised"
    documents.clear()
    assert reader.list_all_cubes()[0]["title"] == "Revised"
    assert "cube:Budget" in documents
    client.get_meta.side_effect = RuntimeError("Cube unavailable")
    assert schema.execute_sync(query, context_value={}).errors
    assert "cube:Budget" in documents
    client.get_meta.side_effect = None
    client.get_meta.return_value = {"cubes": []}
    assert reader.list_all_cubes() == []
    assert "cube:Budget" not in documents
