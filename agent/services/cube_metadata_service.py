#!/usr/bin/env python3
"""
Stage 1: Dynamic Cube.js Metadata Extraction & Context Optimization Service.

Fetches live schema metadata from Cube.js `/cubejs-api/v1/meta`, strips internal SQL
and implementation details into a compact JSON representation (`name`, `title`,
`description`, `type`, and `granularities` for time dimensions), caches it with a
configurable TTL, and performs lightweight top-K semantic filtering when the schema
exceeds a configurable token threshold.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import logging
import math
import re
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

DEFAULT_TIME_GRANULARITIES: List[str] = [
    "second",
    "minute",
    "hour",
    "day",
    "week",
    "month",
    "quarter",
    "year",
]

_STOPWORDS: Set[str] = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of",
    "in", "for", "on", "with", "at", "by", "from", "and", "or", "as", "it",
    "this", "that", "what", "which", "who", "how", "show", "me", "give",
    "tell", "please", "compare", "vs", "versus", "all", "our", "my",
}

_PREMIUM_FACT_DIMENSIONS = [
    "BusinessLine", "Country", "Customer", "Policy", "Product", "Channel", "Reinsurance", "Time", "Currency",
    "Company", "AccountManager", "BusinessUnit", "Office", "Entity", "RevenueType", "BusinessType",
    "Specialty", "ProductSpecialty", "MarketSpecialty", "Segment",
]

# Cube's REST metadata can omit join definitions. Keep the fallback aligned
# with the direct many-to-one joins in the four fact schemas.
_FACT_TO_DIMENSION_DEPS: Dict[str, List[str]] = {
    "Variance": [
        *_PREMIUM_FACT_DIMENSIONS, "Frequency", "ClosePeriod", "Adjustment", "VarianceReference", "Settled", "ActiveClose",
    ],
    "Budget": [*_PREMIUM_FACT_DIMENSIONS, "LossReason", "Frequency", "AllocationDate", "BudgetVersion", "BudgetReference"],
    "Forecast": [*_PREMIUM_FACT_DIMENSIONS, "Frequency", "AllocationDate", "ForecastVersion", "ForecastReference"],
    "BalanceSheet": ["BusinessLine", "Country", "Time", "Currency"],
}


def estimate_tokens(payload: Any) -> int:
    """Estimate LLM token count (~4 chars per token for compact JSON)."""
    serialized = payload if isinstance(payload, str) else json.dumps(payload, separators=(",", ":"))
    return max(1, math.ceil(len(serialized) / 4))


def _tokenize(text: str) -> List[str]:
    """Split camelCase, dot-notation, and prose into normalized lowercase tokens."""
    if not text:
        return []
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    raw = re.findall(r"[a-zA-Z0-9]+", spaced.lower())
    return [tok for tok in raw if len(tok) > 1 and tok not in _STOPWORDS]


@dataclass
class CompactSchemaIndex:
    """Fast lookup index built from the full compact Cube.js metadata."""
    cubes: List[Dict[str, Any]]
    measure_names: Set[str] = field(default_factory=set)
    dimension_names: Set[str] = field(default_factory=set)
    segment_names: Set[str] = field(default_factory=set)
    time_dimension_granularities: Dict[str, Set[str]] = field(default_factory=dict)
    cube_names: Set[str] = field(default_factory=set)

    @property
    def all_member_names(self) -> Set[str]:
        return self.measure_names | self.dimension_names | self.segment_names


@dataclass
class MetadataContextResult:
    """Result of Stage 1 metadata extraction and context optimization."""
    cubes: List[Dict[str, Any]]
    full_index: CompactSchemaIndex
    cache_hit: bool
    filtered: bool
    total_cubes: int
    selected_cubes: List[str]
    estimated_tokens: int
    latency_ms: float


class CubeMetadataService:
    """Fetches, caches, compacts, and semantically filters Cube.js /meta schemas."""

    def __init__(
        self,
        cube_client: Any,
        ttl_seconds: float = 300.0,
        default_max_tokens: int = 2400,
    ):
        self.cube_client = cube_client
        self.ttl_seconds = float(ttl_seconds)
        self.default_max_tokens = int(default_max_tokens)
        self._lock = threading.Lock()
        self._cache: Dict[str, Tuple[float, List[Dict[str, Any]], CompactSchemaIndex]] = {}

    def invalidate_cache(self) -> None:
        """Clear all cached metadata entries."""
        with self._lock:
            self._cache.clear()

    def _cache_key(
        self,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        if auth_token:
            digest = hashlib.sha256(auth_token.encode("utf-8")).hexdigest()[:16]
            return f"tok:{digest}"
        if security_context:
            canon = json.dumps(security_context, sort_keys=True, default=str)
            digest = hashlib.sha256(canon.encode("utf-8")).hexdigest()[:16]
            return f"ctx:{digest}"
        return "default"

    def _fetch_raw_meta(
        self,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Call Cube.js /cubejs-api/v1/meta using get_meta() or fallback client methods."""
        if hasattr(self.cube_client, "get_meta"):
            try:
                return self.cube_client.get_meta(
                    auth_token=auth_token,
                    security_context=security_context,
                )
            except TypeError:
                return self.cube_client.get_meta()

        # Compatibility fallback for minimal test stubs implementing list_cubes/get_cube_metadata
        cubes: List[Dict[str, Any]] = []
        if hasattr(self.cube_client, "list_cubes") and hasattr(self.cube_client, "get_cube_metadata"):
            for name in self.cube_client.list_cubes():
                meta = self.cube_client.get_cube_metadata(name)
                if meta:
                    cubes.append(meta)
        return {"cubes": cubes}

    @staticmethod
    def _is_member_visible(member: Dict[str, Any]) -> bool:
        if member.get("isVisible") is False or member.get("shown") is False:
            return False
        if member.get("public") is False:
            return False
        return True

    @staticmethod
    def _extract_granularities(dim: Dict[str, Any]) -> List[str]:
        raw_grans = dim.get("granularities")
        if isinstance(raw_grans, list) and raw_grans:
            parsed: List[str] = []
            for item in raw_grans:
                if isinstance(item, str):
                    parsed.append(item)
                elif isinstance(item, dict) and item.get("name"):
                    parsed.append(str(item["name"]))
            if parsed:
                return parsed
        return list(DEFAULT_TIME_GRANULARITIES)

    @classmethod
    def compact_meta(cls, raw_meta: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], CompactSchemaIndex]:
        """Strip SQL internals and return compact metadata + full validation index."""
        compact_cubes: List[Dict[str, Any]] = []
        measure_names: Set[str] = set()
        dimension_names: Set[str] = set()
        segment_names: Set[str] = set()
        time_grans: Dict[str, Set[str]] = {}
        cube_names: Set[str] = set()

        for cube in raw_meta.get("cubes", []) or []:
            if not isinstance(cube, dict):
                continue
            if cube.get("isVisible") is False or cube.get("public") is False:
                continue

            c_name = str(cube.get("name") or "").strip()
            if not c_name:
                continue
            cube_names.add(c_name)

            c_type = str(cube.get("type") or ("view" if cube.get("isView") else "cube")).lower()
            c_title = str(cube.get("title") or c_name)
            c_desc = str(cube.get("description") or "")

            measures: List[Dict[str, Any]] = []
            for m in cube.get("measures", []) or []:
                if not isinstance(m, dict) or not cls._is_member_visible(m):
                    continue
                m_name = str(m.get("name") or "").strip()
                if not m_name:
                    continue
                measure_names.add(m_name)
                entry: Dict[str, Any] = {
                    "name": m_name,
                    "title": str(m.get("shortTitle") or m.get("title") or m_name),
                    "description": str(m.get("description") or ""),
                    "type": str(m.get("type") or "number"),
                }
                if m.get("format"):
                    entry["format"] = str(m["format"])
                measures.append(entry)

            dimensions: List[Dict[str, Any]] = []
            for d in cube.get("dimensions", []) or []:
                if not isinstance(d, dict) or not cls._is_member_visible(d):
                    continue
                d_name = str(d.get("name") or "").strip()
                if not d_name:
                    continue
                dimension_names.add(d_name)
                d_type = str(d.get("type") or "string")
                entry = {
                    "name": d_name,
                    "title": str(d.get("shortTitle") or d.get("title") or d_name),
                    "description": str(d.get("description") or ""),
                    "type": d_type,
                }
                if d_type == "time":
                    grans = cls._extract_granularities(d)
                    entry["granularities"] = grans
                    time_grans[d_name] = set(grans)
                dimensions.append(entry)

            segments: List[Dict[str, Any]] = []
            for s in cube.get("segments", []) or []:
                if not isinstance(s, dict) or not cls._is_member_visible(s):
                    continue
                s_name = str(s.get("name") or "").strip()
                if not s_name:
                    continue
                segment_names.add(s_name)
                segments.append({
                    "name": s_name,
                    "title": str(s.get("shortTitle") or s.get("title") or s_name),
                    "description": str(s.get("description") or ""),
                })

            compact_entry: Dict[str, Any] = {
                "name": c_name,
                "type": c_type,
                "title": c_title,
                "description": c_desc,
                "measures": measures,
                "dimensions": dimensions,
            }
            if segments:
                compact_entry["segments"] = segments
            joins = cube.get("joins")
            if isinstance(joins, (dict, list)) and joins:
                compact_entry["joins"] = joins
            compact_cubes.append(compact_entry)

        index = CompactSchemaIndex(
            cubes=compact_cubes,
            measure_names=measure_names,
            dimension_names=dimension_names,
            segment_names=segment_names,
            time_dimension_granularities=time_grans,
            cube_names=cube_names,
        )
        return compact_cubes, index

    def get_compact_schema(
        self,
        force_refresh: bool = False,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> Tuple[List[Dict[str, Any]], CompactSchemaIndex, bool]:
        """Return `(compact_cubes, full_index, cache_hit)` using TTL cache."""
        key = self._cache_key(auth_token=auth_token, security_context=security_context)
        now = time.monotonic()

        with self._lock:
            cached = self._cache.get(key)
            if not force_refresh and cached is not None:
                expires_at, cubes, index = cached
                if now < expires_at:
                    return cubes, index, True

        raw_meta = self._fetch_raw_meta(auth_token=auth_token, security_context=security_context)
        compact_cubes, index = self.compact_meta(raw_meta)

        with self._lock:
            self._cache[key] = (time.monotonic() + self.ttl_seconds, compact_cubes, index)

        return compact_cubes, index, False

    @staticmethod
    def _score_cube(
        cube: Dict[str, Any],
        prompt_tokens: Set[str],
        preferred_cube: Optional[str] = None,
    ) -> float:
        """Compute lightweight semantic relevance score for a Cube or View."""
        if not prompt_tokens:
            base = 1.0
        else:
            cube_text = " ".join([
                cube.get("name", ""),
                cube.get("title", ""),
                cube.get("description", ""),
            ])
            cube_toks = set(_tokenize(cube_text))
            member_toks: Set[str] = set()
            for m in cube.get("measures", []):
                member_toks.update(_tokenize(f"{m.get('name', '')} {m.get('title', '')} {m.get('description', '')}"))
            for d in cube.get("dimensions", []):
                member_toks.update(_tokenize(f"{d.get('name', '')} {d.get('title', '')} {d.get('description', '')}"))

            header_hits = len(prompt_tokens & cube_toks)
            member_hits = len(prompt_tokens & member_toks)
            denom = math.sqrt(max(1, len(prompt_tokens)))
            base = (3.0 * header_hits + 1.5 * member_hits) / denom

        measures_list = cube.get("measures") or []
        measure_names_only = {str(m.get("name") or "").split(".")[-1].lower() for m in measures_list}
        if measures_list and measure_names_only != {"recordcount"}:
            base += 3.0
        elif measures_list:
            base += 0.5
        else:
            base -= 2.0
        if cube.get("type") == "view":
            base += 1.5
        if preferred_cube and cube.get("name", "").lower() == preferred_cube.lower():
            base += 0.5

        # Keep BalanceSheet models focused on balance-sheet/solvency/reserve prompts
        name_low = (cube.get("name") or "").lower()
        bs_prompt_hints = {
            "balance", "sheet", "solvency", "equity", "asset", "assets",
            "liability", "liabilities", "reserve", "reserves", "ibnr",
            "scr", "capital", "unearned", "cash", "receivable", "payable",
        }
        if "balancesheet" in name_low and not (prompt_tokens & bs_prompt_hints):
            base -= 4.0

        budget_hints = {"budget", "budgeted", "allocated", "allocation", "plan", "planned", "target"}
        budget_buildup_hints = {"attrition", "reason", "starting", "buildup", "termination", "timing", "fluctuation"}
        forecast_hints = {"forecast", "forecasted", "reforecast", "rolling", "projection", "projected"}
        actual_or_var_hints = {"actual", "variance", "profit", "proffittable", "claims", "claim", "accuracy"}
        if "budgetplanningview" in name_low:
            if "attrition" in prompt_tokens or ((prompt_tokens & budget_hints) and (prompt_tokens & (budget_buildup_hints | {"bridge"}))):
                base += 4.0
            elif not (prompt_tokens & budget_hints) or (prompt_tokens & actual_or_var_hints):
                base -= 2.0
        if "forecasttrackingview" in name_low and (not (prompt_tokens & forecast_hints) or (prompt_tokens & actual_or_var_hints)):
            base -= 2.0
        if "portfolioperformanceview" in name_low:
            base += 1.0
        if "policyvarianceview" in name_low and (prompt_tokens & {"policy", "policies"}):
            base += 6.0
        enterprise_hints = {
            "invoiced", "provisions", "provision", "issued", "deferrals", "deferral",
            "cessions", "cancellation", "cancellations", "outstanding", "reversal",
            "legal", "entity", "entities", "unit", "units", "office",
            "manager", "managers", "territory", "close", "locked", "settled",
            "unsettled", "adjustment", "adjustments", "ibnr", "specialty",
            "frequency", "transactions", "receipt", "prior", "yoy",
        }
        has_enterprise_intent = bool(prompt_tokens & enterprise_hints) or (
            ("company" in prompt_tokens or "companies" in prompt_tokens)
            and not (prompt_tokens & {"customer", "customers", "client", "clients", "profit", "proffittable", "claims"})
        )
        if "enterprisevarianceview" in name_low:
            if has_enterprise_intent:
                base += 2.5
            else:
                base -= 2.0

        # Fuzzy stem match for minor typos/inflections (e.g. "proffittable" -> "profit", "claims" -> "claim")
        if prompt_tokens:
            all_cube_toks = set(_tokenize(
                " ".join([cube.get("name", ""), cube.get("title", ""), cube.get("description", "")])
                + " "
                + " ".join(m.get("name", "") + " " + m.get("title", "") for m in cube.get("measures", []))
                + " "
                + " ".join(d.get("name", "") + " " + d.get("title", "") for d in cube.get("dimensions", []))
            ))
            fuzzy_hits = sum(
                1 for pt in prompt_tokens
                if len(pt) >= 5 and any(ct.startswith(pt[:5]) or pt.startswith(ct[:5]) for ct in all_cube_toks if len(ct) >= 5)
            )
            base += 0.6 * fuzzy_hits

        return base

    @staticmethod
    def _prune_cube_members(
        cube: Dict[str, Any],
        prompt_tokens: Set[str],
        max_measures: int = 12,
        max_dimensions: int = 10,
    ) -> Dict[str, Any]:
        """Keep top prompt-relevant measures and dimensions when a large Cube/View exceeds token budget."""
        def score_member(m: Dict[str, Any], is_dim: bool = False) -> float:
            toks = set(_tokenize(f"{m.get('name', '')} {m.get('title', '')} {m.get('description', '')}"))
            hits = len(prompt_tokens & toks)
            bonus = 0.0
            if is_dim and m.get("type") == "time":
                bonus += 0.6
            name_low = m.get("name", "").lower()
            if any(
                core in name_low
                for core in (
                    "businesslinename", "countryname", "region", "customername",
                    "fiscalyear", "fiscalquarter", "datevalue", "actualpremium",
                    "budgetpremium", "forecastpremium", "actualprofit", "actualnetincome", "actualclaims",
                    "actuallossratio", "startingbudget", "netloss", "totalbudget", "newbusiness",
                    "lossreasonname", "losscategory",
                )
            ):
                bonus += 0.5
            return hits * 2.0 + bonus

        def _compact_member(m: Dict[str, Any]) -> Dict[str, Any]:
            desc = str(m.get("description") or "")
            if len(desc) > 100:
                return {**m, "description": desc[:97].rstrip() + "..."}
            return m

        measures = [
            _compact_member(m)
            for m in sorted(
                cube.get("measures", []),
                key=lambda m: score_member(m, is_dim=False),
                reverse=True,
            )[:max_measures]
        ]
        dimensions = [
            _compact_member(d)
            for d in sorted(
                cube.get("dimensions", []),
                key=lambda d: score_member(d, is_dim=True),
                reverse=True,
            )[:max_dimensions]
        ]

        return {
            **cube,
            "measures": measures,
            "dimensions": dimensions,
        }

    def get_optimized_context(
        self,
        user_prompt: str,
        max_tokens: Optional[int] = None,
        top_k: int = 5,
        preferred_cube: Optional[str] = None,
        force_refresh: bool = False,
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> MetadataContextResult:
        """Return compact metadata, filtered to top-K relevant Cubes/Views if exceeding token budget."""
        t0 = time.perf_counter()
        cubes, index, cache_hit = self.get_compact_schema(
            force_refresh=force_refresh,
            auth_token=auth_token,
            security_context=security_context,
        )

        budget = self.default_max_tokens if max_tokens is None else int(max_tokens)
        full_tokens = estimate_tokens(cubes)

        if full_tokens <= budget or len(cubes) <= top_k:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return MetadataContextResult(
                cubes=cubes,
                full_index=index,
                cache_hit=cache_hit,
                filtered=False,
                total_cubes=len(cubes),
                selected_cubes=[c["name"] for c in cubes],
                estimated_tokens=full_tokens,
                latency_ms=latency_ms,
            )

        prompt_tokens = set(_tokenize(user_prompt))
        ranked = sorted(
            cubes,
            key=lambda c: self._score_cube(c, prompt_tokens, preferred_cube=preferred_cube),
            reverse=True,
        )

        by_name = {c["name"]: c for c in cubes}
        selected_names: List[str] = []
        selected_set: Set[str] = set()
        disjoint_fact_cubes = {"Variance", "Budget", "Forecast", "BalanceSheet"}

        for candidate in ranked[:top_k]:
            c_name = candidate["name"]
            if c_name not in selected_set:
                # Curated Views already join dimensions/facts flatly; keep the single top View alone
                if selected_names and by_name[selected_names[0]].get("type") == "view":
                    break
                # Never mix two disjoint fact cubes (Cube.js cannot join Budget + Variance, etc.)
                if c_name in disjoint_fact_cubes and any(s in disjoint_fact_cubes for s in selected_names):
                    continue
                selected_names.append(c_name)
                selected_set.add(c_name)

        # Preserve joined dimension cubes if a star-schema fact cube was chosen and fits budget
        for c_name in list(selected_names):
            for dep in _FACT_TO_DIMENSION_DEPS.get(c_name, []):
                if dep in by_name and dep not in selected_set:
                    prospective = [by_name[n] for n in selected_names] + [by_name[dep]]
                    if estimate_tokens(prospective) <= budget:
                        selected_names.append(dep)
                        selected_set.add(dep)

        # Prune oversized Views/Cubes before budget trimming so primary Views aren't evicted by raw member count
        def _compact_if_large(cube_obj: Dict[str, Any]) -> Dict[str, Any]:
            if len(cube_obj.get("measures", [])) > 12 or len(cube_obj.get("dimensions", [])) > 10:
                return self._prune_cube_members(cube_obj, prompt_tokens, max_measures=12, max_dimensions=10)
            return cube_obj

        selected_cubes = [_compact_if_large(by_name[n]) for n in selected_names]
        while len(selected_cubes) > 1 and estimate_tokens(selected_cubes) > budget:
            selected_cubes.pop()

        # Guarantee at least one measure-bearing Cube or View is retained
        if not any(c.get("measures") for c in selected_cubes):
            best_fact = next((c for c in ranked if c.get("measures")), None)
            if best_fact is not None:
                selected_cubes.insert(0, _compact_if_large(best_fact))
                while len(selected_cubes) > 1 and estimate_tokens(selected_cubes) > budget:
                    selected_cubes.pop()

        selected_tokens = estimate_tokens(selected_cubes)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        logger.info(
            "Stage 1 metadata context optimized: total_cubes=%d selected=%s tokens=%d/%d cache_hit=%s",
            len(cubes),
            [c["name"] for c in selected_cubes],
            selected_tokens,
            budget,
            cache_hit,
        )

        return MetadataContextResult(
            cubes=selected_cubes,
            full_index=index,
            cache_hit=cache_hit,
            filtered=True,
            total_cubes=len(cubes),
            selected_cubes=[c["name"] for c in selected_cubes],
            estimated_tokens=selected_tokens,
            latency_ms=latency_ms,
        )
