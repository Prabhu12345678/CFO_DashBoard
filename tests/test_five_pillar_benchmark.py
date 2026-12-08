from copy import deepcopy
from hashlib import sha256
import json
from types import SimpleNamespace

import scripts.five_pillar_benchmark as benchmark
from scripts.five_pillar_benchmark import (
    COUNTS, FIXTURE, export_tuning, filters_signature, query_checks, score, selected_cases, split_key, summarize,
)


METRIC = "Variance.actualPremium"
GROUP = "BusinessLine.businessLineName"


def result_for(query, rows):
    return {
        "success": True,
        "grounding_verified": True,
        "data": rows,
        "row_count": len(rows),
        "query": query,
        "query_source": "Five-pillar agent (finance intent)",
        "pipeline_trace": {"sql_dry_run_passed": True, "executed_cube_queries": [query]},
    }


def test_fixture_has_unique_questions_and_the_requested_coverage():
    cases = list(map(json.loads, FIXTURE.read_text(encoding="utf-8").splitlines()))
    assert len(cases) == len({case["id"] for case in cases}) == 1000
    assert len({case["question"].casefold() for case in cases}) == 1000
    for family, count in COUNTS.items():
        assert sum(case["family"] == family for case in cases) == count
    assert max(case["sql_joins"] for case in cases) >= 20
    assert any(
        len({member.split(".")[0] for member in case["reference"]["measures"]}) >= 3
        for case in cases
    )


def test_pilot_stays_fixed_as_tuning_stages_expand():
    cases = list(map(json.loads, FIXTURE.read_text(encoding="utf-8").splitlines()))
    args = SimpleNamespace(split=None, full=False, case=None, sample=None)
    pilot = selected_cases(args, cases)
    assert len(pilot) == 50
    assert {case["split"] for case in pilot} == {"tuning"}
    assert {case["family"] for case in pilot} == set(COUNTS)
    for size in (100, 250, 500):
        args.sample = size
        expanded = selected_cases(args, cases)
        assert len(expanded) == size
        assert expanded[:len(pilot)] == pilot
        pilot = expanded

    args.full, args.sample = True, None
    assert selected_cases(args, cases) == cases
    args.split = "holdout"
    assert all(case["split"] == "holdout" for case in selected_cases(args, cases))


def test_default_run_measures_fifty_cases_and_writes_the_pilot_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark, "ROOT", tmp_path)
    monkeypatch.setattr(benchmark, "evaluate", lambda _args, case: {
        "id": case["id"], "split": case["split"], "family": case["family"], "sql_joins": case["sql_joins"],
        "checks": dict.fromkeys(benchmark.RUBRIC, True), "failure": None,
    })
    args = SimpleNamespace(
        fixture=FIXTURE, api="http://localhost:3000/api", cube_host="localhost", cube_port=4000,
        split=None, full=False, case=None, sample=None, timeout=125, slo_ms=15000, workers=2,
        checkpoint=None, report=None,
    )
    assert benchmark.run(args) == 0
    report = json.loads((tmp_path / "logs/five_pillar_benchmark_tuning_50.json").read_text(encoding="utf-8"))
    assert report["stage_size"] == report["overall"]["passed"] == 50
    assert report["stage_gate_passed"] is True
    assert report["release_gate_passed"] is False


def test_scope_matches_reordered_boolean_filters_and_detects_changed_logic():
    first = {"member": GROUP, "operator": "equals", "values": ["Health"]}
    second = {"member": "Country.region", "operator": "equals", "values": ["Europe"]}
    assert filters_signature([{"or": [first, second]}]) == filters_signature([{"or": [second, first]}])
    assert filters_signature([{"or": [first, second]}]) != filters_signature([first, second])
    query = {"measures": [METRIC], "filters": [first]}
    modified = deepcopy(query)
    modified["filters"][0]["values"] = ["Travel"]
    assert not query_checks(query, modified)["scope"]
    assert split_key(query) == split_key(modified)


def test_exact_output_detects_small_differences_and_missing_duplicate_rows():
    query = {"measures": [METRIC], "dimensions": [GROUP]}
    row = {GROUP: "Health", METRIC: "9007199254740993.01"}
    reference = [row, row, {GROUP: "Travel", METRIC: None}]
    assert all(score({"reference": query}, result_for(query, reference[::-1]), reference, [query]).values())
    assert not score({"reference": query}, result_for(query, reference[1:]), reference, [query])["rows"]
    changed = [{**row, METRIC: "9007199254740993.02"}, *reference[1:]]
    assert not score({"reference": query}, result_for(query, changed), reference, [query])["rows"]


def test_order_and_trace_are_checked_even_when_values_match():
    query = {"measures": [METRIC], "dimensions": [GROUP], "order": {METRIC: "desc", GROUP: "asc"}, "limit": 2}
    reference = [{GROUP: "Health", METRIC: "10"}, {GROUP: "Travel", METRIC: "5"}]
    reversed_query = {**query, "order": {GROUP: "asc", METRIC: "desc"}}
    response = result_for(reversed_query, reference)
    checks = score({"reference": query}, response, reference, [query])
    assert checks["rows"] and not checks["ordering"] and not checks["five_pillar"]
    assert not score({"reference": query}, result_for(query, reference[::-1]), reference, [query])["rows"]


def test_scoring_keeps_timeouts_in_the_denominator_and_above_the_slo():
    rows = [
        {"checks": {"answer": True, "measures": True, "grouping": True, "scope": True,
                    "ordering": True, "rows": True, "five_pillar": True},
         "latency_ms": 50, "failure": None},
        {"checks": {"answer": False, "measures": False, "grouping": False, "scope": False,
                    "ordering": False, "rows": False, "five_pillar": False},
         "latency_ms": 2000, "failure": "request_timeout"},
    ]
    summary = summarize(rows, 1000)
    assert summary["accuracy_pct"] == 50
    assert summary["within_slo"] == 1
    assert summary["failures"] == {"request_timeout": 1}


def test_tuning_export_excludes_holdout_and_uses_the_locked_order_schema(tmp_path):
    query = {"measures": [METRIC], "order": {METRIC: "desc"}}
    cases = [
        {"id": split, "split": split, "question": f"Question for {split}", "reference": query}
        for split in ("tuning", "holdout")
    ]
    fixture = tmp_path / "cases.jsonl"
    fixture.write_text("\n".join(map(json.dumps, cases)), encoding="utf-8")
    report = tmp_path / "report.json"
    report.write_text(json.dumps({
        "fixture_sha256": sha256(fixture.read_bytes()).hexdigest(),
        "cases": [
            {"id": case["id"], "reference_row_count": 1, "failure": "request_timeout"} for case in cases
        ],
    }), encoding="utf-8")
    output = tmp_path / "tuning.jsonl"
    assert export_tuning(SimpleNamespace(fixture=fixture, report=report, output=output)) == 0
    example, = map(json.loads, output.read_text(encoding="utf-8").splitlines())
    assert example["messages"][0]["content"] == "Question for tuning"
    assert json.loads(example["messages"][1]["content"])["query"]["order"] == [
        {"member": METRIC, "direction": "desc"},
    ]
