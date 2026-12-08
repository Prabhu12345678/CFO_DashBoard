"""Check the dashboard's interactive answers against authored Cube reference queries."""

import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import sys
from time import perf_counter, sleep

import requests


FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/ask_ai_regression.json"
PERIOD_MEMBERS = {"fiscalYear", "fiscalQuarter", "fiscalMonth", "yearMonth", "yearNumber", "dateValue", "fiscalPeriod"}
DASHBOARD_AGENT = False


def member_name(member):
    return member.rsplit(".", 1)[-1]


def filter_signature(node):
    for name in ("and", "or"):
        if name in node:
            return name, tuple(sorted(map(filter_signature, node[name]), key=repr))
    return (
        member_name(node.get("member") or node.get("dimension") or ""),
        node.get("operator"),
        tuple(sorted(map(str, node.get("values") or []))),
    )


def partition_filters(query):
    def is_period(node):
        for name in ("and", "or"):
            if name in node:
                return any(is_period(child) for child in node[name])
        return member_name(node.get("member") or node.get("dimension") or "") in PERIOD_MEMBERS

    regular, period = [], []
    for node in query.get("filters") or []:
        (period if is_period(node) else regular).append(filter_signature(node))
    periods = [
        (member_name(item["dimension"]), item.get("granularity"), item.get("dateRange"))
        for item in query.get("timeDimensions") or []
    ]
    return sorted(regular, key=repr), (sorted(period, key=repr), sorted(periods, key=repr))


def order_signature(query):
    order = query.get("order") or {}
    pairs = order.items() if isinstance(order, dict) else order
    return [(member_name(member), direction) for member, direction in pairs]


def project_rows(rows, measures, dimensions):
    projected = []
    for row in rows:
        values = {member_name(key): value for key, value in row.items()}
        if any(values.get(metric) is not None for metric in measures):
            groups = tuple(values.get(dimension) for dimension in dimensions)
            amounts = tuple(None if values.get(metric) is None else Decimal(str(values[metric])) for metric in measures)
            projected.append((groups, amounts))
    return projected


def score_case(case, response, reference_rows=None):
    if "intent" in case:
        message = (response.get("error") or response.get("answer") or "").casefold()
        return {
            "intent": not response.get("success") and response.get("question_intent") == case["intent"],
            "no_query": not response.get("query") and not response.get("data"),
            "targeted_message": all(term in message for term in case["message"]),
        }

    expected = case["reference"]
    actual = response.get("query") or {}
    measures = list(map(member_name, expected["measures"]))
    dimensions = list(map(member_name, expected.get("dimensions", [])))
    expected_filters, expected_period = partition_filters(expected)
    actual_filters, actual_period = partition_filters(actual)
    expected_rows = project_rows(reference_rows, measures, dimensions)
    actual_rows = project_rows(response.get("data") or [], measures, dimensions)
    if case.get("empty"):
        # Cube returns one zero-valued aggregate row for an empty ungrouped
        # SUM query. Treat that as no matching fact, while still checking the
        # query shape and exact values against the reference query.
        expected_rows = [
            item for item in expected_rows
            if any(value is not None and value != 0 for value in item[1])
        ]
        actual_rows = [
            item for item in actual_rows
            if any(value is not None and value != 0 for value in item[1])
        ]
    expected_rank = order_signature(expected)
    partition = case.get("partition")
    if partition:
        group_index = dimensions.index(partition["dimension"])
        counts = Counter()
        top_rows = []
        for group, amounts in expected_rows:
            group_key = group[group_index]
            counts[group_key] += 1
            if counts[group_key] <= partition["count"]:
                top_rows.append((group, amounts))
        expected_rows = top_rows
        expected_rank = [pair for pair in expected_rank if pair[0] != partition["dimension"]]
    return {
        "outcome": response.get("success") is True and response.get("grounding_verified") is True
        and (not actual_rows if case.get("empty") else response.get("row_count", 0) > 0),
        "metric": Counter(map(member_name, actual.get("measures") or [])) == Counter(measures),
        "grouping": Counter(map(member_name, actual.get("dimensions") or [])) == Counter(dimensions),
        "filters": actual_filters == expected_filters,
        "period": actual_period == expected_period,
        "order_and_limit": order_signature(actual) == expected_rank
        and (actual.get("limit") == partition["count"] if partition else
             not expected.get("limit") or actual.get("limit") == expected["limit"]),
        "totals": (
            not actual_rows and not expected_rows
            if case.get("empty") else
            (actual_rows == expected_rows if expected_rank else Counter(actual_rows) == Counter(expected_rows))
        ),
    }


