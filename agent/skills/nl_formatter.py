#!/usr/bin/env python3
"""
CFO Dashboard - Natural Language Point-to-Point Statement & Justification Formatter
Formats Cube.js query results into point-to-point, intent-aware CFO answers
with explicit Cube.js measure/formula justification per point.
"""

from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

from agent.tools.cubejs_client import REVENUE_COMPONENTS


def _resolve_key(row: Dict[str, Any], key: str) -> str:
    """Resolve an exact Cube.member key or any View-prefixed key sharing the same member suffix."""
    if key in row:
        return key
    suffix = key.split(".", 1)[1] if "." in key else key
    dot_suffix = f".{suffix}"
    for k in row.keys():
        if k == suffix or k.endswith(dot_suffix):
            return k
    return key


def _num(row: Dict[str, Any], key: str, default: float = 0.0) -> float:
    resolved = _resolve_key(row, key)
    val = row.get(resolved)
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _sum(data: List[Dict[str, Any]], key: str) -> float:
    return sum(_num(r, key) for r in data)


def _has_col(data: List[Dict[str, Any]], key: str) -> bool:
    for r in data:
        rk = _resolve_key(r, key)
        if rk in r and r[rk] is not None:
            return True
    return False


def _fmt_curr(v: float) -> str:
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.0f}"


def _fmt_delta_curr(delta: float, base: float) -> str:
    sign = "+" if delta >= 0 else "-"
    pct = (delta / abs(base) * 100.0) if abs(base) > 1e-6 else 0.0
    return f"{sign}${abs(delta):,.0f} ({pct:+.1f}%)"


def detect_question_intent(question: str, query: Dict[str, Any], data: List[Dict[str, Any]]) -> str:
    """Detect CFO question intent from both user text and executed Cube.js query structure."""
    q = (question or "").lower()
    measures = [str(m) for m in (query or {}).get("measures", [])]
    dims = [str(d) for d in (query or {}).get("dimensions", [])]
    if {"actual", "priorYear", *REVENUE_COMPONENTS}.issubset(m.rsplit(".", 1)[-1] for m in measures):
        return "revenue_yoy"
    if {"Budget.startingBudget", "Budget.netLoss", "Budget.newBusiness", "Budget.totalBudget"}.issubset(measures):
        return "budget_buildup"

    if any(m.startswith(("BalanceSheet.", "BalanceSheetSolvencyView.")) for m in measures) or any(
        kw in q for kw in ("balance sheet", "solvency", "equity", "asset", "liabilit", "reserve", "ibnr")
    ):
        if any(d.startswith("Time.") or d.endswith(".dateValue") or d.endswith(".fiscalYear") for d in dims):
            return "balance_sheet_trend"
        return "balance_sheet"

    if any("priceVariance" in m for m in measures) or "waterfall" in q or "bridge" in q:
        return "waterfall"

    if any("forecastAccuracy" in m for m in measures) or "accuracy" in q:
        return "forecast_accuracy"

    if any(d.endswith(".reinsurerName") for d in dims) or "reinsur" in q or "ceded" in q or "treaty" in q:
        return "reinsurance"

    if any(d.endswith(".policyNumber") for d in dims) or "policy" in q or "policies" in q:
        return "policies"

    if any(d.endswith(".customerName") for d in dims) or "customer" in q or "client" in q:
        return "customers"

    if any(d.endswith(".countryName") for d in dims) or any(kw in q for kw in ("geograph", "country", "region", "europe", "usa")):
        return "geography"

    if any(d.startswith("Time.") or d.endswith((".dateValue", ".yearMonth", ".fiscalPeriod", ".fiscalYearHalf")) for d in dims) or any(
        kw in q for kw in ("trend", "daily", "monthly", "quarterly", "half", "yearly", "over time")
    ):
        return "trend"

    if any(kw in q for kw in ("claim", "loss ratio", "combined ratio")):
        return "claims"

    if any(kw in q for kw in ("p&l", "pnl", "profit and loss", "net income", "profit", "investment income", "tax")):
        return "pnl"

    return "comparison"


def _row_label(row: Dict[str, Any]) -> str:
    for suffix in (
        "customerName",
        "policyNumber",
        "reinsurerName",
        "companyName",
        "buName",
        "entityName",
        "amName",
        "officeName",
        "segmentName",
        "specialtyName",
        "revenueTypeName",
        "businessTypeName",
        "adjustmentName",
        "settledName",
        "lossReasonName",
        "periodName",
        "periodCode",
        "versionCode",
        "batchType",
        "countryName",
        "region",
        "productName",
        "channelName",
        "businessLineName",
    ):
        val = row.get(suffix)
        if val:
            return str(val)
        dot_suffix = f".{suffix}"
        for k, v in row.items():
            if k.endswith(dot_suffix) and v:
                return str(v)
    return "Portfolio"


def _period_label(row: Dict[str, Any]) -> str:
    for suffix, is_date, is_fy in (
        ("dateValue", True, False),
        ("yearMonth", False, False),
        ("fiscalPeriod", False, False),
        ("fiscalYearHalf", False, False),
        ("fiscalYear", False, True),
    ):
        rk = _resolve_key(row, suffix)
        val = row.get(rk)
        if val is not None and val != "":
            if is_date:
                return str(val)[:10]
            if is_fy:
                return f"FY{val}"
            return str(val)
    return "Period"


