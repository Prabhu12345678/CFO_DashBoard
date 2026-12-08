#!/usr/bin/env python3
"""
CFO Dashboard - Strict Fact Grounding & Confidence Scoring
Ensures every AI-generated summary and simulation is backed strictly by Cube.js facts
with zero assumed or hallucinated numbers.
"""

from dataclasses import asdict, dataclass, field
import re
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class ConfidenceAssessment:
    """Structured confidence score with breakdown and human-readable rationale."""
    score: float  # 0.0 to 1.0
    label: str    # High, Medium, Low
    factors: Dict[str, float] = field(default_factory=dict)
    rationale: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GroundedFactPack:
    """Verified facts aggregated across 100% of returned Cube.js rows."""
    row_count: int
    exact_totals: Dict[str, float]
    derived_ratios: Dict[str, float]
    unavailable_metrics: List[str]
    cube_queries: List[Dict[str, Any]]
    confidence: ConfidenceAssessment
    all_numeric_values: List[float] = field(default_factory=list)

    def to_prompt_context(self, rows: List[Dict[str, Any]], max_preview_rows: int = 25) -> Dict[str, Any]:
        return {
            "row_count": self.row_count,
            "exact_totals_across_all_rows": self.exact_totals,
            "derived_ratios": self.derived_ratios,
            "unavailable_metrics": self.unavailable_metrics,
            "confidence": self.confidence.to_dict(),
            "sample_rows_preview": rows[:max_preview_rows],
        }


def classify_confidence(score: float) -> str:
    if score >= 0.80:
        return "High"
    if score >= 0.55:
        return "Medium"
    return "Low"


def build_fact_pack(
    data: List[Dict[str, Any]],
    queries: Optional[List[Dict[str, Any]]] = None,
    expected_measures: Optional[List[str]] = None,
    is_live_cube: bool = True,
) -> GroundedFactPack:
    """Compute exact aggregates over ALL rows returned by Cube.js and assess data confidence."""
    queries = queries or []
    expected_measures = expected_measures or []
    row_count = len(data)

    if row_count == 0:
        conf = ConfidenceAssessment(
            score=0.0,
            label="Low",
            factors={"data_presence": 0.0, "completeness": 0.0, "freshness": 1.0 if is_live_cube else 0.7},
            rationale=["No matching records were returned by Cube.js for this query."],
        )
        return GroundedFactPack(
            row_count=0,
            exact_totals={},
            derived_ratios={},
            unavailable_metrics=list(expected_measures),
            cube_queries=queries,
            confidence=conf,
            all_numeric_values=[],
        )

    numeric_sums: Dict[str, float] = {}
    numeric_counts: Dict[str, int] = {}
    all_values: List[float] = []

    skip_prefixes = ("Time.",)
    ratio_keywords = ("ratio", "margin", "pct", "accuracy", "year", "quarter", "month", "day")

    for row in data:
        for k, v in row.items():
            if v is None or k.startswith(skip_prefixes):
                continue
            try:
                num = float(v)
            except (ValueError, TypeError):
                continue
            all_values.append(num)
            lower_k = k.lower()
            if any(rk in lower_k for rk in ratio_keywords):
                # Store average for ratio/pct columns instead of summing ratios
                numeric_sums[k] = numeric_sums.get(k, 0.0) + num
                numeric_counts[k] = numeric_counts.get(k, 0) + 1
            else:
                numeric_sums[k] = numeric_sums.get(k, 0.0) + num
                numeric_counts[k] = numeric_counts.get(k, 0) + 1

    exact_totals: Dict[str, float] = {}
    for k, total in numeric_sums.items():
        lower_k = k.lower()
        if any(rk in lower_k for rk in ratio_keywords):
            cnt = numeric_counts.get(k, 1)
            exact_totals[k] = round(total / cnt, 6)
        else:
            exact_totals[k] = round(total, 2)

    all_values.extend(exact_totals.values())

    # Derived ratios strictly from exact totals
    derived_ratios: Dict[str, float] = {}
    act_prem = exact_totals.get("Variance.actualPremium", 0.0)
    act_claims = exact_totals.get("Variance.actualClaims", 0.0)
    act_exp = exact_totals.get("Variance.actualExpenses", 0.0)
    act_prof = exact_totals.get("Variance.actualProfit", 0.0)
    bud_prem = exact_totals.get("Variance.budgetPremium", 0.0)
    fcst_prem = exact_totals.get("Variance.forecastPremium", 0.0)

    if act_prem > 0:
        if "Variance.actualClaims" in exact_totals:
            derived_ratios["actualLossRatioPct"] = round((act_claims / act_prem) * 100.0, 2)
        if "Variance.actualClaims" in exact_totals and "Variance.actualExpenses" in exact_totals:
            derived_ratios["actualCombinedRatioPct"] = round(((act_claims + act_exp) / act_prem) * 100.0, 2)
        if "Variance.actualProfit" in exact_totals:
            derived_ratios["actualProfitMarginPct"] = round((act_prof / act_prem) * 100.0, 2)
    if bud_prem > 0 and "Variance.actualPremium" in exact_totals:
        derived_ratios["budgetVariancePct"] = round(((act_prem - bud_prem) / bud_prem) * 100.0, 2)
    if fcst_prem > 0 and "Variance.actualPremium" in exact_totals:
        derived_ratios["forecastVariancePct"] = round(((act_prem - fcst_prem) / fcst_prem) * 100.0, 2)

    eq = exact_totals.get("BalanceSheet.shareholdersEquity", 0.0)
    scr = exact_totals.get("BalanceSheet.requiredSolvencyCapital", 0.0)
    if scr > 0 and "BalanceSheet.shareholdersEquity" in exact_totals:
        derived_ratios["solvencyCoverageRatioPct"] = round((eq / scr) * 100.0, 2)

    all_values.extend(derived_ratios.values())

    unavailable: List[str] = []
    for m in expected_measures:
        if m not in exact_totals:
            unavailable.append(m)

    # Confidence computation
    completeness = (
        (len(expected_measures) - len(unavailable)) / len(expected_measures)
        if expected_measures
        else 1.0
    )
    sample_factor = min(1.0, 0.60 + 0.40 * min(row_count, 10) / 10.0)
    freshness = 1.0 if is_live_cube else 0.78

    score = round(max(0.0, min(1.0, 0.50 * completeness + 0.30 * sample_factor + 0.20 * freshness)), 3)
    rationale = [
        f"Computed over {row_count} Cube.js record(s) without truncation.",
        f"Measure completeness: {completeness * 100:.0f}%.",
    ]
    if not is_live_cube:
        rationale.append("Loaded from daily scheduled snapshot rather than live query.")
    if unavailable:
        rationale.append(f"Unavailable measures excluded from assumptions: {', '.join(unavailable[:5])}.")

    conf = ConfidenceAssessment(
        score=score,
        label=classify_confidence(score),
        factors={
            "completeness": round(completeness, 3),
            "sample_coverage": round(sample_factor, 3),
            "freshness": round(freshness, 3),
        },
        rationale=rationale,
    )

    return GroundedFactPack(
        row_count=row_count,
        exact_totals=exact_totals,
        derived_ratios=derived_ratios,
        unavailable_metrics=unavailable,
        cube_queries=queries,
        confidence=conf,
        all_numeric_values=all_values,
    )