def evaluate(session, base_url, case):
    reference_rows = None
    if "reference" in case:
        reference = session.post(f"{base_url}/query", json={"query": case["reference"]}, timeout=125)
        reference.raise_for_status()
        reference = reference.json()
        if not reference.get("success"):
            raise ValueError("Reference query failed")
        reference_rows = reference["data"]
        if case.get("partition") and len(reference_rows) >= case["reference"]["limit"]:
            raise ValueError("Reference query reached its row limit before ranking the complete result")
    started = perf_counter()
    body = (
        {"question": case["question"], "cube": "Variance", "context": {"dashboard_agent": True}}
        if DASHBOARD_AGENT
        else {"question": case["question"], "interactive": True}
    )
    answer = session.post(f"{base_url}/query/natural-language", json=body, timeout=125)
    answer.raise_for_status()
    response = answer.json()
    return {
        "case": case["id"],
        "question": case["question"],
        "seconds": round(perf_counter() - started, 2),
        "success": response.get("success"),
        "query_source": response.get("query_source"),
        "checks": score_case(case, response, reference_rows),
        "actual_query": response.get("query") or {},
        "actual_row_count": response.get("row_count", 0),
        "actual_data": response.get("data") or [],
        "reference_row_count": len(reference_rows) if reference_rows is not None else None,
        "reference_data": reference_rows,
        "answer": response.get("answer"),
    }


def main():
    global DASHBOARD_AGENT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://localhost:3000/api")
    parser.add_argument("--case", action="append", help="Select a case by ID. Repeat to select several.")
    parser.add_argument("--dashboard-agent", action="store_true",
                        help="Exercise the Five-Pillar route used by dashboard Ask AI.")
    parser.add_argument("--report", type=Path, help="Write the full JSON case report to this path.")
    args = parser.parse_args()
    DASHBOARD_AGENT = args.dashboard_agent
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if args.case:
        selected = set(args.case)
        cases = [case for case in cases if case["id"] in selected]
        if selected != {case["id"] for case in cases}:
            parser.error("Unknown case ID")
    results = []
    with requests.Session() as session:
        readiness_url = f"{args.api.rstrip('/')}/readyz"
        ready = False
        last_error = None
        for _ in range(60):
            try:
                response = session.get(readiness_url, timeout=3)
                response.raise_for_status()
                ready = True
                break
            except requests.RequestException as error:
                last_error = str(error)
                sleep(1)
        if not ready:
            parser.error(f"Dashboard API did not become ready at {readiness_url}: {last_error}")
        for case in cases:
            try:
                results.append(evaluate(session, args.api.rstrip("/"), case))
            except (requests.RequestException, ValueError, KeyError, TypeError) as error:
                results.append({"case": case["id"], "checks": {"request": False}, "error": str(error)})
    passed = sum(all(result["checks"].values()) for result in results)
    check_totals, check_passes = Counter(), Counter()
    for result in results:
        for check, passed_check in result["checks"].items():
            check_totals[check] += 1
            check_passes[check] += int(passed_check)
    scores = {check: {"passed": check_passes[check], "total": total} for check, total in check_totals.items()}
    report = {
        "suite": "CFO Dashboard Ask AI / Cube parity regression",
        "request_mode": "dashboard_agent" if DASHBOARD_AGENT else "interactive",
        "api": args.api,
        "passed": passed,
        "total": len(results),
        "scores": scores,
        "cases": results,
    }
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
        markdown_path = args.report.with_suffix(".md")
        lines = [
            "# CFO Dashboard Ask AI / Cube Parity Regression",
            "",
            f"- Request mode: `{report['request_mode']}`",
            f"- API: `{args.api}`",
            f"- Result: **{passed}/{len(results)} passed**",
            "",
            "| Case | Result | Latency | Checks failed |",
            "|---|---:|---:|---|",
        ]
        for item in results:
            failed = [name for name, ok in item["checks"].items() if not ok]
            lines.append(
                f"| `{item['case']}` | {'PASS' if not failed else 'FAIL'} | "
                f"{item.get('seconds', 0):.2f}s | {', '.join(failed) or '—'} |"
            )
        lines.extend(["", "The JSON companion contains each question, generated Cube query, returned rows, "
                      "reference Cube rows, answer, and per-check outcome.", ""])
        markdown_path.write_text("\n".join(lines), encoding="utf-8")
        print(f"JSON report: {args.report}")
        print(f"Markdown report: {markdown_path}")
        print(f"Result: {passed}/{len(results)} passed")
    else:
        print(rendered)
    return int(passed != len(results))


if __name__ == "__main__":
    sys.exit(main())
