"""Exercise CFO Dashboard screen APIs and verify returned rows against Cube queries."""

import json
from pathlib import Path
from time import perf_counter, sleep

import requests


API = "http://localhost:3000/api"
REPORT = Path(__file__).resolve().parents[1] / "logs/e2e/dashboard_screen_regression.json"


def api_case(session, name, method, path, payload=None, params=None):
    started = perf_counter()
    result = {"screen": name, "endpoint": path}
    try:
        response = session.request(method, f"{API}{path}", json=payload, params=params, timeout=125)
        result["http_status"] = response.status_code
        response.raise_for_status()
        body = response.json()
        is_collection = isinstance(body, list)
        result["success"] = body.get("success", True) if isinstance(body, dict) else bool(body)
        result["grounding_verified"] = body.get("grounding_verified") if isinstance(body, dict) else None
        result["row_count"] = body.get("row_count") if isinstance(body, dict) else len(body) if is_collection else None
        result["data_count"] = (
            len(body) if is_collection else
            len(body.get("data") or body.get("pnl_data") or body.get("snapshot") or [])
        )
        result["summary_fields"] = {
            key: body.get(key) for key in (
                "identity_balanced", "baseline_period_label", "baseline_row_count",
                "answer_source", "confidence", "totals", "exact_totals",
            ) if isinstance(body, dict) and key in body
        }
        query = body.get("query") if isinstance(body, dict) else None
        queries = (body.get("cube_queries") or ([query] if query else [])) if isinstance(body, dict) else []
        result["cube_queries"] = queries
        result["parity"] = []
        for index, cube_query in enumerate(queries):
            if not cube_query:
                continue
            direct = session.post(f"{API}/query", json={"query": cube_query}, timeout=125)
            direct.raise_for_status()
            direct_body = direct.json()
            if not direct_body.get("success"):
                raise RuntimeError(f"Direct Cube query {index + 1} failed: {direct_body.get('error')}")
            parity_item = {
                "query_index": index,
                "matches_direct_cube": None,
                "cube_rows": len(direct_body.get("data") or []),
            }
            if name == "Zero-shock simulator (all countries)" and index == 0:
                raw_rows = direct_body.get("data") or []
                parity_item["cube_measure_totals"] = {
                    measure: sum(float(row.get(measure) or 0) for row in raw_rows)
                    for measure in ("Variance.actualPremium", "Variance.actualClaims", "Variance.actualNetIncome")
                }
            screen_rows = body.get("data") if query and cube_query == query else None
            if index == 0 and name == "Quarterly trends (Netherlands)":
                screen_rows = body.get("pnl_data")
            if index == 0 and name == "Balance sheet (Netherlands)":
                screen_rows = body.get("snapshot")
            if screen_rows is not None:
                same = screen_rows == direct_body.get("data")
                parity_item.update({
                    "matches_direct_cube": same,
                    "screen_rows": len(screen_rows),
                })
            result["parity"].append(parity_item)
        has_content = bool(body) if is_collection else any(
            value is True
            or (isinstance(value, (str, int, float)) and value not in ("", 0))
            or (isinstance(value, (list, dict)) and bool(value))
            for value in body.values()
        ) if isinstance(body, dict) else False
        result["checks"] = {
            "http_ok": response.ok,
            "application_success": result["success"] is True,
            "response_has_content": has_content,
            "grounded_when_reported": result["grounding_verified"] is not False,
            "provenance_queries_execute": all(item["matches_direct_cube"] is not False for item in result["parity"]),
        }
        if name == "Balance sheet (Netherlands)":
            result["checks"]["balance_sheet_identity"] = body.get("identity_balanced") is True
        if name == "Zero-shock simulator (all countries)":
            kpis = body.get("kpis") or {}
            cube_totals = next((item.get("cube_measure_totals") for item in result["parity"] if item.get("cube_measure_totals")), {})
            result["checks"]["zero_shock_preserves_cube_baseline"] = all(
                kpis.get(a) is not None and kpis.get(b) is not None and abs(kpis[a] - kpis[b]) < 0.01
                for a, b in (("baseline_premium", "simulated_premium"),
                             ("baseline_claims", "simulated_claims"),
                             ("baseline_net_income", "simulated_net_income"))
            )
            result["checks"]["simulator_baseline_matches_cube"] = all(
                kpis.get(kpi) is not None and cube_totals.get(measure) is not None
                and abs(kpis[kpi] - cube_totals[measure]) < 0.01
                for kpi, measure in (("baseline_premium", "Variance.actualPremium"),
                                     ("baseline_claims", "Variance.actualClaims"),
                                     ("baseline_net_income", "Variance.actualNetIncome"))
            )
            result["summary_fields"]["direct_cube_totals"] = cube_totals
            result["summary_fields"]["balance_sheet_identity_verified"] = body.get("balance_sheet_identity_verified")
            result["summary_fields"]["kpis"] = kpis
    except Exception as error:
        result["error"] = f"{type(error).__name__}: {error}"
        result["checks"] = {"request_succeeded": False}
    result["latency_ms"] = round((perf_counter() - started) * 1000, 2)
    return result