def _add_point(
    points: List[Dict[str, str]],
    topic: str,
    statement: str,
    basis: str,
    value: str,
) -> None:
    points.append({
        "topic": topic,
        "statement": statement,
        "basis": basis,
        "value": value,
    })


def _points_balance_sheet(question: str, data: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    n = len(data)
    assets = _sum(data, "BalanceSheet.totalAssets")
    liab = _sum(data, "BalanceSheet.totalLiabilities")
    equity = _sum(data, "BalanceSheet.shareholdersEquity")
    bud_eq = _sum(data, "BalanceSheet.budgetEquity")
    fcst_eq = _sum(data, "BalanceSheet.forecastEquity")
    reserves = _sum(data, "BalanceSheet.claimsReserves")
    bud_res = _sum(data, "BalanceSheet.budgetClaimsReserves")
    upr = _sum(data, "BalanceSheet.unearnedPremiumReserves")
    scr = _sum(data, "BalanceSheet.requiredSolvencyCapital")
    solv_pct = (equity / scr * 100.0) if scr > 0 else 0.0

    pts: List[Dict[str, str]] = []
    _add_point(
        pts,
        "Balance Sheet Identity (Assets, Liabilities & Equity)",
        f"Total Assets are {_fmt_curr(assets)} against Total Liabilities of {_fmt_curr(liab)}, leaving Shareholders' Equity of {_fmt_curr(equity)}.",
        f"SUM(BalanceSheet.totalAssets) - SUM(BalanceSheet.totalLiabilities) across {n} latest snapshot row(s) [A = L + E balanced].",
        _fmt_curr(equity),
    )
    if bud_eq or fcst_eq:
        _add_point(
            pts,
            "Equity Comparison vs Budget & Forecast",
            f"Shareholders' Equity of {_fmt_curr(equity)} is {_fmt_delta_curr(equity - bud_eq, bud_eq)} vs Budget ({_fmt_curr(bud_eq)}) "
            f"and {_fmt_delta_curr(equity - fcst_eq, fcst_eq)} vs Forecast ({_fmt_curr(fcst_eq)}).",
            f"BalanceSheet.shareholdersEquity vs BalanceSheet.budgetEquity & BalanceSheet.forecastEquity ({n} rows).",
            _fmt_delta_curr(equity - bud_eq, bud_eq),
        )
    _add_point(
        pts,
        "Insurance Claims & Premium Reserves",
        f"Claims Reserves (Case + IBNR) stand at {_fmt_curr(reserves)}"
        + (f" ({_fmt_delta_curr(reserves - bud_res, bud_res)} vs Budget {_fmt_curr(bud_res)})" if bud_res else "")
        + f", alongside Unearned Premium Reserves of {_fmt_curr(upr)}.",
        f"SUM(BalanceSheet.claimsReserves), SUM(BalanceSheet.budgetClaimsReserves), SUM(BalanceSheet.unearnedPremiumReserves) ({n} rows).",
        _fmt_curr(reserves),
    )
    _add_point(
        pts,
        "Solvency Coverage Ratio",
        f"Solvency Coverage Ratio is {solv_pct:.1f}% ({_fmt_curr(equity)} Shareholders' Equity / {_fmt_curr(scr)} Required Solvency Capital).",
        "Formula: SUM(BalanceSheet.shareholdersEquity) / SUM(BalanceSheet.requiredSolvencyCapital) * 100.",
        f"{solv_pct:.1f}%",
    )
    if len(data) > 1:
        seg_parts = []
        for r in data[:5]:
            bl = _row_label(r)
            beq = _num(r, "BalanceSheet.shareholdersEquity")
            bscr = _num(r, "BalanceSheet.requiredSolvencyCapital")
            bsolv = (beq / bscr * 100.0) if bscr > 0 else 0.0
            seg_parts.append(f"{bl}: Equity {_fmt_curr(beq)} (Solvency {bsolv:.1f}%)")
        _add_point(
            pts,
            "Business Line Solvency Breakdown",
            "; ".join(seg_parts) + ".",
            "Grouped by BusinessLine.businessLineName on BalanceSheet.isLatestSnapshot = true.",
            f"{len(data)} lines",
        )
    return pts


def _points_claims(data: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    n = len(data)
    prem = _sum(data, "Variance.actualPremium")
    claims = _sum(data, "Variance.actualClaims")
    bud_claims = _sum(data, "Variance.budgetClaims")
    fcst_claims = _sum(data, "Variance.forecastClaims")
    ceded_claims = _sum(data, "Variance.actualCededClaims")
    net_claims = _sum(data, "Variance.actualNetClaims") if _has_col(data, "Variance.actualNetClaims") else (claims - ceded_claims)
    exp = _sum(data, "Variance.actualExpenses")
    lr = (claims / prem * 100.0) if prem > 0 else 0.0
    bud_prem = _sum(data, "Variance.budgetPremium")
    bud_lr = (bud_claims / bud_prem * 100.0) if bud_prem > 0 else 0.0
    cr = ((claims + exp) / prem * 100.0) if prem > 0 else 0.0

    pts: List[Dict[str, str]] = []
    _add_point(
        pts,
        "Gross Incurred Claims & Loss Ratio",
        f"Gross Incurred Claims reached {_fmt_curr(claims)} on {_fmt_curr(prem)} Actual Premium — a Gross Loss Ratio of {lr:.1f}% (vs Budget {bud_lr:.1f}%) and Combined Ratio of {cr:.1f}%.",
        f"Variance.actualClaims / Variance.actualPremium = {lr:.1f}%; (actualClaims + actualExpenses) / actualPremium = {cr:.1f}% ({n} row(s)).",
        f"{lr:.1f}% LR",
    )
    if bud_claims:
        _add_point(
            pts,
            "Claims Variance vs Budget & Forecast",
            f"Gross Claims are {_fmt_delta_curr(claims - bud_claims, bud_claims)} vs Budget ({_fmt_curr(bud_claims)})"
            + (f" and {_fmt_delta_curr(claims - fcst_claims, fcst_claims)} vs Forecast ({_fmt_curr(fcst_claims)})." if fcst_claims else "."),
            "SUM(Variance.actualClaims) compared directly against SUM(Variance.budgetClaims) and SUM(Variance.forecastClaims).",
            _fmt_delta_curr(claims - bud_claims, bud_claims),
        )
    if _has_col(data, "Variance.actualCededClaims"):
        _add_point(
            pts,
            "Reinsurance Recoveries & Net Claims",
            f"Reinsurance Recoveries of {_fmt_curr(ceded_claims)} reduced Gross Claims to {_fmt_curr(net_claims)} in Net Incurred Claims.",
            "Formula: Variance.actualClaims - Variance.actualCededClaims = Variance.actualNetClaims.",
            _fmt_curr(net_claims),
        )
    if len(data) > 1:
        seg_parts = []
        for r in data[:5]:
            lbl = _row_label(r)
            rp = _num(r, "Variance.actualPremium")
            rc = _num(r, "Variance.actualClaims")
            rlr = (rc / rp * 100.0) if rp > 0 else 0.0
            seg_parts.append(f"{lbl}: {_fmt_curr(rc)} ({rlr:.1f}% LR)")
        _add_point(
            pts,
            "Claims by Business Line",
            "; ".join(seg_parts) + ".",
            "Grouped by BusinessLine.businessLineName on Variance cube.",
            f"{n} segments",
        )
    return pts


def _points_pnl(data: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    n = len(data)
    gp = _sum(data, "Variance.actualPremium")
    cp = _sum(data, "Variance.actualCededPremium")
    np_ = _sum(data, "Variance.actualNetPremium") if _has_col(data, "Variance.actualNetPremium") else (gp - cp)
    gc = _sum(data, "Variance.actualClaims")
    cc = _sum(data, "Variance.actualCededClaims")
    nc = _sum(data, "Variance.actualNetClaims") if _has_col(data, "Variance.actualNetClaims") else (gc - cc)
    exp = _sum(data, "Variance.actualExpenses")
    uw = _sum(data, "Variance.actualProfit")
    inv = _sum(data, "Variance.actualInvestmentIncome")
    tax = _sum(data, "Variance.actualTaxExpense")
    has_net_income = _has_col(data, "Variance.actualNetIncome")
    ni = _sum(data, "Variance.actualNetIncome") if has_net_income else None
    bud_uw = _sum(data, "Variance.budgetProfit")
    bud_ni = _sum(data, "Variance.budgetNetIncome")
    fcst_ni = _sum(data, "Variance.forecastNetIncome")

    pts: List[Dict[str, str]] = []
    _add_point(
        pts,
        "Earned Revenue (Gross to Net Premium)",
        f"Gross Earned Premium of {_fmt_curr(gp)} minus Ceded Premium of {_fmt_curr(cp)} yields Net Earned Premium of {_fmt_curr(np_)}.",
        f"SUM(Variance.actualPremium) - SUM(Variance.actualCededPremium) across {n} row(s).",
        _fmt_curr(np_),
    )
    _add_point(
        pts,
        "Underwriting Profit (Gross & Net)",
        f"Net Incurred Claims of {_fmt_curr(nc)} and Expenses of {_fmt_curr(exp)} produce Gross Underwriting Profit of {_fmt_curr(uw)}"
        + (f" ({_fmt_delta_curr(uw - bud_uw, bud_uw)} vs Budget {_fmt_curr(bud_uw)})." if bud_uw else "."),
        "Variance.actualProfit = actualPremium - actualClaims - actualExpenses; Net = actualNetPremium - actualNetClaims - actualExpenses.",
        _fmt_curr(uw),
    )
    _add_point(
        pts,
        "Non-Underwriting Items & Bottom-Line Net Income",
        (
            f"Adding Investment Income of {_fmt_curr(inv)} and subtracting Corporate Tax of {_fmt_curr(tax)} "
            f"results in Cube Actual Net Income of {_fmt_curr(ni)}."
            if has_net_income else
            "Cube Actual Net Income was not returned, so the bottom-line amount is unavailable in this result."
        ),
        (
            "Cube member: Variance.actualNetIncome; defined as actualNetPremium - actualNetClaims - actualExpenses + actualInvestmentIncome - actualTaxExpense."
            if has_net_income else
            "Required Cube measure: Variance.actualNetIncome. No substitute measure was used."
        ),
        _fmt_curr(ni) if has_net_income else "Unavailable",
    )
    if has_net_income and (bud_ni or fcst_ni):
        _add_point(
            pts,
            "Net Income Comparison vs Budget & Forecast",
            f"Actual Net Income ({_fmt_curr(ni)}) is {_fmt_delta_curr(ni - bud_ni, bud_ni)} vs Budget ({_fmt_curr(bud_ni)}) "
            f"and {_fmt_delta_curr(ni - fcst_ni, fcst_ni)} vs Forecast ({_fmt_curr(fcst_ni)}).",
            "Variance.actualNetIncome vs Variance.budgetNetIncome & Variance.forecastNetIncome.",
            _fmt_delta_curr(ni - bud_ni, bud_ni),
        )
    return pts


def _points_trend(data: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    periods: Dict[str, Dict[str, float]] = {}
    for r in data:
        p = _period_label(r)
        if p not in periods:
            periods[p] = {"actual": 0.0, "budget": 0.0, "forecast": 0.0, "claims": 0.0, "ni": 0.0}
        periods[p]["actual"] += _num(r, "Variance.actualPremium")
        periods[p]["budget"] += _num(r, "Variance.budgetPremium")
        periods[p]["forecast"] += _num(r, "Variance.forecastPremium")
        periods[p]["claims"] += _num(r, "Variance.actualClaims")
        periods[p]["ni"] += _num(r, "Variance.actualNetIncome")

    p_items = list(periods.items())
    first_p, first_v = p_items[0]
    last_p, last_v = p_items[-1]
    peak_p, peak_v = max(p_items, key=lambda x: x[1]["actual"])
    low_p, low_v = min(p_items, key=lambda x: x[1]["actual"])
    tot_act = sum(v["actual"] for _, v in p_items)
    tot_bud = sum(v["budget"] for _, v in p_items)
    tot_fcst = sum(v["forecast"] for _, v in p_items)

    pts: List[Dict[str, str]] = []
    _add_point(
        pts,
        f"Period-Over-Period Trajectory ({first_p} → {last_p})",
        f"Actual Premium changed from {_fmt_curr(first_v['actual'])} in {first_p} to {_fmt_curr(last_v['actual'])} in {last_p} ({_fmt_delta_curr(last_v['actual'] - first_v['actual'], first_v['actual'])}).",
        f"Aggregated SUM(Variance.actualPremium) across {len(p_items)} period(s) ({len(data)} raw Cube.js rows).",
        _fmt_delta_curr(last_v["actual"] - first_v["actual"], first_v["actual"]),
    )
    _add_point(
        pts,
        "Cumulative Trend vs Budget & Forecast",
        f"Cumulative Actual Premium of {_fmt_curr(tot_act)} is {_fmt_delta_curr(tot_act - tot_bud, tot_bud)} vs Budget ({_fmt_curr(tot_bud)}) and {_fmt_delta_curr(tot_act - tot_fcst, tot_fcst)} vs Forecast ({_fmt_curr(tot_fcst)}).",
        "SUM across all returned periods for Variance.actualPremium, Variance.budgetPremium, Variance.forecastPremium.",
        _fmt_curr(tot_act),
    )
    _add_point(
        pts,
        "Peak & Trough Periods",
        f"Highest period was {peak_p} at {_fmt_curr(peak_v['actual'])}; lowest period was {low_p} at {_fmt_curr(low_v['actual'])}.",
        "MAX and MIN period sums across Variance.actualPremium.",
        f"{peak_p} ({_fmt_curr(peak_v['actual'])})",
    )
    return pts


def _points_reinsurance(data: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    gp = _sum(data, "Variance.actualPremium")
    cp = _sum(data, "Variance.actualCededPremium")
    gc = _sum(data, "Variance.actualClaims")
    cc = _sum(data, "Variance.actualCededClaims")
    cession_pct = (cp / gp * 100.0) if gp > 0 else 0.0
    rec_pct = (cc / gc * 100.0) if gc > 0 else 0.0

    pts: List[Dict[str, str]] = []
    _add_point(
        pts,
        "Portfolio Cession Rate",
        f"Out of {_fmt_curr(gp)} Gross Premium, {_fmt_curr(cp)} ({cession_pct:.1f}%) was ceded to reinsurers.",
        f"SUM(Variance.actualCededPremium) / SUM(Variance.actualPremium) across {len(data)} treaty group(s).",
        f"{cession_pct:.1f}%",
    )
    _add_point(
        pts,
        "Reinsurance Claims Recoveries",
        f"Reinsurers covered {_fmt_curr(cc)} ({rec_pct:.1f}%) of {_fmt_curr(gc)} Gross Incurred Claims.",
        "SUM(Variance.actualCededClaims) / SUM(Variance.actualClaims).",
        _fmt_curr(cc),
    )
    top_partners = [
        f"{r.get('Reinsurance.reinsurerName') or 'Retained'} ({r.get('Reinsurance.treatyType') or 'Direct'}): Ceded {_fmt_curr(_num(r, 'Variance.actualCededPremium'))}, Recovery {_fmt_curr(_num(r, 'Variance.actualCededClaims'))}"
        for r in data[:4]
    ]
    _add_point(
        pts,
        "Top Reinsurance Counterparties",
        "; ".join(top_partners) + ".",
        "Grouped by Reinsurance.reinsurerName & Reinsurance.treatyType ordered by actualCededPremium DESC.",
        f"{len(data)} treaties",
    )
    return pts


def _points_waterfall(data: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    if not (_has_col(data, "Variance.budgetPremium") or _has_col(data, "Variance.priceVariance")):
        return _points_comparison(data, "waterfall")

    bud = _sum(data, "Variance.budgetPremium")
    price = _sum(data, "Variance.priceVariance")
    vol = _sum(data, "Variance.volumeVariance")
    mix = _sum(data, "Variance.mixVariance")
    fx = _sum(data, "Variance.fxVariance")
    other = _sum(data, "Variance.otherVariance")
    act = _sum(data, "Variance.actualPremium")
    net_var = act - bud

    pts: List[Dict[str, str]] = []
    _add_point(
        pts,
        "Budget-to-Actual Premium Bridge",
        f"Starting from Budget Premium of {_fmt_curr(bud)}, Actual Premium reached {_fmt_curr(act)} (net variance {_fmt_delta_curr(net_var, bud)}).",
        f"SUM(Variance.budgetPremium) + SUM(5 bridge components) = SUM(Variance.actualPremium) across {len(data)} rows.",
        _fmt_delta_curr(net_var, bud),
    )
    _add_point(
        pts,
        "Exact Variance Bridge Decomposition",
        f"Price Variance: {_fmt_curr(price)} | Volume Variance: {_fmt_curr(vol)} | Mix Variance: {_fmt_curr(mix)} | FX Variance: {_fmt_curr(fx)} | Other: {_fmt_curr(other)}.",
        "Exact sum of Variance.priceVariance + volumeVariance + mixVariance + fxVariance + otherVariance.",
        _fmt_curr(price + vol + mix + fx + other),
    )
    return pts


def _points_revenue_yoy(data: List[Dict[str, Any]], query: Dict[str, Any]) -> List[Dict[str, str]]:
    def amount(row: Dict[str, Any], metric: str) -> Optional[Decimal]:
        try:
            value = Decimal(str(row.get(_resolve_key(row, metric))))
            return value if value.is_finite() else None
        except InvalidOperation:
            return None

    def total(metric: str) -> Optional[Decimal]:
        values = [amount(row, metric) for row in data]
        if None in values:
            return None
        return sum((value for value in values if value is not None), Decimal(0))

    def currency(value: Optional[Decimal]) -> str:
        if value is None:
            return "unavailable"
        return f"{'-' if value < 0 else ''}${abs(value):,.2f}"

    def yoy(actual: Optional[Decimal], prior: Optional[Decimal]) -> str:
        if actual is None or not prior:
            return "unavailable"
        return f"{((actual - prior) / prior) * 100:+.2f}%"

    fiscal_year = next((
        filters["values"][0] for filters in query.get("filters", [])
        if filters.get("member") == "Time.fiscalYear" and filters.get("operator") == "equals"
        and len(filters.get("values") or []) == 1
    ), None)
    points: List[Dict[str, str]] = []
    current, prior = total("actual"), total("priorYear")
    _add_point(
        points, f"Returned-company YoY{f' (FY{fiscal_year})' if fiscal_year else ''}",
        f"Actual revenue {currency(current)}, Cube prior-year baseline {currency(prior)}, YoY change {yoy(current, prior)}.",
        "Growth = (sum of actual revenue − sum of prior-year baseline) ÷ sum of prior-year baseline. "
        "The percentage is unavailable when the baseline is zero or missing.",
        yoy(current, prior),
    )
    _add_point(
        points, "13 revenue component totals",
        "; ".join(f"{label} {currency(total(metric))}" for metric, label in REVENUE_COMPONENTS.items()) + ".",
        "Each component is summed independently across the returned company rows. Company-level components appear in the result table.",
        f"{len(REVENUE_COMPONENTS)} components",
    )
    for row in data[:5]:
        actual, previous = amount(row, "actual"), amount(row, "priorYear")
        _add_point(
            points, _row_label(row),
            f"Actual {currency(actual)}, prior year {currency(previous)}, YoY change {yoy(actual, previous)}.",
            "Calculated from this company's actual revenue and Cube prior-year baseline.",
            yoy(actual, previous),
        )
    return points


def _points_budget_buildup(data: List[Dict[str, Any]], query: Dict[str, Any]) -> List[Dict[str, str]]:
    def budget_amount(metric: str, rows: List[Dict[str, Any]] = data) -> str:
        member = f"Budget.{metric}"
        return _fmt_curr(_sum(rows, member)) if _has_col(rows, member) else "unavailable"

    points: List[Dict[str, str]] = []
    fiscal_year = next((
        clause["values"][0] for clause in query.get("filters", [])
        if clause.get("member") == "Time.fiscalYear" and clause.get("operator") == "equals"
        and len(clause.get("values") or []) == 1
    ), None)
    _add_point(
        points, f"Budget build-up (FY{fiscal_year})" if fiscal_year else "Budget build-up",
        f"Starting budget {budget_amount('startingBudget')}; net attrition loss {budget_amount('netLoss')}; "
        f"timing {budget_amount('timing')}, fluctuation {budget_amount('fluctuation')}, "
        f"and other adjustments {budget_amount('otherAdjustments')}; new business {budget_amount('newBusiness')}; "
        f"total portfolio {budget_amount('totalPortfolio')}; total budget {budget_amount('totalBudget')}.",
        "Each figure is the sum of its own Budget cube measure across the returned rows.",
        budget_amount("totalBudget"),
    )
    if "LossReason.lossReasonName" in query.get("dimensions", []):
        reasons = []
        for row in data:
            reason = row.get("LossReason.lossReasonName") or "Unspecified loss reason"
            category = row.get("LossReason.lossCategory")
            label = f"{reason} ({category})" if category else reason
            reasons.append(f"{label}: {budget_amount('netLoss', [row])}")
        _add_point(
            points, "Net attrition by loss reason", "; ".join(reasons) + ".",
            "Budget.netLoss is gross attrition loss less unit transfers, grouped by loss reason and category.",
            budget_amount("netLoss"),
        )
    return points


def _is_rate_metric(member: str) -> bool:
    return any(token in member.rsplit(".", 1)[-1].lower() for token in ("accuracy", "ratio", "rate", "pct", "percent", "margin"))


def _points_geography(data: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    regions: Dict[str, List[Dict[str, Any]]] = {}
    for row in data:
        region = row.get("Country.region") or row.get("Country.countryName") or "Unspecified geography"
        regions.setdefault(region, []).append(row)

    points: List[Dict[str, str]] = []
    for region, rows in regions.items():
        countries = {row.get("Country.countryName") for row in rows}
        label = "USA" if countries == {"United States of America"} else region
        actual = _sum(rows, "Variance.actualPremium")
        budget = _sum(rows, "Variance.budgetPremium")
        forecast = _sum(rows, "Variance.forecastPremium")
        _add_point(
            points, label,
            f"Actual premium {_fmt_curr(actual)}; budget {_fmt_curr(budget)} "
            f"(variance {_fmt_curr(actual - budget)}); forecast {_fmt_curr(forecast)} "
            f"(variance {_fmt_curr(actual - forecast)}).",
            "Premium figures are summed from the returned country rows. Variance is actual minus the comparison amount.",
            _fmt_curr(actual),
        )
    return points


def _points_comparison(data: List[Dict[str, Any]], intent: str) -> List[Dict[str, str]]:
    n = len(data)
    has_act = _has_col(data, "Variance.actualPremium")
    has_bud = _has_col(data, "Variance.budgetPremium")
    has_fcst = _has_col(data, "Variance.forecastPremium")
    has_bvar = _has_col(data, "Variance.budgetVarPremium")

    act = _sum(data, "Variance.actualPremium")
    bud = _sum(data, "Variance.budgetPremium")
    fcst = _sum(data, "Variance.forecastPremium")
    b_var = act - bud if (has_act and has_bud) else _sum(data, "Variance.budgetVarPremium")
    f_var = act - fcst
    claims = _sum(data, "Variance.actualClaims")
    ni = _sum(data, "Variance.actualNetIncome")

    pts: List[Dict[str, str]] = []
    if has_act or has_bud or has_fcst:
        _add_point(
            pts,
            "Actual vs Budget vs Forecast Comparison",
            f"Actual Premium of {_fmt_curr(act)} is {_fmt_delta_curr(b_var, bud)} vs Budget ({_fmt_curr(bud)})"
            + (f" and {_fmt_delta_curr(f_var, fcst)} vs Forecast ({_fmt_curr(fcst)})." if has_fcst and fcst else "."),
            f"SUM(actualPremium) vs SUM(budgetPremium) & SUM(forecastPremium) across {n} row(s).",
            _fmt_delta_curr(b_var, bud),
        )
    elif has_bvar:
        _add_point(
            pts,
            "Budget Variance Premium Summary",
            f"Total Budget Variance Premium across {n} row(s) is {_fmt_curr(b_var)}.",
            f"SUM(budgetVarPremium) across {n} returned Cube.js row(s).",
            _fmt_curr(b_var),
        )
    else:
        # Dynamic summary for custom queried numeric columns (exclude calendar/ID dimensions)
        _non_metric_suffixes = {
            "fiscalquarter", "fiscalyear", "fiscalperiod", "fiscalmonth",
            "fiscalyearhalf", "year", "month", "quarter", "day", "week", "id",
        }
        numeric_keys = [
            k for k, v in data[0].items()
            if k.split(".")[-1].lower() not in _non_metric_suffixes
            and (isinstance(v, (int, float)) or (isinstance(v, str) and v.replace(".", "", 1).lstrip("-").isdigit()))
        ]
        if numeric_keys:
            primary_k = numeric_keys[0]
            if _is_rate_metric(primary_k):
                _add_point(
                    pts, "Rate by segment", f"See {primary_k.rsplit('.', 1)[-1]} for each returned row.",
                    "A combined rate requires the underlying numerator and denominator.", f"{n} rows",
                )
            else:
                tot_val = _sum(data, primary_k)
                fmt_tot = f"{tot_val:,.0f}" if "count" in primary_k.lower() else _fmt_curr(tot_val)
                _add_point(
                    pts,
                    f"Queried Metric Summary ({primary_k.split('.')[-1]})",
                    f"Total {primary_k.split('.')[-1]} across {n} row(s) is {fmt_tot}.",
                    f"SUM({primary_k}) across {n} returned Cube.js row(s).",
                    fmt_tot,
                )

    if claims:
        lr = (claims / act * 100.0) if act > 0 else 0.0
        _add_point(
            pts,
            "Claims & Net Income Summary",
            f"Incurred Claims totaled {_fmt_curr(claims)} ({lr:.1f}% Loss Ratio)"
            + (f", yielding Net Income of {_fmt_curr(ni)}." if ni else "."),
            "SUM(actualClaims), Loss Ratio = actualClaims / actualPremium, SUM(actualNetIncome).",
            f"{lr:.1f}% LR",
        )
    if intent == "forecast_accuracy":
        acc = sum(_num(r, "Variance.forecastAccuracyPremium") for r in data) / max(1, n)
        _add_point(
            pts,
            "Forecast Accuracy",
            f"Mean Premium Forecast Accuracy across all {n} returned segment(s) is {acc:.1f}%.",
            "AVG(forecastAccuracyPremium) across returned rows.",
            f"{acc:.1f}%",
        )
    top_parts = []
    for r in data[:10 if intent == "customers" else 5]:
        lbl = _row_label(r)
        if has_act:
            ra = _num(r, "Variance.actualPremium")
            rb = _num(r, "Variance.budgetPremium")
            rbv = _num(r, "Variance.budgetVarPremium") if has_bvar else (ra - rb)
            top_parts.append(f"{lbl}: {_fmt_curr(ra)} ({_fmt_delta_curr(rbv, rb)} vs Budget)")
        elif has_bvar:
            rbv = _num(r, "Variance.budgetVarPremium")
            top_parts.append(f"{lbl}: {_fmt_curr(rbv)}")
        else:
            _non_metric_suffixes = {
                "fiscalquarter", "fiscalyear", "fiscalperiod", "fiscalmonth",
                "fiscalyearhalf", "year", "month", "quarter", "day", "week", "id",
            }
            num_items = []
            for k, v in r.items():
                if v is None:
                    continue
                leaf = k.split(".")[-1]
                if leaf.lower() in _non_metric_suffixes:
                    continue
                if isinstance(v, (int, float)) or (isinstance(v, str) and v.replace(".", "", 1).lstrip("-").isdigit()):
                    formatted_v = f"{float(v):,.2f}" if _is_rate_metric(leaf) else (
                        f"{float(v):,.0f}" if "count" in leaf.lower() else _fmt_curr(float(v))
                    )
                    num_items.append(f"{leaf}={formatted_v}")
            top_parts.append(f"{lbl}: {', '.join(num_items[:3])}" if num_items else lbl)
    _add_point(
        pts,
        "Top Segment Breakdown",
        "; ".join(top_parts) + ".",
        f"Top {min(len(top_parts), n)} of {n} Cube.js result rows.",
        f"{n} rows",
    )
    return pts


def build_point_to_point_answer_and_justification(
    question: str,
    data: List[Dict[str, Any]],
    query: Dict[str, Any],
    fact_pack: Any,
) -> Tuple[str, List[Dict[str, str]], str]:
    """Return (formatted_point_to_point_text, justification_items, intent)."""
    if not data:
        return "No matching records were found in the Cubes for that question.", [], "empty"

    intent = detect_question_intent(question, query, data)
    conf_text = f"Confidence: {fact_pack.confidence.score * 100:.0f}% {fact_pack.confidence.label}"

    if intent == "revenue_yoy":
        points = _points_revenue_yoy(data, query)
    elif intent == "budget_buildup":
        points = _points_budget_buildup(data, query)
    elif intent == "geography" and (
        {"Country.region", "Country.countryName"}.issubset(query.get("dimensions", []))
        and {"Variance.actualPremium", "Variance.budgetPremium", "Variance.forecastPremium"}.issubset(query.get("measures", []))
    ):
        points = _points_geography(data)
    elif intent == "balance_sheet":
        if _has_col(data, "BalanceSheet.totalAssets") or _has_col(data, "BalanceSheet.shareholdersEquity"):
            points = _points_balance_sheet(question, data)
        else:
            points = _points_comparison(data, intent)
    elif intent == "balance_sheet_trend":
        if not _has_col(data, "BalanceSheet.shareholdersEquity"):
            points = _points_comparison(data, intent)
        else:
            first_p, last_p = _period_label(data[0]), _period_label(data[-1])
            first_eq = _num(data[0], "BalanceSheet.shareholdersEquity")
            last_eq = _num(data[-1], "BalanceSheet.shareholdersEquity")
            last_res = _num(data[-1], "BalanceSheet.claimsReserves")
            last_scr = _num(data[-1], "BalanceSheet.requiredSolvencyCapital")
            last_solv = (last_eq / last_scr * 100.0) if last_scr > 0 else 0.0
            points = []
            _add_point(
                points,
                f"Equity Trajectory ({first_p} → {last_p})",
                f"Shareholders' Equity moved from {_fmt_curr(first_eq)} ({first_p}) to {_fmt_curr(last_eq)} ({last_p}, {_fmt_delta_curr(last_eq - first_eq, first_eq)}).",
                f"BalanceSheet.shareholdersEquity across {len(data)} period-end snapshot(s).",
                _fmt_curr(last_eq),
            )
            _add_point(
                points,
                f"Latest Reserves & Solvency ({last_p})",
                f"Claims Reserves stand at {_fmt_curr(last_res)} with Solvency Coverage of {last_solv:.1f}% vs SCR of {_fmt_curr(last_scr)}.",
                "BalanceSheet.claimsReserves and Shareholders' Equity / Required Solvency Capital.",
                f"{last_solv:.1f}%",
            )
    elif intent == "forecast_accuracy" and query.get("dimensions") == ["BusinessLine.businessLineName"]:
        metrics = (
            ("Premium", "Variance.forecastAccuracyPremium"),
            ("Claims", "Variance.forecastAccuracyClaims"),
            ("Underwriting profit", "Variance.forecastAccuracyProfit"),
        )
        points = []
        for row in data:
            values = [
                f"{label} {_num(row, member):.1f}%"
                for label, member in metrics if _has_col([row], member)
            ]
            if values:
                value = ", ".join(values)
                _add_point(points, _row_label(row), f"{value}.", "Cube forecast accuracy measures.", value)
    elif intent == "claims":
        points = _points_claims(data) if _has_col(data, "Variance.actualClaims") else _points_comparison(data, intent)
    elif intent == "pnl":
        points = _points_pnl(data) if (_has_col(data, "Variance.actualProfit") or _has_col(data, "Variance.actualNetIncome")) else _points_comparison(data, intent)
    elif intent == "trend":
        points = _points_trend(data) if _has_col(data, "Variance.actualPremium") else _points_comparison(data, intent)
    elif intent == "reinsurance":
        points = _points_reinsurance(data) if _has_col(data, "Variance.actualCededPremium") else _points_comparison(data, intent)
    elif intent == "waterfall":
        points = _points_waterfall(data)
    elif (
        intent == "customers"
        and query.get("measures") == ["Variance.actualPremium"]
        and set(query.get("dimensions", [])) == {"Customer.customerName", "Customer.customerCode"}
        and (query.get("order") or {}).get("Variance.actualPremium") == "desc"
    ):
        points = []
        intent = "customer_premium_ranking"
        for row in data:
            value = _fmt_curr(_num(row, "Variance.actualPremium"))
            _add_point(points, _row_label(row), f"Actual premium totaled {value}.", "Variance.actualPremium.", value)
    else:
        points = _points_comparison(data, intent)

    intent_titles = {
        "balance_sheet": "Balance Sheet & Solvency Statement",
        "balance_sheet_trend": "Balance Sheet Trajectory Statement",
        "claims": "Insurance Claims & Loss Ratio Statement",
        "pnl": "Insurance Profit & Loss (P&L) Statement",
        "trend": "Time-Series Trend Comparison",
        "reinsurance": "Reinsurance Cession & Recovery Statement",
        "waterfall": "Variance Bridge (Waterfall) Statement",
        "forecast_accuracy": "Forecast Accuracy Statement",
        "customers": "Customer Variance Comparison",
        "customer_premium_ranking": "Customer Ranking by Actual Premium",
        "geography": "Geographic Variance Comparison",
        "policies": "Policy-Level Performance Statement",
        "revenue_yoy": "Revenue Components and Prior-Year Growth",
        "budget_buildup": "Budget Build-Up and Attrition",
        "comparison": "Executive Portfolio Comparison",
    }

    lines = [f"{intent_titles.get(intent, 'Grounded CFO Analysis')} ({len(data)} Cube.js row(s) | {conf_text}):"]
    for idx, pt in enumerate(points, start=1):
        lines.append(f"{idx}. {pt['topic']}: {pt['statement']}")
        lines.append(f"   ↳ Basis: {pt['basis']}")

    return "\n".join(lines), points, intent


def format_grounded_nl_answer(
    question: str,
    data: List[Dict[str, Any]],
    query: Dict[str, Any],
    fact_pack: Any,
) -> str:
    """Compatibility wrapper returning formatted point-to-point answer text."""
    text, _, _ = build_point_to_point_answer_and_justification(question, data, query, fact_pack)
    return text