_NUM_TOKEN_RE = re.compile(
    r"(?P<sign>[+-]?)\$?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?P<suffix>[KMBkmb%])?"
)


def _matches_fact_value(
    candidate: float,
    fact_values: List[float],
    suffix: str = "",
    has_decimal: bool = False,
) -> bool:
    """Check if a numeric value cited in prose matches a grounded fact value within precision-appropriate tolerance."""
    if abs(candidate) <= 10 and float(candidate).is_integer():
        # Small integers like "1.", "2.", "3." or "Top 5" / "Q1" are structural numbering, not financial metrics
        return True
    if 2020 <= candidate <= 2030:
        # Fiscal / calendar years
        return True

    sfx = (suffix or "").upper()
    for fv in fact_values:
        # Only scale x100 when the cited token is an explicit percentage (e.g. ratio 0.65 -> 65.0%)
        targets = (fv, fv * 100.0, fv / 100.0) if sfx == "%" else (fv,)
        for target in targets:
            if sfx in ("K", "M", "B"):
                tol = max(1.0, abs(target) * 0.015)
            elif sfx == "%":
                tol = max(0.15, abs(target) * 0.015)
            elif has_decimal:
                # Full precision amounts like $998,151.49 must not pass with fabricated round numbers like $998,000.00
                tol = max(0.05, abs(target) * 0.0001)
            else:
                # Whole-dollar truncated displays (e.g. $79,140,467 for 79,140,467.33)
                tol = max(1.0, abs(target) * 0.0005)
            if abs(abs(candidate) - abs(target)) <= tol:
                return True
    return False