def main():
    with requests.Session() as session:
        ready = False
        for _ in range(60):
            try:
                if session.get("http://localhost:8000/readyz", timeout=3).ok:
                    ready = True
                    break
            except requests.RequestException:
                pass
            sleep(1)
        if not ready:
            raise SystemExit("Agent API did not become ready at http://localhost:8000/readyz")

        cases = [
            ("Dashboard service health", "GET", "/health", None, None),
            ("Cube catalog", "GET", "/cubes", None, None),
            ("Variance metadata", "GET", "/cubes/Variance/metadata", None, None),
            ("Dashboard query templates", "GET", "/query/templates", None, None),
            ("Executive summary", "POST", "/query/natural-language", {"question": "Show the executive summary by business line", "cube": "Variance", "context": {"dashboard_template": "executive_summary", "dashboard_agent": True}}, None),
            ("Variance waterfall", "POST", "/query/natural-language", {"question": "Show the variance waterfall bridge from budget to actual", "cube": "Variance", "context": {"dashboard_template": "variance_waterfall", "dashboard_agent": True}}, None),
            ("Variance drivers", "POST", "/analysis/variance-drivers", {"cube": "Variance", "top_n": 5, "dimensions": ["BusinessLine", "Country", "Customer"]}, None),
            ("Business line screen", "GET", "/analysis/business-line", None, {"cube": "Variance"}),
            ("Geography screen", "GET", "/analysis/geography", None, {"cube": "Variance"}),
            ("Quarterly trends (Netherlands)", "GET", "/analysis/timeseries", None, {"granularity": "quarterly", "country": "Netherlands"}),
            ("Balance sheet (Netherlands)", "GET", "/analysis/balance-sheet", None, {"granularity": "quarterly", "country": "Netherlands"}),
            ("Policy drill-through (Netherlands)", "POST", "/analysis/drilldown", {"cube": "Variance", "country": "Netherlands", "limit": 20}, None),
            ("Zero-shock simulator (all countries)", "POST", "/simulate", {"business_line": "All", "country": "All", "granularity": "quarterly", "fiscal_year": None, "premium_rate_change_pct": 0, "policy_volume_change_pct": 0, "retention_shift_pct": 0, "claims_frequency_change_pct": 0, "claims_severity_change_pct": 0, "expense_ratio_delta_bps": 0, "reinsurance_cession_delta_pct": 0, "fx_shock_pct": 0, "investment_yield_delta_bps": 0, "tax_rate_pct": None, "reserve_strengthening_pct": 0, "capital_injection_millions": 0}, None),
            ("AI insights (deterministic grounded path)", "GET", "/analysis/insights", None, {"refresh": "false", "use_ai": "false"}),
            ("Enterprise explorer", "GET", "/analysis/enterprise/overview", None, {"dimension": "BusinessLine", "fiscal_year": 2026}),
        ]
        results = [api_case(session, *case) for case in cases]

    passed = sum(all(item["checks"].values()) for item in results)
    report = {
        "suite": "CFO Dashboard screen API and Cube provenance regression",
        "base_url": API,
        "passed": passed,
        "total": len(results),
        "screenshot": "cfo_dashboard_overview.png",
        "results": results,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    md = ["# CFO Dashboard Screen Regression", "", f"- Result: **{passed}/{len(results)} passed**", "",
          "| Screen / flow | Result | Latency | Cube parity |", "|---|---:|---:|---|"]
    for result in results:
        ok = all(result["checks"].values())
        parity = ", ".join("match" if item["matches_direct_cube"] else ("query ok" if item["matches_direct_cube"] is None else "MISMATCH") for item in result.get("parity", [])) or "n/a"
        md.append(f"| {result['screen']} | {'PASS' if ok else 'FAIL'} | {result['latency_ms']:.0f} ms | {parity} |")
        if result.get("error"):
            md.append(f"\nError for **{result['screen']}**: `{result['error']}`\n")
    md.extend(["", "The JSON companion records endpoint results, checks, timings, returned KPI totals, and each Cube query used for direct query execution.", "", "![CFO Dashboard Executive Overview](cfo_dashboard_overview.png)", ""])
    REPORT.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
    print(f"JSON report: {REPORT}")
    print(f"Markdown report: {REPORT.with_suffix('.md')}")
    print(f"Result: {passed}/{len(results)} passed")
    return int(passed != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
