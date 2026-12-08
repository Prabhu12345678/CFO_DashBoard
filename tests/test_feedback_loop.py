import unittest

from scripts.ask_ai_regression import score_case
from scripts.analyst_feedback_loop import (
    ALL_100_CASES,
    AnalystEvalCase,
    evaluate_response,
    render_markdown_report,
    synthesize_corrections,
)


class TestAnalystFeedbackLoop(unittest.TestCase):
    def test_interactive_score_flags_wrong_period_and_offsetting_group_totals(self):
        reference = {
            "measures": ["Variance.actualPremium"],
            "dimensions": ["Country.countryName"],
            "filters": [{"member": "Time.fiscalYear", "operator": "equals", "values": ["2026"]}],
        }
        query = {
            **reference,
            "filters": [{"member": "Time.fiscalYear", "operator": "equals", "values": ["2025"]}],
        }
        expected = [
            {"Country.countryName": "Germany", "Variance.actualPremium": "10.00"},
            {"Country.countryName": "France", "Variance.actualPremium": "20.00"},
        ]
        response = {
            "success": True, "grounding_verified": True, "row_count": 2, "query": query,
            "data": [
                {"Country.countryName": "Germany", "Variance.actualPremium": "20.00"},
                {"Country.countryName": "France", "Variance.actualPremium": "10.00"},
            ],
        }
        checks = score_case({"reference": reference}, response, expected)
        self.assertTrue(checks["metric"] and checks["grouping"] and checks["filters"])
        self.assertFalse(checks["period"])
        self.assertFalse(checks["totals"])

    def test_evaluate_detects_missing_filter_spurious_geo_and_wrong_sort(self):
        case = AnalystEvalCase(
            case_id="top_profitable_health",
            category="customers_ranking",
            question="Who are the top profitable customers for Health?",
            required_filter_values=("Health",),
            forbid_unrequested_geo_filters=True,
            expected_order_direction="desc",
            expected_order_measure_substrings=("actualProfit",),
            max_limit=10,
        )
        payload = {
            "success": True,
            "row_count": 10,
            "grounding_verified": True,
            "query_source": "AI Inference (ollama/llama3.2) -> Cube.js JSON",
            "answer_source": "AI Inference (ollama/llama3.2) — Grounding Verified",
            "llm_status_note": None,
            "query": {
                "measures": ["PortfolioPerformanceView.actualProfit"],
                "dimensions": ["PortfolioPerformanceView.customerName"],
                "filters": [{"dimension": "PortfolioPerformanceView.region", "operator": "equals", "values": ["North America"]}],
                "order": {"PortfolioPerformanceView.fiscalYear": "asc"},
                "limit": 10,
            },
            "answer": "Customer A profit is $500,000.",
        }
        ev = evaluate_response(case, payload, latency_ms=1200.0)
        self.assertFalse(ev.passed)
        self.assertIn("MISSING_REQUESTED_FILTER", ev.issue_codes)
        self.assertIn("SPURIOUS_GEO_FILTER", ev.issue_codes)
        self.assertIn("MISSING_OR_WRONG_RANKING_ORDER", ev.issue_codes)

        suggestions = synthesize_corrections([ev])
        codes = [s.issue_code for s in suggestions]
        self.assertEqual(suggestions[0].severity, "HIGH")
        self.assertIn("MISSING_REQUESTED_FILTER", codes)
        self.assertIn("SPURIOUS_GEO_FILTER", codes)

    def test_clean_passing_case_and_markdown_rendering(self):
        case = AnalystEvalCase(
            case_id="exec_summary",
            category="executive_summary",
            question="Show actual premium by business line",
            expected_measure_substrings=("actualPremium",),
            expected_dimension_substrings=("businessLineName",),
            forbid_unrequested_geo_filters=True,
        )
        payload = {
            "success": True,
            "row_count": 3,
            "grounding_verified": True,
            "query_source": "AI Inference (ollama/llama3.2) -> Cube.js JSON",
            "answer_source": "AI Inference (ollama/llama3.2) — Grounding Verified",
            "llm_status_note": None,
            "query": {
                "measures": ["PortfolioPerformanceView.actualPremium"],
                "dimensions": ["PortfolioPerformanceView.businessLineName"],
                "filters": [],
                "limit": 10,
            },
            "answer": "Health actual premium is $501,333,866.46.",
        }
        ev = evaluate_response(case, payload, latency_ms=950.0)
        self.assertTrue(ev.passed)
        self.assertEqual(ev.score, 100)
        self.assertEqual(synthesize_corrections([ev]), [])

        md = render_markdown_report({
            "cycle": 1,
            "timestamp_utc": "2026-12-03T00:00:00+00:00",
            "suite": "core",
            "policy_check": {
                "policy_ok": True,
                "active_provider": "ollama",
                "model": "llama3.2",
                "sandbox_mode": True,
                "web_search_enabled": False,
            },
            "summary": {
                "total_cases": 1,
                "passed_cases": 1,
                "pass_rate_pct": 100.0,
                "average_score": 100.0,
                "avg_latency_ms": 950.0,
            },
            "evaluations": [
                {
                    "case_id": ev.case_id,
                    "passed": ev.passed,
                    "score": ev.score,
                    "query_source": ev.query_source,
                    "answer_source": ev.answer_source,
                    "latency_ms": ev.latency_ms,
                    "issues": ev.issues,
                }
            ],
            "correction_suggestions": [],
        })
        self.assertIn("1/1 (100.0%)", md)
        self.assertIn("No corrections suggested", md)

    def test_hundred_suite_has_100_unique_questions_and_deterministic_sandbox_eval(self):
        self.assertEqual(len(ALL_100_CASES), 100)
        self.assertEqual(len({c.case_id for c in ALL_100_CASES}), 100)
        self.assertEqual(len({c.question.lower() for c in ALL_100_CASES}), 100)

        case = ALL_100_CASES[0]
        ev = evaluate_response(
            case,
            {
                "success": True,
                "row_count": 3,
                "grounding_verified": True,
                "query_source": "Deterministic Intent Router (AI provider not active)",
                "answer_source": "Deterministic Point-to-Point Statement Formatter (executive_summary)",
                "llm_status_note": None,
                "query": {
                    "measures": ["Variance.actualPremium", "Variance.budgetPremium"],
                    "dimensions": ["BusinessLine.businessLineName"],
                },
                "answer": "Executive Summary...",
            },
            latency_ms=25.0,
            deterministic_sandbox=True,
        )
        self.assertTrue(ev.passed)
        self.assertEqual(ev.score, 100)


if __name__ == "__main__":
    unittest.main()