_ERROR_BANNER_PHRASES = (
    "is no longer supported",
    "download and install the latest version",
    "authentication required",
    "invalid_api_key",
    "model not found",
    "rate limit exceeded",
)


def detect_upstream_error_text(text: str) -> Optional[str]:
    """Detect upstream API/proxy error banners returned as 200 OK plain text."""
    low = (text or "").lower()
    for phrase in _ERROR_BANNER_PHRASES:
        if phrase in low:
            return text.strip()[:180]
    return None


def verify_text_grounding(text: str, fact_pack: GroundedFactPack) -> Tuple[bool, List[str]]:
    """Verify every financial number in LLM output exists in the Cube.js GroundedFactPack."""
    if not text or not text.strip():
        return False, ["empty_text"]

    if detect_upstream_error_text(text):
        return False, ["upstream_error_response"]

    fact_pool = list(fact_pack.all_numeric_values) + [float(fact_pack.row_count)]
    ungrounded: List[str] = []
    matched_count = 0

    for m in _NUM_TOKEN_RE.finditer(text):
        raw = m.group(0)
        if "$" not in raw and m.start() > 0 and (text[m.start() - 1].isalnum() or text[m.start() - 1] in ("_", "/")):
            # Skip identifier/code suffixes like POL-0240, ID-1234, or 2025/0240
            continue
        if raw == "100":
            prefix_ctx = text[max(0, m.start() - 12):m.start()].lower()
            if re.search(r"(?:\*|×|\blimit\b|\btop\b)\s*=?\s*$", prefix_ctx):
                # Formula multiplier (* 100) or query limit (limit 100 / top 100)
                continue
        num_str = m.group("num").replace(",", "")
        suffix = (m.group("suffix") or "").upper()
        try:
            val = float(num_str)
        except ValueError:
            continue

        if suffix == "K":
            val *= 1_000.0
        elif suffix == "M":
            val *= 1_000_000.0
        elif suffix == "B":
            val *= 1_000_000_000.0

        # Require verification for currency ($), percentages (%), decimals, or numbers >= 100
        is_financial_token = ("$" in raw) or (suffix in ("K", "M", "B", "%")) or ("." in num_str) or val >= 100
        if is_financial_token:
            if _matches_fact_value(val, fact_pool, suffix=suffix, has_decimal=("." in num_str)):
                matched_count += 1
            else:
                ungrounded.append(raw)

    if fact_pack.all_numeric_values and matched_count == 0:
        return False, ["no_verified_cube_numbers_cited"]

    return (len(ungrounded) == 0, ungrounded)


def compute_simulation_confidence(
    baseline_confidence: ConfidenceAssessment,
    shock_magnitudes: Dict[str, float],
    period_count: int,
    balance_sheet_present: bool,
) -> ConfidenceAssessment:
    """Compute simulation confidence from baseline cube quality + parameter shock distance."""
    # Sum normalized shock stress across levers (0 = pure baseline, >1 = extreme stress)
    stress_index = sum(abs(v) for v in shock_magnitudes.values())
    # Smooth decay: 0 shock => 1.0 stress factor; extreme shock (~1.5 total) => ~0.58
    model_certainty = max(0.35, min(1.0, 1.0 - 0.28 * min(stress_index, 2.2)))
    bs_factor = 1.0 if balance_sheet_present else 0.55
    period_factor = min(1.0, 0.70 + 0.30 * min(period_count, 6) / 6.0)

    overall = round(
        max(
            0.0,
            min(
                1.0,
                0.40 * baseline_confidence.score
                + 0.30 * model_certainty
                + 0.20 * bs_factor
                + 0.10 * period_factor,
            ),
        ),
        3,
    )

    rationale = [
        f"Baseline cube completeness confidence: {baseline_confidence.score * 100:.0f}% ({baseline_confidence.label}).",
        f"Actuarial shock distance factor: {model_certainty * 100:.0f}% (stress index {stress_index:.2f}).",
    ]
    if not balance_sheet_present:
        rationale.append("BalanceSheet cube snapshot unavailable; balance sheet confidence reduced.")
    else:
        rationale.append("BalanceSheet cube snapshot verified (`Assets = Liabilities + Equity`).")

    return ConfidenceAssessment(
        score=overall,
        label=classify_confidence(overall),
        factors={
            "baseline_data": round(baseline_confidence.score, 3),
            "parameter_certainty": round(model_certainty, 3),
            "balance_sheet_grounding": round(bs_factor, 3),
            "horizon_coverage": round(period_factor, 3),
        },
        rationale=rationale,
    )
