import unittest
from agent.skills.grounding import (
    build_fact_pack,
    compute_simulation_confidence,
    verify_text_grounding,
)
from agent.skills.query_cubes import QueryCubesSkill
from agent.tools.cubejs_client import QueryResult


class _StubClient:
    def __init__(self, rows):
        self._rows = rows

    def test_connection(self):
        return True

    def execute_query(self, query, cache=None):
        cols = list(self._rows[0].keys()) if self._rows else []
        return QueryResult(
            success=True,
            summary="ok",
            data=self._rows,
            columns=cols,
            row_count=len(self._rows),
            execution_time_ms=5.0,
            query=query,
        )


class TestGroundingAndConfidence(unittest.TestCase):
    def test_fact_pack_aggregates_all_rows_without_truncation(self):
        # 25 rows x 1000 = 25,000 (catches old [:10] and [:15] truncation bugs)
        rows = [
            {
                "BusinessLine.businessLineName": "Health",
                "Variance.actualPremium": 1000.0,
                "Variance.actualClaims": 600.0,
                "Variance.actualExpenses": 200.0,
                "Variance.actualProfit": 200.0,
                "Variance.budgetPremium": 900.0,
            }
            for _ in range(25)
        ]
        pack = build_fact_pack(
            rows,
            queries=[{"measures": ["Variance.actualPremium"]}],
            expected_measures=["Variance.actualPremium", "Variance.actualClaims", "Variance.actualProfit"],
        )
        self.assertEqual(pack.row_count, 25)
        self.assertEqual(pack.exact_totals["Variance.actualPremium"], 25000.0)
        self.assertEqual(pack.exact_totals["Variance.actualClaims"], 15000.0)
        self.assertEqual(pack.derived_ratios["actualLossRatioPct"], 60.0)
        self.assertEqual(pack.derived_ratios["actualCombinedRatioPct"], 80.0)
        self.assertGreaterEqual(pack.confidence.score, 0.8)
        self.assertEqual(pack.confidence.label, "High")

    def test_query_cubes_skill_summary_sums_all_rows(self):
        rows = [{"Variance.actualPremium": 100.0} for _ in range(20)]
        skill = QueryCubesSkill(client=_StubClient(rows))
        res = skill.execute_query({"measures": ["Variance.actualPremium"]})
        self.assertTrue(res.success)
        self.assertIn("total=2,000.00", res.summary)

    def test_empty_dataset_never_assumes_values(self):
        pack = build_fact_pack([], expected_measures=["Variance.actualPremium", "BalanceSheet.totalAssets"])
        self.assertEqual(pack.row_count, 0)
        self.assertEqual(pack.confidence.score, 0.0)
        self.assertEqual(pack.confidence.label, "Low")
        self.assertEqual(
            pack.unavailable_metrics,
            ["Variance.actualPremium", "BalanceSheet.totalAssets"],
        )

    def test_verify_text_grounding_accepts_grounded_and_rejects_hallucinations(self):
        rows = [
            {
                "BusinessLine.businessLineName": "Health",
                "Variance.actualPremium": 5_000_000.0,
                "Variance.actualClaims": 3_250_000.0,
                "Variance.actualProfit": 550_000.0,
            }
        ]
        pack = build_fact_pack(rows)
        ok_text = "Health actual premium in 2024 and 2025 is $5,000,000 with claims of $3,250,000 (loss ratio 65.0%)."
        grounded, bad = verify_text_grounding(ok_text, pack)
        self.assertTrue(grounded, msg=f"Unexpected ungrounded tokens: {bad}")

        bad_text = "Health actual premium is $5,000,000 and assumed balance sheet debt is $99,888,777."
        grounded2, bad2 = verify_text_grounding(bad_text, pack)
        self.assertFalse(grounded2)
        self.assertIn("$99,888,777", bad2)

        # Strict decimal grounding: fabricated round amounts ($998,000.00) or /100 splits ($151.49) must be rejected
        var_pack = build_fact_pack([
            {"Customer.customerName": "Dominguez Ltd", "Variance.budgetVarPremium": 998151.49, "Variance.actualClaims": 15149.0}
        ])
        self.assertTrue(verify_text_grounding("Dominguez Ltd budget variance is $998,151.49.", var_pack)[0])
        grounded3, bad3 = verify_text_grounding(
            "Dominguez Ltd: $998,151.49 vs $998,000.00 = $151.49.", var_pack
        )
        self.assertFalse(grounded3)
        self.assertIn("$998,000.00", bad3)
        self.assertIn("$151.49", bad3)

        # Identifier suffixes like POL-0240, POL-0211 must not be misparsed as negative numbers (-0240)
        pol_pack = build_fact_pack([
            {"Policies.policyNumber": "POL-0240", "Policies.annualPremium": 12500.0}
        ])
        pol_ok, pol_bad = verify_text_grounding(
            "Active policy POL-0240 has an annual premium of $12,500.00.", pol_pack
        )
        self.assertTrue(pol_ok, msg=f"Unexpected ungrounded tokens: {pol_bad}")

        # Formula multiplier '* 100' and query 'limit 100' must not trigger false ungrounded '100'
        formula_ok, formula_bad = verify_text_grounding(
            "Health actual premium is $5,000,000 (variance % = (Actual - Budget) / Budget * 100, limit 100).",
            pack,
        )
        self.assertTrue(formula_ok, msg=f"Unexpected ungrounded tokens: {formula_bad}")

    def test_simulation_confidence_decays_under_extreme_stress_and_missing_bs(self):
        base_pack = build_fact_pack([{"Variance.actualPremium": 1_000_000.0}] * 10)
        calm_conf = compute_simulation_confidence(
            base_pack.confidence, {"claims_freq": 0.0, "rate": 0.0}, period_count=8, balance_sheet_present=True
        )
        stress_conf = compute_simulation_confidence(
            base_pack.confidence, {"claims_freq": 0.8, "claims_sev": 0.8}, period_count=8, balance_sheet_present=True
        )
        no_bs_conf = compute_simulation_confidence(
            base_pack.confidence, {"claims_freq": 0.0}, period_count=8, balance_sheet_present=False
        )
        self.assertGreater(calm_conf.score, stress_conf.score)
        self.assertGreater(calm_conf.score, no_bs_conf.score)


if __name__ == "__main__":
    unittest.main()
