from decimal import Decimal
import unittest

from agent.skills.simulation import SimulationEngine, SimulationParams
from agent.tools.cubejs_client import QueryResult
from scheduler.jobs.balance_sheet_load import build_balance_sheet_records
from scheduler.jobs.budget_load import generate_budget_data
from scheduler.jobs.db_utils import compute_pnl_components
from scheduler.jobs.forecast_load import generate_forecast_data
from scheduler.jobs.variance_load import generate_variance_data


class _FakeCubeClient:
    def __init__(self, pnl_rows, bs_rows):
        self.pnl_rows = pnl_rows
        self.bs_rows = bs_rows

    def execute_query(self, query, cache=None):
        measures = query.get("measures", [])
        if any(m.startswith("BalanceSheet.") for m in measures):
            return QueryResult(
                success=True,
                summary="bs",
                data=self.bs_rows,
                columns=measures,
                row_count=len(self.bs_rows),
                execution_time_ms=4.0,
                query=query,
            )
        return QueryResult(
            success=True,
            summary="pnl",
            data=self.pnl_rows,
            columns=measures,
            row_count=len(self.pnl_rows),
            execution_time_ms=6.0,
            query=query,
        )


def _sample_cube_rows():
    pnl_rows = [
        {
            "Time.fiscalYear": 2026,
            "Time.fiscalQuarter": 1,
            "Time.fiscalPeriod": "FY2026-Q1",
            "BusinessLine.businessLineName": "Health",
            "Variance.actualPremium": 10_000_000.0,
            "Variance.actualCededPremium": 1_800_000.0,
            "Variance.actualNetPremium": 8_200_000.0,
            "Variance.actualClaims": 6_500_000.0,
            "Variance.actualCededClaims": 1_170_000.0,
            "Variance.actualNetClaims": 5_330_000.0,
            "Variance.actualExpenses": 2_400_000.0,
            "Variance.actualProfit": 1_100_000.0,
            "Variance.actualInvestmentIncome": 498_150.0,
            "Variance.actualTaxExpense": 203_311.5,
            "Variance.actualNetIncome": 764_838.5,
        },
        {
            "Time.fiscalYear": 2026,
            "Time.fiscalQuarter": 2,
            "Time.fiscalPeriod": "FY2026-Q2",
            "BusinessLine.businessLineName": "Motor & Fleet",
            "Variance.actualPremium": 20_000_000.0,
            "Variance.actualCededPremium": 3_600_000.0,
            "Variance.actualNetPremium": 16_400_000.0,
            "Variance.actualClaims": 13_600_000.0,
            "Variance.actualCededClaims": 2_448_000.0,
            "Variance.actualNetClaims": 11_152_000.0,
            "Variance.actualExpenses": 4_800_000.0,
            "Variance.actualProfit": 1_600_000.0,
            "Variance.actualInvestmentIncome": 996_300.0,
            "Variance.actualTaxExpense": 303_303.0,
            "Variance.actualNetIncome": 1_140_997.0,
        },
    ]
    bs_rows = [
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
        },
        {
            "BusinessLine.businessLineName": "Motor & Fleet",
            "BalanceSheet.cashAndEquivalents": 25_000_000.0,
            "BalanceSheet.investmentPortfolio": 80_000_000.0,
            "BalanceSheet.premiumsReceivable": 9_000_000.0,
            "BalanceSheet.reinsuranceRecoverables": 7_000_000.0,
            "BalanceSheet.deferredAcquisitionCosts": 5_000_000.0,
            "BalanceSheet.totalAssets": 126_000_000.0,
            "BalanceSheet.claimsReserves": 58_000_000.0,
            "BalanceSheet.unearnedPremiumReserves": 30_000_000.0,
            "BalanceSheet.reinsurancePayables": 3_000_000.0,
            "BalanceSheet.otherLiabilities": 5_000_000.0,
            "BalanceSheet.totalLiabilities": 96_000_000.0,
            "BalanceSheet.shareholdersEquity": 30_000_000.0,
            "BalanceSheet.requiredSolvencyCapital": 16_000_000.0,
        },
    ]
    return pnl_rows, bs_rows


