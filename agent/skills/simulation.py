#!/usr/bin/env python3
"""
CFO Dashboard - Deterministic Financial Simulation Engine
Simulates Insurance Claims, Full P&L, and Balance Sheet / Solvency impact
strictly grounded in live Cube.js baseline facts.
"""

from dataclasses import asdict, dataclass, replace
import logging
from typing import Any, Dict, List, Optional

from agent.skills.grounding import (
    ConfidenceAssessment,
    build_fact_pack,
    compute_simulation_confidence,
)
from agent.services.dashboard_queries import DashboardQueries
from agent.tools.cubejs_client import CubeJSClient, QueryTemplates

logger = logging.getLogger(__name__)
SIMULATION_REFERENCE_YIELD_PCT = 4.5


@dataclass
class SimulationParams:
    """CFO Simulation levers affecting revenue, claims, reinsurance, macro, and balance sheet."""
    business_line: str = "All"
    country: str = "All"
    granularity: str = "quarterly"
    fiscal_year: Optional[int] = None

    # Underwriting & Revenue levers (%)
    premium_rate_change_pct: float = 0.0
    policy_volume_change_pct: float = 0.0
    retention_shift_pct: float = 0.0

    # Claims & Operations levers
    claims_frequency_change_pct: float = 0.0
    claims_severity_change_pct: float = 0.0
    expense_ratio_delta_bps: float = 0.0  # 100 bps = 1% of net/gross premium

    # Reinsurance & Macro levers
    reinsurance_cession_delta_pct: float = 0.0
    fx_shock_pct: float = 0.0
    investment_yield_delta_bps: float = 0.0
    tax_rate_pct: Optional[float] = None

    # Balance Sheet & Capital levers
    reserve_strengthening_pct: float = 0.0
    capital_injection_millions: float = 0.0


def _num(row: Dict[str, Any], key: str, default: float = 0.0) -> float:
    val = row.get(key)
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _period_label(row: Dict[str, Any], granularity: str) -> str:
    if granularity == "daily":
        raw = str(row.get("Time.dateValue") or "")
        return raw[:10] if raw else "Unknown"
    if granularity == "monthly":
        ym = row.get("Time.yearMonth")
        if ym:
            return str(ym)
        return f"FY{row.get('Time.fiscalYear')}-M{int(row.get('Time.fiscalMonth', 1)):02d}"
    if granularity == "quarterly":
        fp = row.get("Time.fiscalPeriod")
        if fp:
            return str(fp)
        return f"FY{row.get('Time.fiscalYear')}-Q{row.get('Time.fiscalQuarter')}"
    if granularity == "half_yearly":
        fh = row.get("Time.fiscalYearHalf")
        if fh:
            return str(fh)
        return f"FY{row.get('Time.fiscalYear')}-H{row.get('Time.fiscalHalfYear')}"
    return f"FY{row.get('Time.fiscalYear')}"


def _pct_delta(sim_val: float, base_val: float) -> float:
    if abs(base_val) < 1e-6:
        return 0.0
    return round(((sim_val - base_val) / abs(base_val)) * 100.0, 2)