class TestETLAndSimulationEngine(unittest.TestCase):
    def test_etl_pnl_components_satisfy_check_constraints(self):
        prem = Decimal("100000.00")
        claims = Decimal("65000.00")
        expenses = Decimal("24000.00")
        pnl = compute_pnl_components(prem, claims, expenses, reinsurance_id=1)

        self.assertEqual(pnl["net_premium"], prem - pnl["ceded_premium"])
        self.assertEqual(pnl["net_claims"], claims - pnl["ceded_claims"])
        expected_ni = (
            pnl["net_premium"] - pnl["net_claims"] - expenses + pnl["investment_income"] - pnl["tax_expense"]
        )
        self.assertEqual(pnl["net_income"], expected_ni)

    def test_etl_balance_sheet_records_enforce_accounting_identity(self):
        agg_rows = [
            (
                1, 1, 1, 20261030, 2026, 1,
                Decimal("50000"), Decimal("32000"), Decimal("12000"), Decimal("9000"), Decimal("5760"), Decimal("4500"),
                Decimal("48000"), Decimal("30000"), Decimal("11500"), Decimal("4300"),
                Decimal("49000"), Decimal("31000"), Decimal("11800"), Decimal("4400"),
            )
        ]
        flags = {20261030: {"is_month_end": True, "is_quarter_end": False, "is_half_year_end": False, "is_year_end": False}}
        recs = build_balance_sheet_records(agg_rows, flags, latest_time_key=20261030, batch_id="BS_TEST")
        self.assertEqual(len(recs), 1)
        r = recs[0]
        # Asset sum == total_assets (index 4..8 sum == index 9)
        self.assertEqual(r[4] + r[5] + r[6] + r[7] + r[8], r[9])
        # Liability sum == total_liabilities (index 10..13 sum == index 14)
        self.assertEqual(r[10] + r[11] + r[12] + r[13], r[14])
        # Total Assets == Total Liabilities + Equity (r[9] == r[14] + r[15])
        self.assertEqual(r[9], r[14] + r[15])
        # Budget & Forecast accounting identities
        self.assertEqual(r[17], r[19] + r[20])
        self.assertEqual(r[21], r[23] + r[24])
        # Snapshot flags
        self.assertTrue(r[25])   # is_month_end
        self.assertFalse(r[26])  # is_quarter_end
        self.assertTrue(r[29])   # is_latest_snapshot
        # Realistic initial Solvency Ratio (equity / scr between 120% and 260%)
        solvency_pct = float(r[15] / r[16] * 100)
        self.assertGreaterEqual(solvency_pct, 120.0)
        self.assertLessEqual(solvency_pct, 260.0)

    def test_budget_forecast_variance_generators_end_to_end(self):
        dims = {
            "policies": [(1, 10, 1, 100, "US", "USD")],
            "business_lines": {1: "Health"},
            "countries": [(100, "US")],
            "time": [(20261001, 10, 1, 1)],
            "channels": [(1, "DIR")],
            "products_by_bl": {1: [5]},
            "currencies": {"USD": 1},
            "reinsurance": [2],
        }
        b_recs = generate_budget_data(dims, 2026, "BUD_TEST")
        self.assertEqual(len(b_recs), 1)
        b = b_recs[0]
        # Adapt budget record into SELECT tuple shape expected by generate_forecast_data
        f_input = [(b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7], b[8], b[9], b[10], b[11], b[12], b[20], b[21])]
        f_recs = generate_forecast_data(f_input, {1: "Health"}, "F01", "FCST_TEST")
        self.assertEqual(len(f_recs), 1)
        f = f_recs[0]
        # Adapt budget+forecast into SELECT tuple shape expected by generate_variance_data
        v_input = [(
            b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7], b[8],
            b[9], b[10], b[11], b[12], b[13], b[14], b[15], b[16], b[17], b[18], b[19],
            f[9], f[10], f[11], f[12], f[13], f[14], f[15], f[16], f[17], f[18], f[19],
            b[20], b[21],
        )]
        v_recs = generate_variance_data(v_input, {1: "Health"}, "VAR_TEST")
        self.assertEqual(len(v_recs), 1)
        v = v_recs[0]
        # Check variance bridge sum == budget_var_premium (v[60..64] vs v[42])
        self.assertEqual(v[60] + v[61] + v[62] + v[63] + v[64], v[42])

    def test_simulation_zero_shock_preserves_baseline_and_identity(self):
        pnl_rows, bs_rows = _sample_cube_rows()
        client = _FakeCubeClient(pnl_rows, bs_rows)
        res = SimulationEngine().run_simulation(client, SimulationParams())

        self.assertTrue(res["success"])
        self.assertTrue(res["grounding_verified"])
        self.assertTrue(res["balance_sheet_identity_verified"])
        kpis = res["kpis"]
        self.assertAlmostEqual(kpis["simulated_premium"], kpis["baseline_premium"], places=2)
        self.assertAlmostEqual(kpis["simulated_claims"], kpis["baseline_claims"], places=2)
        self.assertAlmostEqual(kpis["simulated_net_income"], kpis["baseline_net_income"], places=2)
        self.assertAlmostEqual(kpis["simulated_equity"], kpis["baseline_equity"], places=2)

    def test_simulation_catastrophe_shock_impacts_claims_pnl_and_balance_sheet(self):
        pnl_rows, bs_rows = _sample_cube_rows()
        client = _FakeCubeClient(pnl_rows, bs_rows)
        params = SimulationParams(
            claims_frequency_change_pct=30.0,
            claims_severity_change_pct=20.0,
            reserve_strengthening_pct=10.0,
            capital_injection_millions=25.0,
        )
        res = SimulationEngine().run_simulation(client, params)

        self.assertTrue(res["success"])
        self.assertTrue(res["balance_sheet_identity_verified"])
        kpis = res["kpis"]
        self.assertGreater(kpis["simulated_claims"], kpis["baseline_claims"])
        self.assertGreater(kpis["simulated_loss_ratio_pct"], kpis["baseline_loss_ratio_pct"])
        self.assertLess(kpis["simulated_net_income"], kpis["baseline_net_income"])
        self.assertGreater(kpis["simulated_claims_reserves"], kpis["baseline_claims_reserves"])

        # Verify A == L + E exactly on simulated balance sheet statement
        bs_map = {item["key"]: item["simulated"] for item in res["balance_sheet_statement"]}
        self.assertAlmostEqual(
            bs_map["total_assets"],
            bs_map["total_liabilities"] + bs_map["shareholders_equity"],
            places=2,
        )
        # Verify Immediate, Short-Term, and Long-Term CFO action recommendations
        actions = res["recommended_actions"]
        self.assertGreaterEqual(len(actions["immediate"]), 1)
        self.assertGreaterEqual(len(actions["short_term"]), 1)
        self.assertGreaterEqual(len(actions["long_term"]), 1)

    def test_simulation_multi_year_pnl_annualizes_equity_impact(self):
        # Duplicate 2026 rows across 2024, 2025, 2026 (3 fiscal years)
        pnl_1y, bs_rows = _sample_cube_rows()
        pnl_3y = []
        for fy in (2024, 2025, 2026):
            for r in pnl_1y:
                copy_r = dict(r)
                copy_r["Time.fiscalYear"] = fy
                pnl_3y.append(copy_r)

        res_1y = SimulationEngine().run_simulation(
            _FakeCubeClient(pnl_1y, bs_rows),
            SimulationParams(premium_rate_change_pct=10.0),
        )
        res_3y = SimulationEngine().run_simulation(
            _FakeCubeClient(pnl_3y, bs_rows),
            SimulationParams(premium_rate_change_pct=10.0),
        )
        # Equity & Solvency impact must be identical whether 1 year or 3 years of P&L history are queried
        self.assertAlmostEqual(
            res_1y["kpis"]["simulated_equity"],
            res_3y["kpis"]["simulated_equity"],
            places=2,
        )
        self.assertAlmostEqual(
            res_1y["kpis"]["simulated_solvency_ratio_pct"],
            res_3y["kpis"]["simulated_solvency_ratio_pct"],
            places=2,
        )

    def test_simulation_with_empty_cube_fails_without_fabricating_baseline(self):
        client = _FakeCubeClient([], [])
        res = SimulationEngine().run_simulation(client, SimulationParams(premium_rate_change_pct=10.0))
        self.assertFalse(res["success"])
        self.assertTrue(res["grounding_verified"])


if __name__ == "__main__":
    unittest.main()