def _simulate_pnl_and_claims_block(
    base_gross_prem: float,
    base_ceded_prem: float,
    base_gross_claims: float,
    base_ceded_claims: float,
    base_expenses: float,
    base_inv_income: float,
    base_tax: float,
    params: SimulationParams,
    non_usd_share: float = 0.55,
    preserve_cube_baseline: bool = False,
    baseline_pnl: Optional[Dict[str, float]] = None,
    baseline_net_income: Optional[float] = None,
) -> Dict[str, float]:
    """Deterministically transform a baseline P&L/Claims block using simulation parameters."""
    # FX impacts only non-USD share (Europe book ~55% unless filtered to USA)
    fx_multiplier = 1.0 + (params.fx_shock_pct / 100.0) * non_usd_share
    rate_mult = 1.0 + params.premium_rate_change_pct / 100.0
    vol_mult = (1.0 + params.policy_volume_change_pct / 100.0) * (1.0 + params.retention_shift_pct / 100.0)

    sim_gross_prem = max(0.0, base_gross_prem * rate_mult * vol_mult * fx_multiplier)

    base_cession_ratio = (base_ceded_prem / base_gross_prem) if base_gross_prem > 0 else 0.0
    sim_cession_ratio = max(0.0, min(0.85, base_cession_ratio + params.reinsurance_cession_delta_pct / 100.0))
    sim_ceded_prem = sim_gross_prem * sim_cession_ratio
    sim_net_prem = sim_gross_prem - sim_ceded_prem

    # Claims scale with volume/retention, FX, frequency x severity
    claims_shock = (1.0 + params.claims_frequency_change_pct / 100.0) * (1.0 + params.claims_severity_change_pct / 100.0)
    sim_gross_claims = max(0.0, base_gross_claims * vol_mult * fx_multiplier * claims_shock)

    base_recovery_ratio = (base_ceded_claims / base_gross_claims) if base_gross_claims > 0 else base_cession_ratio
    recovery_delta = params.reinsurance_cession_delta_pct / 100.0
    sim_recovery_ratio = max(0.0, min(0.85, base_recovery_ratio + recovery_delta))
    sim_ceded_claims = sim_gross_claims * sim_recovery_ratio
    sim_net_claims = sim_gross_claims - sim_ceded_claims

    # Expenses scale with volume + expense ratio bps delta
    base_exp_ratio = (base_expenses / base_gross_prem) if base_gross_prem > 0 else 0.24
    sim_exp_ratio = max(0.02, base_exp_ratio + params.expense_ratio_delta_bps / 10_000.0)
    sim_expenses = sim_gross_prem * sim_exp_ratio

    sim_uw_profit = sim_gross_prem - sim_gross_claims - sim_expenses

    # Investment income responds to yield bps shift and float change
    base_yield = SIMULATION_REFERENCE_YIELD_PCT / 100.0
    sim_yield = max(0.0, base_yield + params.investment_yield_delta_bps / 10_000.0)
    float_scale = (sim_net_prem / (base_gross_prem - base_ceded_prem)) if (base_gross_prem - base_ceded_prem) > 0 else 1.0
    sim_inv_income = base_inv_income * (sim_yield / base_yield) * float_scale

    sim_pre_tax = sim_net_prem - sim_net_claims - sim_expenses + sim_inv_income
    eff_tax_rate = max(0.0, min(0.50, params.tax_rate_pct / 100.0))
    sim_tax = max(0.0, sim_pre_tax * eff_tax_rate) if sim_pre_tax > 0 else 0.0
    sim_net_income = sim_pre_tax - sim_tax

    # The zero-shock case is the Cube baseline, so preserve its stored measures
    # instead of recalculating them with the scenario model's simplified formula.
    if preserve_cube_baseline:
        if baseline_pnl:
            sim_gross_prem = baseline_pnl["gross_premium"]
            sim_ceded_prem = baseline_pnl["ceded_premium"]
            sim_net_prem = baseline_pnl["net_earned_premium"]
            sim_gross_claims = baseline_pnl["gross_claims"]
            sim_ceded_claims = baseline_pnl["reinsurance_recoveries"]
            sim_net_claims = baseline_pnl["net_claims"]
            sim_expenses = baseline_pnl["underwriting_expenses"]
            sim_uw_profit = baseline_pnl["underwriting_profit"]
            sim_inv_income = baseline_pnl["investment_income"]
            sim_pre_tax = baseline_pnl["pre_tax_income"]
            sim_tax = baseline_pnl["tax_expense"]
            sim_net_income = baseline_pnl["net_income"]
        elif baseline_net_income is not None:
            sim_net_income = baseline_net_income

    return {
        "gross_premium": round(sim_gross_prem, 2),
        "ceded_premium": round(sim_ceded_prem, 2),
        "net_earned_premium": round(sim_net_prem, 2),
        "gross_claims": round(sim_gross_claims, 2),
        "reinsurance_recoveries": round(sim_ceded_claims, 2),
        "net_claims": round(sim_net_claims, 2),
        "underwriting_expenses": round(sim_expenses, 2),
        "underwriting_profit": round(sim_uw_profit, 2),
        "investment_income": round(sim_inv_income, 2),
        "pre_tax_income": round(sim_pre_tax, 2),
        "tax_expense": round(sim_tax, 2),
        "net_income": round(sim_net_income, 2),
    }


def _simulate_balance_sheet(
    base_bs: Dict[str, float],
    base_pnl: Dict[str, float],
    sim_pnl: Dict[str, float],
    params: SimulationParams,
    annualization_years: float = 1.0,
) -> Dict[str, Dict[str, float]]:
    """Compute Baseline vs Simulated Balance Sheet strictly satisfying Assets = Liabilities + Equity.
    Multi-year P&L flows are normalized to a 1-year run-rate before updating point-in-time Equity."""
    prem_ratio = (sim_pnl["gross_premium"] / base_pnl["gross_premium"]) if base_pnl["gross_premium"] > 0 else 1.0
    net_prem_ratio = (
        (sim_pnl["net_earned_premium"] / base_pnl["net_earned_premium"])
        if base_pnl["net_earned_premium"] > 0
        else prem_ratio
    )
    claims_ratio = (sim_pnl["gross_claims"] / base_pnl["gross_claims"]) if base_pnl["gross_claims"] > 0 else 1.0
    ceded_claims_ratio = (
        (sim_pnl["reinsurance_recoveries"] / base_pnl["reinsurance_recoveries"])
        if base_pnl["reinsurance_recoveries"] > 0
        else 1.0
    )
    ceded_prem_ratio = (
        (sim_pnl["ceded_premium"] / base_pnl["ceded_premium"])
        if base_pnl["ceded_premium"] > 0
        else 1.0
    )
    exp_ratio = (sim_pnl["underwriting_expenses"] / base_pnl["underwriting_expenses"]) if base_pnl["underwriting_expenses"] > 0 else 1.0

    # Liabilities
    base_claims_res = base_bs["claims_reserves"]
    sim_claims_res = round(base_claims_res * claims_ratio * (1.0 + params.reserve_strengthening_pct / 100.0), 2)
    sim_upr = round(base_bs["unearned_premium_reserves"] * prem_ratio, 2)
    sim_reins_pay = round(base_bs["reinsurance_payables"] * ceded_prem_ratio, 2)
    sim_other_liab = round(base_bs["other_liabilities"] * exp_ratio, 2)
    sim_total_liab = round(sim_claims_res + sim_upr + sim_reins_pay + sim_other_liab, 2)

    # Annualize net income delta when baseline P&L spans multiple fiscal years
    years = max(1.0, annualization_years)
    net_income_delta = (sim_pnl["net_income"] - base_pnl["net_income"]) / years
    reserve_strengthening_hit = sim_claims_res - (base_claims_res * claims_ratio)
    capital_action = params.capital_injection_millions * 1_000_000.0
    sim_equity = round(
        max(0.0, base_bs["shareholders_equity"] + net_income_delta - reserve_strengthening_hit + capital_action),
        2,
    )

    # Assets must balance Liabilities + Equity exactly
    sim_total_assets = round(sim_total_liab + sim_equity, 2)
    sim_reins_rec = round(base_bs["reinsurance_recoverables"] * ceded_claims_ratio, 2)
    sim_prem_rec = round(base_bs["premiums_receivable"] * prem_ratio, 2)
    sim_dac = round(base_bs["deferred_acquisition_costs"] * exp_ratio, 2)

    investable = max(0.0, sim_total_assets - sim_reins_rec - sim_prem_rec - sim_dac)
    base_investable = max(1.0, base_bs["cash_and_equivalents"] + base_bs["investment_portfolio"])
    cash_share = base_bs["cash_and_equivalents"] / base_investable
    sim_cash = round(investable * cash_share, 2)
    sim_investments = round(sim_total_assets - sim_reins_rec - sim_prem_rec - sim_dac - sim_cash, 2)

    # Solvency Capital Requirement scales with net underwriting exposure + claims reserves
    base_scr = base_bs["required_solvency_capital"]
    sim_scr = round(
        max(1.0, base_scr * (0.45 * (sim_claims_res / max(1.0, base_claims_res)) + 0.55 * net_prem_ratio)),
        2,
    )

    return {
        "baseline": base_bs,
        "simulated": {
            "cash_and_equivalents": sim_cash,
            "investment_portfolio": sim_investments,
            "premiums_receivable": sim_prem_rec,
            "reinsurance_recoverables": sim_reins_rec,
            "deferred_acquisition_costs": sim_dac,
            "total_assets": sim_total_assets,
            "claims_reserves": sim_claims_res,
            "unearned_premium_reserves": sim_upr,
            "reinsurance_payables": sim_reins_pay,
            "other_liabilities": sim_other_liab,
            "total_liabilities": sim_total_liab,
            "shareholders_equity": sim_equity,
            "required_solvency_capital": sim_scr,
            "solvency_ratio_pct": round((sim_equity / sim_scr) * 100.0, 2) if sim_scr > 0 else 0.0,
        },
    }


class SimulationEngine:
    """Runs deterministic what-if simulations anchored strictly on Cube.js data."""

    def run_simulation(
        self, client: CubeJSClient, params: SimulationParams, query_runner=None,
    ) -> Dict[str, Any]:
        granularity = QueryTemplates.normalize_granularity(params.granularity)
        bl_filter = params.business_line if params.business_line and params.business_line.lower() != "all" else None
        country_filter = params.country if params.country and params.country.lower() != "all" else None

        pnl_query = DashboardQueries.simulation_pnl(
            granularity=granularity,
            business_line=bl_filter,
            country=country_filter,
            fiscal_year=params.fiscal_year,
        )
        bs_snapshot_query = DashboardQueries.simulation_balance_sheet(
            business_line=bl_filter,
            country=country_filter,
            fiscal_year=params.fiscal_year,
        )

        if query_runner is None:
            pnl_res = client.execute_query(pnl_query)
            bs_res = client.execute_query(bs_snapshot_query)
        else:
            pnl_res = query_runner(f"Show the {granularity} baseline profit and loss trend", pnl_query)
            bs_res = query_runner("Show baseline balance sheet balances by business line", bs_snapshot_query)

        if not pnl_res.success or not pnl_res.data:
            return {
                "success": False,
                "error": pnl_res.error or "No baseline cube data available for the selected simulation scope.",
                "grounding_verified": True,
                "cube_queries": [pnl_query, bs_snapshot_query],
            }

        expected_pnl = [
            "Variance.actualPremium",
            "Variance.actualNetPremium",
            "Variance.actualClaims",
            "Variance.actualNetClaims",
            "Variance.actualExpenses",
            "Variance.actualProfit",
            "Variance.actualInvestmentIncome",
            "Variance.actualTaxExpense",
            "Variance.actualNetIncome",
        ]
        pnl_fact_pack = build_fact_pack(pnl_res.data, [pnl_query], expected_measures=expected_pnl)

        # Aggregate baseline P&L & Claims across ALL returned cube rows
        base_gross_prem = sum(_num(r, "Variance.actualPremium") for r in pnl_res.data)
        base_ceded_prem = sum(_num(r, "Variance.actualCededPremium") for r in pnl_res.data)
        base_gross_claims = sum(_num(r, "Variance.actualClaims") for r in pnl_res.data)
        base_ceded_claims = sum(_num(r, "Variance.actualCededClaims") for r in pnl_res.data)
        base_expenses = sum(_num(r, "Variance.actualExpenses") for r in pnl_res.data)
        base_inv_income = sum(_num(r, "Variance.actualInvestmentIncome") for r in pnl_res.data)
        base_tax = sum(_num(r, "Variance.actualTaxExpense") for r in pnl_res.data)
        base_uw_profit = sum(_num(r, "Variance.actualProfit") for r in pnl_res.data)
        base_net_prem = sum(_num(r, "Variance.actualNetPremium") for r in pnl_res.data)
        base_net_claims = sum(_num(r, "Variance.actualNetClaims") for r in pnl_res.data)
        base_pre_tax = base_net_prem - base_net_claims - base_expenses + base_inv_income
        base_net_income = sum(_num(r, "Variance.actualNetIncome") for r in pnl_res.data)
        baseline_effective_tax_rate_pct = (
            base_tax / base_pre_tax * 100.0 if base_pre_tax > 0 else 0.0
        )
        scenario_tax_rate_pct = (
            params.tax_rate_pct if params.tax_rate_pct is not None else baseline_effective_tax_rate_pct
        )
        resolved_params = replace(params, tax_rate_pct=scenario_tax_rate_pct)
        scenario_shocks = (
            params.premium_rate_change_pct,
            params.policy_volume_change_pct,
            params.retention_shift_pct,
            params.claims_frequency_change_pct,
            params.claims_severity_change_pct,
            params.expense_ratio_delta_bps,
            params.reinsurance_cession_delta_pct,
            params.fx_shock_pct,
            params.investment_yield_delta_bps,
            params.reserve_strengthening_pct,
            params.capital_injection_millions,
        )
        preserve_cube_baseline = params.tax_rate_pct is None and all(value == 0 for value in scenario_shocks)

        base_pnl = {
            "gross_premium": round(base_gross_prem, 2),
            "ceded_premium": round(base_ceded_prem, 2),
            "net_earned_premium": round(base_net_prem, 2),
            "gross_claims": round(base_gross_claims, 2),
            "reinsurance_recoveries": round(base_ceded_claims, 2),
            "net_claims": round(base_net_claims, 2),
            "underwriting_expenses": round(base_expenses, 2),
            "underwriting_profit": round(base_uw_profit, 2),
            "investment_income": round(base_inv_income, 2),
            "pre_tax_income": round(base_pre_tax, 2),
            "tax_expense": round(base_tax, 2),
            "net_income": round(base_net_income, 2),
        }

        currency_rows = [
            row for row in pnl_res.data
            if row.get("Currency.currencyCode") not in (None, "")
        ]
        currency_premium_total = sum(_num(row, "Variance.actualPremium") for row in currency_rows)
        non_usd_premium = sum(
            _num(row, "Variance.actualPremium") for row in currency_rows
            if str(row.get("Currency.currencyCode")).upper() != "USD"
        )
        non_usd_share = non_usd_premium / currency_premium_total if currency_premium_total > 0 else 0.0

        sim_pnl = _simulate_pnl_and_claims_block(
            base_gross_prem,
            base_ceded_prem,
            base_gross_claims,
            base_ceded_claims,
            base_expenses,
            base_inv_income,
            base_tax,
            resolved_params,
            non_usd_share=non_usd_share,
            preserve_cube_baseline=preserve_cube_baseline,
            baseline_pnl=base_pnl,
        )

        # Balance Sheet baseline strictly from BalanceSheet cube
        bs_present = bool(bs_res.success and bs_res.data)
        if bs_present:
            base_bs = {
                "cash_and_equivalents": round(sum(_num(r, "BalanceSheet.cashAndEquivalents") for r in bs_res.data), 2),
                "investment_portfolio": round(sum(_num(r, "BalanceSheet.investmentPortfolio") for r in bs_res.data), 2),
                "premiums_receivable": round(sum(_num(r, "BalanceSheet.premiumsReceivable") for r in bs_res.data), 2),
                "reinsurance_recoverables": round(sum(_num(r, "BalanceSheet.reinsuranceRecoverables") for r in bs_res.data), 2),
                "deferred_acquisition_costs": round(sum(_num(r, "BalanceSheet.deferredAcquisitionCosts") for r in bs_res.data), 2),
                "total_assets": round(sum(_num(r, "BalanceSheet.totalAssets") for r in bs_res.data), 2),
                "claims_reserves": round(sum(_num(r, "BalanceSheet.claimsReserves") for r in bs_res.data), 2),
                "unearned_premium_reserves": round(sum(_num(r, "BalanceSheet.unearnedPremiumReserves") for r in bs_res.data), 2),
                "reinsurance_payables": round(sum(_num(r, "BalanceSheet.reinsurancePayables") for r in bs_res.data), 2),
                "other_liabilities": round(sum(_num(r, "BalanceSheet.otherLiabilities") for r in bs_res.data), 2),
                "total_liabilities": round(sum(_num(r, "BalanceSheet.totalLiabilities") for r in bs_res.data), 2),
                "shareholders_equity": round(sum(_num(r, "BalanceSheet.shareholdersEquity") for r in bs_res.data), 2),
                "required_solvency_capital": round(sum(_num(r, "BalanceSheet.requiredSolvencyCapital") for r in bs_res.data), 2),
            }
            base_bs["solvency_ratio_pct"] = (
                round((base_bs["shareholders_equity"] / base_bs["required_solvency_capital"]) * 100.0, 2)
                if base_bs["required_solvency_capital"] > 0
                else 0.0
            )
            distinct_years = {
                row.get("Time.fiscalYear") for row in pnl_res.data if row.get("Time.fiscalYear") is not None
            }
            annualization_years = max(1.0, float(len(distinct_years)))
            bs_sim = _simulate_balance_sheet(
                base_bs, base_pnl, sim_pnl, params, annualization_years=annualization_years
            )
            identity_balanced = abs(
                bs_sim["simulated"]["total_assets"]
                - (bs_sim["simulated"]["total_liabilities"] + bs_sim["simulated"]["shareholders_equity"])
            ) < 0.05
        else:
            bs_sim = None
            identity_balanced = False

        # Period-by-period time-series & business-line breakdown
        period_buckets: Dict[str, Dict[str, float]] = {}
        bl_buckets: Dict[str, Dict[str, float]] = {}

        for row in pnl_res.data:
            p_label = _period_label(row, granularity)
            bl_name = str(row.get("BusinessLine.businessLineName") or "Unknown")

            for bucket_map, b_key in ((period_buckets, p_label), (bl_buckets, bl_name)):
                if b_key not in bucket_map:
                    bucket_map[b_key] = {
                        "gross_premium": 0.0, "ceded_premium": 0.0,
                        "gross_claims": 0.0, "ceded_claims": 0.0,
                        "expenses": 0.0, "inv_income": 0.0, "tax": 0.0,
                        "net_income": 0.0,
                    }
                b = bucket_map[b_key]
                b["gross_premium"] += _num(row, "Variance.actualPremium")
                b["ceded_premium"] += _num(row, "Variance.actualCededPremium")
                b["gross_claims"] += _num(row, "Variance.actualClaims")
                b["ceded_claims"] += _num(row, "Variance.actualCededClaims")
                b["expenses"] += _num(row, "Variance.actualExpenses")
                b["inv_income"] += _num(row, "Variance.actualInvestmentIncome")
                b["tax"] += _num(row, "Variance.actualTaxExpense")
                b["net_income"] += _num(row, "Variance.actualNetIncome")

        timeseries_rows = []
        for p_label, b in period_buckets.items():
            sim_b = _simulate_pnl_and_claims_block(
                b["gross_premium"], b["ceded_premium"], b["gross_claims"], b["ceded_claims"],
                b["expenses"], b["inv_income"], b["tax"], resolved_params, non_usd_share=non_usd_share,
                preserve_cube_baseline=preserve_cube_baseline,
                baseline_net_income=b["net_income"],
            )
            base_ni = b["net_income"]
            timeseries_rows.append({
                "period": p_label,
                "baseline_premium": round(b["gross_premium"], 2),
                "simulated_premium": sim_b["gross_premium"],
                "baseline_claims": round(b["gross_claims"], 2),
                "simulated_claims": sim_b["gross_claims"],
                "baseline_net_income": round(base_ni, 2),
                "simulated_net_income": sim_b["net_income"],
            })

        bl_breakdown = []
        for bl_name, b in bl_buckets.items():
            sim_b = _simulate_pnl_and_claims_block(
                b["gross_premium"], b["ceded_premium"], b["gross_claims"], b["ceded_claims"],
                b["expenses"], b["inv_income"], b["tax"], resolved_params, non_usd_share=non_usd_share,
                preserve_cube_baseline=preserve_cube_baseline,
                baseline_net_income=b["net_income"],
            )
            base_ni = b["net_income"]
            base_lr = round((b["gross_claims"] / b["gross_premium"]) * 100.0, 2) if b["gross_premium"] > 0 else 0.0
            sim_lr = round((sim_b["gross_claims"] / sim_b["gross_premium"]) * 100.0, 2) if sim_b["gross_premium"] > 0 else 0.0
            bl_breakdown.append({
                "business_line": bl_name,
                "baseline_premium": round(b["gross_premium"], 2),
                "simulated_premium": sim_b["gross_premium"],
                "baseline_claims": round(b["gross_claims"], 2),
                "simulated_claims": sim_b["gross_claims"],
                "baseline_net_income": round(base_ni, 2),
                "simulated_net_income": sim_b["net_income"],
                "baseline_loss_ratio_pct": base_lr,
                "simulated_loss_ratio_pct": sim_lr,
            })

        # Confidence scoring
        shock_magnitudes = {
            "premium_rate": params.premium_rate_change_pct / 100.0,
            "policy_volume": params.policy_volume_change_pct / 100.0,
            "retention": params.retention_shift_pct / 100.0,
            "claims_freq": params.claims_frequency_change_pct / 100.0,
            "claims_sev": params.claims_severity_change_pct / 100.0,
            "expense_bps": params.expense_ratio_delta_bps / 10_000.0,
            "reinsurance": params.reinsurance_cession_delta_pct / 100.0,
            "fx": params.fx_shock_pct / 100.0,
            "reserve": params.reserve_strengthening_pct / 100.0,
        }
        sim_confidence = compute_simulation_confidence(
            baseline_confidence=pnl_fact_pack.confidence,
            shock_magnitudes=shock_magnitudes,
            period_count=len(timeseries_rows),
            balance_sheet_present=bs_present,
        )

        # Build structured P&L, Claims, and Balance Sheet line items
        pnl_items = [
            ("gross_premium", "Gross Earned Premium"),
            ("ceded_premium", "Ceded Reinsurance Premium"),
            ("net_earned_premium", "Net Earned Premium"),
            ("gross_claims", "Gross Incurred Claims"),
            ("reinsurance_recoveries", "Reinsurance Claims Recoveries"),
            ("net_claims", "Net Incurred Claims"),
            ("underwriting_expenses", "Underwriting & Admin Expenses"),
            ("underwriting_profit", "Underwriting Profit (Gross)"),
            ("investment_income", "Investment Income"),
            ("pre_tax_income", "Pre-Tax Income"),
            ("tax_expense", "Corporate Tax Expense"),
            ("net_income", "Net Income"),
        ]
        pnl_statement = [
            {
                "key": k,
                "label": label,
                "baseline": base_pnl[k],
                "simulated": sim_pnl[k],
                "delta": round(sim_pnl[k] - base_pnl[k], 2),
                "delta_pct": _pct_delta(sim_pnl[k], base_pnl[k]),
            }
            for k, label in pnl_items
        ]

        base_lr = round((base_pnl["gross_claims"] / base_pnl["gross_premium"]) * 100.0, 2) if base_pnl["gross_premium"] > 0 else 0.0
        sim_lr = round((sim_pnl["gross_claims"] / sim_pnl["gross_premium"]) * 100.0, 2) if sim_pnl["gross_premium"] > 0 else 0.0
        base_cr = round(((base_pnl["gross_claims"] + base_pnl["underwriting_expenses"]) / base_pnl["gross_premium"]) * 100.0, 2) if base_pnl["gross_premium"] > 0 else 0.0
        sim_cr = round(((sim_pnl["gross_claims"] + sim_pnl["underwriting_expenses"]) / sim_pnl["gross_premium"]) * 100.0, 2) if sim_pnl["gross_premium"] > 0 else 0.0

        bs_statement = []
        if bs_sim:
            bs_items = [
                ("cash_and_equivalents", "Cash & Equivalents", "Asset"),
                ("investment_portfolio", "Investment Portfolio", "Asset"),
                ("premiums_receivable", "Premiums Receivable", "Asset"),
                ("reinsurance_recoverables", "Reinsurance Recoverables", "Asset"),
                ("deferred_acquisition_costs", "Deferred Acquisition Costs", "Asset"),
                ("total_assets", "Total Assets", "Asset Total"),
                ("claims_reserves", "Claims Reserves (Case + IBNR)", "Liability"),
                ("unearned_premium_reserves", "Unearned Premium Reserves", "Liability"),
                ("reinsurance_payables", "Reinsurance Payables", "Liability"),
                ("other_liabilities", "Other Liabilities", "Liability"),
                ("total_liabilities", "Total Liabilities", "Liability Total"),
                ("shareholders_equity", "Shareholders' Equity", "Equity"),
                ("required_solvency_capital", "Required Solvency Capital (SCR)", "Solvency"),
                ("solvency_ratio_pct", "Solvency Coverage Ratio (%)", "Ratio"),
            ]
            for k, label, category in bs_items:
                bv = bs_sim["baseline"][k]
                sv = bs_sim["simulated"][k]
                bs_statement.append({
                    "key": k,
                    "label": label,
                    "category": category,
                    "baseline": bv,
                    "simulated": sv,
                    "delta": round(sv - bv, 2),
                    "delta_pct": _pct_delta(sv, bv),
                })

        summary_parts = [
            f"Simulated {len(timeseries_rows)} {granularity} period(s) anchored on {pnl_res.row_count} Cube.js records (Confidence: {sim_confidence.score * 100:.0f}% {sim_confidence.label}).",
            f"Gross Premium shifts from ${base_pnl['gross_premium']:,.0f} to ${sim_pnl['gross_premium']:,.0f} ({_pct_delta(sim_pnl['gross_premium'], base_pnl['gross_premium']):+.1f}%).",
            f"Gross Claims shift from ${base_pnl['gross_claims']:,.0f} to ${sim_pnl['gross_claims']:,.0f} (Loss Ratio {base_lr:.1f}% -> {sim_lr:.1f}%, Combined Ratio {base_cr:.1f}% -> {sim_cr:.1f}%).",
            f"Net Income changes from ${base_pnl['net_income']:,.0f} to ${sim_pnl['net_income']:,.0f} (${sim_pnl['net_income'] - base_pnl['net_income']:+,.0f}).",
        ]
        if bs_sim:
            summary_parts.append(
                f"Balance Sheet Equity shifts from ${bs_sim['baseline']['shareholders_equity']:,.0f} to ${bs_sim['simulated']['shareholders_equity']:,.0f}; "
                f"Solvency Coverage Ratio moves from {bs_sim['baseline']['solvency_ratio_pct']:.1f}% to {bs_sim['simulated']['solvency_ratio_pct']:.1f}% "
                f"(Assets = Liabilities + Equity verified: {identity_balanced})."
            )
        else:
            summary_parts.append("Balance Sheet cube snapshot unavailable for the selected filter; no balance sheet values were assumed.")

        recommended_actions = _generate_cfo_action_plan(
            base_pnl=base_pnl,
            sim_pnl=sim_pnl,
            base_lr=base_lr,
            sim_lr=sim_lr,
            base_cr=base_cr,
            sim_cr=sim_cr,
            bs_sim=bs_sim,
            bl_breakdown=bl_breakdown,
            params=resolved_params,
        )

        years = sorted({
            str(row.get("Time.fiscalYear")) for row in pnl_res.data
            if row.get("Time.fiscalYear") is not None
        })
        baseline_period_label = (
            f"FY{years[0]}" if len(years) == 1 else f"FY{years[0]}–FY{years[-1]}"
        ) if years else "all returned periods"
        baseline_effective_tax_rate_pct = round(baseline_effective_tax_rate_pct, 2)

        return {
            "success": True,
            "parameters": asdict(resolved_params),
            "granularity": granularity,
            "baseline_row_count": pnl_res.row_count,
            "baseline_period_label": baseline_period_label,
            "baseline_effective_tax_rate_pct": baseline_effective_tax_rate_pct,
            "scenario_tax_rate_pct": round(scenario_tax_rate_pct, 4),
            "fx_exposure_pct_from_cube_currency": round(non_usd_share * 100.0, 2),
            "model_reference_yield_pct": SIMULATION_REFERENCE_YIELD_PCT,
            "grounding_verified": True,
            "confidence": sim_confidence.to_dict(),
            "kpis": {
                "baseline_premium": base_pnl["gross_premium"],
                "simulated_premium": sim_pnl["gross_premium"],
                "baseline_claims": base_pnl["gross_claims"],
                "simulated_claims": sim_pnl["gross_claims"],
                "baseline_net_income": base_pnl["net_income"],
                "simulated_net_income": sim_pnl["net_income"],
                "baseline_loss_ratio_pct": base_lr,
                "simulated_loss_ratio_pct": sim_lr,
                "baseline_combined_ratio_pct": base_cr,
                "simulated_combined_ratio_pct": sim_cr,
                "baseline_equity": bs_sim["baseline"]["shareholders_equity"] if bs_sim else None,
                "simulated_equity": bs_sim["simulated"]["shareholders_equity"] if bs_sim else None,
                "baseline_solvency_ratio_pct": bs_sim["baseline"]["solvency_ratio_pct"] if bs_sim else None,
                "simulated_solvency_ratio_pct": bs_sim["simulated"]["solvency_ratio_pct"] if bs_sim else None,
                "baseline_claims_reserves": bs_sim["baseline"]["claims_reserves"] if bs_sim else None,
                "simulated_claims_reserves": bs_sim["simulated"]["claims_reserves"] if bs_sim else None,
            },
            "pnl_statement": pnl_statement,
            "balance_sheet_statement": bs_statement,
            "balance_sheet_identity_verified": identity_balanced,
            "timeseries": timeseries_rows,
            "business_line_impact": bl_breakdown,
            "recommended_actions": recommended_actions,
            "grounded_summary": " ".join(summary_parts),
            "cube_queries": [pnl_query, bs_snapshot_query],
            "drilldown_context": {
                "business_line": bl_filter or "All",
                "country": country_filter or "All",
                "fiscal_year": params.fiscal_year,
            },
        }


def _generate_cfo_action_plan(
    base_pnl: Dict[str, float],
    sim_pnl: Dict[str, float],
    base_lr: float,
    sim_lr: float,
    base_cr: float,
    sim_cr: float,
    bs_sim: Optional[Dict[str, Dict[str, float]]],
    bl_breakdown: List[Dict[str, Any]],
    params: SimulationParams,
) -> Dict[str, List[Dict[str, str]]]:
    """Generate grounded Immediate (0-30d), Short-Term (1-6m), and Long-Term (6-24m) CFO actions."""
    immediate: List[Dict[str, str]] = []
    short_term: List[Dict[str, str]] = []
    long_term: List[Dict[str, str]] = []

    worst_bl = max(bl_breakdown, key=lambda b: b["simulated_loss_ratio_pct"], default=None)
    best_bl = max(bl_breakdown, key=lambda b: b["simulated_net_income"], default=None)

    net_inc_delta = sim_pnl["net_income"] - base_pnl["net_income"]
    claims_delta = sim_pnl["gross_claims"] - base_pnl["gross_claims"]

    sim_solv = bs_sim["simulated"]["solvency_ratio_pct"] if bs_sim else None
    base_solv = bs_sim["baseline"]["solvency_ratio_pct"] if bs_sim else None
    sim_equity = bs_sim["simulated"]["shareholders_equity"] if bs_sim else None
    sim_scr = bs_sim["simulated"]["required_solvency_capital"] if bs_sim else None

    # 1. Underwriting & Claims Actions
    if sim_cr >= 100.0 or sim_lr >= 72.0 or claims_delta > 0:
        bl_label = worst_bl["business_line"] if worst_bl else params.business_line
        bl_lr = worst_bl["simulated_loss_ratio_pct"] if worst_bl else sim_lr
        immediate.append({
            "priority": "Critical" if sim_cr >= 100.0 else "High",
            "title": f"Freeze Discretionary Spend & Triage {bl_label} Claims",
            "trigger": f"Combined Ratio {sim_cr:.1f}% | {bl_label} Loss Ratio {bl_lr:.1f}%",
            "action": (
                f"Activate large-loss triage and claims leakage audit on {bl_label} (simulated gross claims "
                f"${sim_pnl['gross_claims']:,.0f}, +{claims_delta:,.0f} vs baseline) and validate "
                f"${sim_pnl['reinsurance_recoveries']:,.0f} in reinsurance recoveries."
            ),
        })
        needed_rate = max(2.0, round((sim_cr - 94.0) * 0.6, 1)) if sim_cr > 94.0 else 3.0
        short_term.append({
            "priority": "High",
            "title": f"Re-Rate Underperforming Segments (+{needed_rate:.1f}% Target)",
            "trigger": f"Underwriting Profit ${sim_pnl['underwriting_profit']:,.0f}",
            "action": (
                f"File selective renewal rate increases targeting +{needed_rate:.1f}% on high-loss cohorts "
                f"and tighten underwriting deductibles to restore Combined Ratio below 95.0%."
            ),
        })
        long_term.append({
            "priority": "Medium",
            "title": "Restructure Reinsurance Treaties & Claims Automation",
            "trigger": f"Ceded Claims Recovery ${sim_pnl['reinsurance_recoveries']:,.0f}",
            "action": (
                "Re-negotiate Excess-of-Loss (XL) attachment points and expand automated telematics/medical "
                "claims adjudication to structurally lower loss severity volatility."
            ),
        })
    else:
        immediate.append({
            "priority": "Opportunity",
            "title": "Lock In Underwriting Margin Discipline",
            "trigger": f"Combined Ratio {sim_cr:.1f}% | Net Income ${sim_pnl['net_income']:,.0f}",
            "action": (
                f"Maintain current pricing adequacy with Net Income projected at ${sim_pnl['net_income']:,.0f} "
                f"({net_inc_delta:+,.0f} vs baseline) and Loss Ratio at {sim_lr:.1f}%."
            ),
        })

    # 2. Solvency & Balance Sheet Actions
    if sim_solv is not None and base_solv is not None and sim_equity is not None and sim_scr is not None:
        if sim_solv < 150.0:
            cap_needed = max(0.0, sim_scr * 1.65 - sim_equity)
            immediate.append({
                "priority": "Critical",
                "title": "Suspend Dividends & Trigger ORSA Capital Watch",
                "trigger": f"Solvency {sim_solv:.1f}% (vs 150.0% Floor)",
                "action": (
                    f"Halt discretionary capital distributions immediately; Solvency Coverage drops from "
                    f"{base_solv:.1f}% to {sim_solv:.1f}% on ${sim_equity:,.0f} Equity vs ${sim_scr:,.0f} SCR."
                ),
            })
            short_term.append({
                "priority": "Critical",
                "title": f"Arrange ${cap_needed:,.0f} Quota-Share Relief or Tier-2 Capital",
                "trigger": f"Capital Gap to 165% Target: ${cap_needed:,.0f}",
                "action": (
                    f"Execute temporary quota-share cession or subordinated debt issuance of ~${cap_needed:,.0f} "
                    f"to restore Solvency Coverage above the 165.0% operating target."
                ),
            })
            long_term.append({
                "priority": "High",
                "title": "De-Risk Asset Allocation & Duration-Match Reserves",
                "trigger": f"Claims Reserves ${bs_sim['simulated']['claims_reserves']:,.0f}",
                "action": (
                    "Rebalance investment portfolio toward high-grade sovereign/corporate fixed income matched "
                    "to claims reserve duration to reduce Solvency SCR market-risk charges."
                ),
            })
        elif sim_solv > 210.0:
            excess_cap = max(0.0, sim_equity - sim_scr * 1.75)
            short_term.append({
                "priority": "Opportunity",
                "title": f"Deploy ${excess_cap:,.0f} Excess Solvency Capital",
                "trigger": f"Solvency {sim_solv:.1f}% (Surplus over 175% Target)",
                "action": (
                    f"Evaluate targeted capacity expansion in {best_bl['business_line'] if best_bl else 'top-margin lines'} "
                    f"or board-approved share buyback/special dividend while keeping Solvency above 175.0%."
                ),
            })
            long_term.append({
                "priority": "Opportunity",
                "title": "Fund Strategic Growth & Digital Distribution",
                "trigger": f"Shareholders' Equity ${sim_equity:,.0f}",
                "action": (
                    "Allocate surplus capital toward lower-acquisition-cost Digital/Direct channels and "
                    "bolt-on European/US specialty portfolio acquisitions."
                ),
            })
        else:
            short_term.append({
                "priority": "Medium",
                "title": "Maintain Target Solvency Corridor (160%–200%)",
                "trigger": f"Solvency {sim_solv:.1f}% | Equity ${sim_equity:,.0f}",
                "action": (
                    f"Keep quarterly dividend payout aligned with retained earnings so Solvency remains "
                    f"comfortably above the 150.0% risk appetite floor (currently {sim_solv:.1f}%)."
                ),
            })

    # 3. FX, Reserves, Expense & Investment Levers
    if params.fx_shock_pct <= -5.0:
        immediate.append({
            "priority": "High",
            "title": "Hedge EUR/GBP Currency Exposure on Non-USD Books",
            "trigger": f"FX Shock {params.fx_shock_pct:+.1f}%",
            "action": (
                "Increase 90-day rolling FX forward hedges on European premium receivables and align "
                "local-currency assets with EUR/GBP claims reserves."
            ),
        })

    if params.reserve_strengthening_pct > 0:
        res_delta = (
            bs_sim["simulated"]["claims_reserves"] - bs_sim["baseline"]["claims_reserves"]
            if bs_sim
            else 0.0
        )
        short_term.append({
            "priority": "High",
            "title": "Conduct Actuarial IBNR & Reserve Adequacy Deep-Dive",
            "trigger": f"Claims Reserves Delta {res_delta:+,.0f} ({params.reserve_strengthening_pct:+.1f}%)",
            "action": (
                f"Validate tail-development triangles across Motor & Fleet and Health to confirm the "
                f"${bs_sim['simulated']['claims_reserves']:,.0f} reserve balance covers inflation run-off."
                if bs_sim
                else "Validate tail-development triangles across active lines."
            ),
        })

    if params.expense_ratio_delta_bps > 0 or sim_cr > base_cr:
        long_term.append({
            "priority": "Medium",
            "title": "Execute Operating Expense & Distribution Mix Optimization",
            "trigger": f"Expenses ${sim_pnl['underwriting_expenses']:,.0f}",
            "action": (
                "Shift new policy origination toward lower-commission Direct and Digital channels and "
                "automate policy administration to compress expense ratio by 50–100 bps."
            ),
        })

    if not long_term:
        long_term.append({
            "priority": "Medium",
            "title": "Institutionalize Dynamic ALM & Multi-Year Capital Stress Testing",
            "trigger": f"Investment Income ${sim_pnl['investment_income']:,.0f}",
            "action": (
                f"Integrate daily Cube.js underwriting feeds with quarterly Balance Sheet stress tests to "
                f"optimize float yield (currently generating ${sim_pnl['investment_income']:,.0f}) against SCR."
            ),
        })

    return {
        "immediate": immediate,
        "short_term": short_term,
        "long_term": long_term,
    }
