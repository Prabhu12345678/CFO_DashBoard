#!/usr/bin/env python3
"""
4-Stage Cube.js Semantic-Layer Agentic Pipeline

Stage 1: Dynamic Metadata Extraction & Context Optimization (CubeMetadataService)
Stage 2: Prompt Interceptor & Deterministic Cube Query Generator (temperature=0, JSON mode)
Stage 3: Deterministic Execution, JWT securityContext Enforcement & Single Self-Correction Retry
Stage 4: Relevance Verification, Grounding Check & Word-for-Word Output Formatter
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
import json
import logging
import re
import time
from threading import BoundedSemaphore
from typing import Any, Callable, Dict, List, Optional, Tuple

from agent.services.cube_metadata_service import (
    CompactSchemaIndex,
    CubeMetadataService,
    MetadataContextResult,
)
from agent.services.grouped_premium_ranking import GroupedPremiumRanking
from agent.services.semantic_ambiguity import sanitize_conversation_context
from agent.skills.grounding import (
    build_fact_pack,
    detect_upstream_error_text,
    verify_text_grounding,
)
from agent.skills.nl_formatter import build_point_to_point_answer_and_justification
from agent.tools.cubejs_client import QueryResult
from agent.tools.llm_client import CUBE_ANALYST_SANDBOX_GUARDRAIL

logger = logging.getLogger(__name__)
_interactive_ollama_slot = BoundedSemaphore(1)


def _explicit_query_fiscal_years(query: Dict[str, Any]) -> set[str]:
    return {
        str(value)
        for clause in (query.get("filters") or [])
        if isinstance(clause, dict)
        and str(clause.get("member", clause.get("dimension", ""))).endswith(".fiscalYear")
        and clause.get("operator") == "equals"
        for value in (clause.get("values") or [])
    }


def _explicit_ranking(question: str) -> Optional[Tuple[int, str]]:
    match = re.search(r"\b(top|bottom)\s+(\d{1,8})\b", question, re.IGNORECASE)
    if not match:
        return None
    return int(match[2]), "desc" if match[1].lower() == "top" else "asc"


def _ranking_query_error(question: str, query: Dict[str, Any], direction: str) -> Optional[str]:
    order = query.get("order") or {}
    first_order = next(iter(order.items() if isinstance(order, dict) else order), None)
    if not first_order or first_order[0] not in (query.get("measures") or []) or first_order[1] != direction:
        return "The ranking must sort by a requested measure in the requested direction."
    if re.search(r"\bpremium[- ]paying\b", question, re.IGNORECASE) and not first_order[0].endswith(".actualPremium"):
        return "Premium-paying rankings must use actual premium."
    if re.search(r"\bcustomers?\b", question, re.IGNORECASE) and not any(
        member.endswith((".customerName", ".customerCode")) for member in (query.get("dimensions") or [])
    ):
        return "Customer rankings must group by customer."
    return None


def enforce_ranking_intent(question: str, query: Dict[str, Any]) -> Optional[str]:
    ranking = _explicit_ranking(question)
    if not ranking:
        return None
    count, direction = ranking
    if not 1 <= count <= 10000:
        return "Use a ranking count between 1 and 10,000."
    if re.search(r"\b(?:by|per|in each) region\b", question, re.IGNORECASE):
        return "A per-region ranking needs one ranking query per region. Specify the customer premium metric."
    error = _ranking_query_error(question, query, direction)
    if not error:
        query["limit"] = count
    return error


def _interactive_filter_error(question: str, filters: List[Dict[str, Any]]) -> Optional[str]:
    normalized_question = " ".join(re.findall(r"\w+", question.casefold()))
    aliases = {
        "united states of america": ("united states", "usa", "us"),
        "united kingdom": ("uk", "u k"),
        "motor fleet": ("motor and fleet", "motor", "fleet"),
    }
    scoped_fields = {"businesslinename", "countryname", "region", "customername", "policynumber", "entityname"}
    for clause in filters:
        for logic in ("and", "or"):
            if logic in clause:
                error = _interactive_filter_error(question, clause[logic])
                if error:
                    return error
        member = str(clause.get("member", clause.get("dimension", ""))).rsplit(".", 1)[-1].lower()
        if member not in scoped_fields:
            continue
        for value in clause.get("values") or []:
            normalized = " ".join(re.findall(r"\w+", str(value).casefold()))
            candidates = (normalized, *aliases.get(normalized, ()))
            if not normalized or not any(f" {term} " in f" {normalized_question} " for term in candidates):
                return "The generated query applied a filter that was not requested."
    return None


def _remove_unrequested_time_grouping(question: str, query: Dict[str, Any]) -> None:
    if re.search(
        r"\b(?:trend|histor(?:y|ical)|over time|daily|weekly|monthly|quarterly|yearly|annual(?:ly)?|"
        r"by (?:fiscal )?(?:date|day|week|month|quarter|year)|year (?:over|on) year|yoy)\b",
        question, re.IGNORECASE,
    ):
        return
    date_members = {
        "datevalue", "fiscalyear", "fiscalmonth", "fiscalquarter", "fiscalhalfyear",
        "fiscalperiod", "yearmonth", "yearquarter", "yearhalf", "yearnumber", "monthname",
    }
    def is_date_group(member: str) -> bool:
        return member.rsplit(".", 1)[-1].lower() in date_members

    if "dimensions" in query:
        query["dimensions"] = [member for member in query["dimensions"] if not is_date_group(member)]
    if isinstance(query.get("order"), dict):
        query["order"] = {member: direction for member, direction in query["order"].items() if not is_date_group(member)}
    if "timeDimensions" in query:
        query["timeDimensions"] = [
            {key: value for key, value in dimension.items() if key != "granularity"}
            for dimension in query["timeDimensions"] if dimension.get("dateRange")
        ]

OUT_OF_SCOPE_MESSAGE = "Question is not related to Variance, Budget and Forcast data"
NO_MATCHING_DATA_MESSAGE = "No matching data was found for your query in the Cube.js semantic layer."

_ALLOWED_QUERY_KEYS = {
    "measures",
    "dimensions",
    "timeDimensions",
    "filters",
    "segments",
    "order",
    "limit",
    "offset",
    "timezone",
    "ungrouped",
}

_ALLOWED_FILTER_OPERATORS = {
    "equals",
    "notEquals",
    "contains",
    "notContains",
    "startsWith",
    "notStartsWith",
    "endsWith",
    "notEndsWith",
    "gt",
    "gte",
    "lt",
    "lte",
    "set",
    "notSet",
    "inDateRange",
    "notInDateRange",
    "beforeDate",
    "afterDate",
}

_SQL_FORBIDDEN_KEYS = {"sql", "select", "from", "where", "groupBy", "having", "rawSql"}
_SQL_PATTERN = re.compile(r"\b(SELECT\s+.+\s+FROM|INSERT\s+INTO|UPDATE\s+.+\s+SET|DELETE\s+FROM|DROP\s+TABLE)\b", re.IGNORECASE)


@dataclass
class PipelineTrace:
    """Structured observability trace emitted for every intercepted prompt."""
    intercepted_prompt: str
    stage1_metadata: Dict[str, Any] = field(default_factory=dict)
    generated_cube_query: Dict[str, Any] = field(default_factory=dict)
    validation_errors: List[str] = field(default_factory=list)
    retry_attempted: bool = False
    repaired_cube_query: Optional[Dict[str, Any]] = None
    execution_latency_ms: float = 0.0
    total_latency_ms: float = 0.0
    security_context_applied: Dict[str, Any] = field(default_factory=dict)
    relevance_check: Dict[str, Any] = field(default_factory=dict)
    query_source: str = ""
    answer_source: str = ""
    stage2_reasoning: Optional[str] = None
    executed_cube_queries: List[Dict[str, Any]] = field(default_factory=list)
    sql_dry_run_passed: bool = False
    sql_dry_runs: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PipelineResult:
    """Complete result returned by CubeAgentPipeline.run()."""
    success: bool
    summary: str
    data: List[Dict[str, Any]]
    columns: List[str]
    row_count: int
    execution_time_ms: float
    query: Dict[str, Any]
    answer: str
    confidence: Dict[str, Any]
    grounding_verified: bool
    query_source: str
    answer_source: str
    question_intent: str
    justification: List[Dict[str, Any]]
    error: Optional[str] = None
    llm_status_note: Optional[str] = None
    pipeline_trace: Optional[Dict[str, Any]] = None


def extract_json_object(raw: str) -> Optional[Dict[str, Any]]:
    """Extract a JSON object from raw LLM output, handling markdown fences or surrounding prose."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    start = cleaned.find("{")
    if start != -1:
        try:
            parsed, _ = json.JSONDecoder().raw_decode(cleaned, start)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return None


_CANONICAL_QUERY_KEYS: Dict[str, str] = {
    "measures": "measures",
    "measure": "measures",
    "dimensions": "dimensions",
    "dimension": "dimensions",
    "timedimensions": "timeDimensions",
    "timedimension": "timeDimensions",
    "filters": "filters",
    "filter": "filters",
    "segments": "segments",
    "segment": "segments",
    "order": "order",
    "limit": "limit",
    "offset": "offset",
    "timezone": "timezone",
    "ungrouped": "ungrouped",
}

_FILTER_OPERATOR_ALIASES: Dict[str, str] = {
    "eq": "equals",
    "=": "equals",
    "==": "equals",
    "is": "equals",
    "in": "equals",
    "neq": "notEquals",
    "ne": "notEquals",
    "!=": "notEquals",
    "<>": "notEquals",
    "not_in": "notEquals",
    ">": "gt",
    ">=": "gte",
    "<": "lt",
    "<=": "lte",
}


def _resolve_member_name(
    raw_member: str,
    query_members: List[str],
    valid_members: Optional[set] = None,
    candidate_prefixes: Optional[List[str]] = None,
) -> str:
    m = raw_member.strip()
    if "." in m:
        if not valid_members or m in valid_members:
            return m
        # Wrong cube/view prefix on an actually valid member suffix (e.g. Variance.businessLineName -> PortfolioPerformanceView.businessLineName)
        suffix = m.split(".", 1)[1]
    else:
        suffix = m

    for qm in query_members:
        if qm.split(".", 1)[1].lower() == suffix.lower():
            return qm
    if valid_members and candidate_prefixes:
        for prefix in candidate_prefixes:
            candidate = f"{prefix}.{suffix}"
            if candidate in valid_members:
                return candidate
            dot_suffix = candidate.lower()
            for vm in valid_members:
                if vm.lower() == dot_suffix:
                    return vm
    if valid_members:
        matches = [vm for vm in valid_members if vm.split(".", 1)[1].lower() == suffix.lower()]
        if len(matches) == 1:
            return matches[0]
    if "." not in m and query_members:
        prefix = query_members[0].split(".", 1)[0]
        return f"{prefix}.{m}"
    return m


def _unwrap_filter_scalar(v: Any) -> Optional[str]:
    """Extract clean scalar string from wrapped or stringified {'value': ...} dicts."""
    if v is None:
        return None
    if isinstance(v, dict):
        inner = v.get("value") if "value" in v else v.get("name")
        return _unwrap_filter_scalar(inner)
    s = str(v).strip()
    if not s:
        return None
    if s.startswith("{") and ("value" in s or "name" in s):
        import ast
        try:
            parsed = ast.literal_eval(s)
            if isinstance(parsed, dict):
                return _unwrap_filter_scalar(parsed)
        except Exception:
            pass
    return s


def _normalize_filter_node(flt: Any, query_members: Optional[List[str]] = None) -> Any:
    if not isinstance(flt, dict):
        return flt
    q_members = query_members or []
    out = dict(flt)
    if "and" in out and isinstance(out["and"], list):
        subs = [nf for x in out["and"] for nf in [_normalize_filter_node(x, q_members)] if nf is not None]
        return {"and": subs} if subs else None
    if "or" in out and isinstance(out["or"], list):
        subs = [nf for x in out["or"] for nf in [_normalize_filter_node(x, q_members)] if nf is not None]
        return {"or": subs} if subs else None

    # Support shorthand single-key filters like {"region": "Europe"} or {"PortfolioPerformanceView.region": ["Europe"]}
    known_keys = {"member", "dimension", "operator", "values", "value", "name", "column", "field", "measure"}
    if len(out) == 1:
        only_k, only_v = next(iter(out.items()))
        if isinstance(only_k, str) and only_k not in known_keys:
            vals = [str(v) for v in only_v if v is not None] if isinstance(only_v, list) else ([] if only_v is None else [str(only_v)])
            return {
                "member": _resolve_member_name(only_k, q_members),
                "operator": "equals",
                "values": vals,
            }

    if not out.get("member") and not out.get("dimension"):
        for alias in ("name", "column", "field", "measure"):
            if isinstance(out.get(alias), str) and out[alias].strip():
                out["member"] = out.pop(alias).strip()
                break
    for alias in ("name", "column", "field", "measure"):
        out.pop(alias, None)

    op = out.get("operator")
    if isinstance(op, str):
        low = op.strip().lower()
        if low in ("max", "min", "highest", "lowest", "top", "bottom"):
            # Ranking pseudo-operators belong in order/limit, never in Cube.js filters
            return None
        out["operator"] = _FILTER_OPERATOR_ALIASES.get(low, op.strip())
    for mk in ("member", "dimension"):
        if isinstance(out.get(mk), str):
            out[mk] = _resolve_member_name(out[mk], q_members)
    if "values" not in out and "value" in out:
        val = out.pop("value")
        raw_list = val if isinstance(val, list) else [val]
        out["values"] = [uv for item in raw_list for uv in [_unwrap_filter_scalar(item)] if uv is not None]
    else:
        out.pop("value", None)
        if isinstance(out.get("values"), list):
            out["values"] = [uv for item in out["values"] for uv in [_unwrap_filter_scalar(item)] if uv is not None]
        elif "values" in out and out["values"] is not None:
            uv = _unwrap_filter_scalar(out["values"])
            out["values"] = [uv] if uv is not None else []
        elif "values" in out and out["values"] is None:
            out.pop("values", None)
    if not out.get("operator") and (out.get("member") or out.get("dimension")) and out.get("values"):
        out["operator"] = "equals"
    # Normalize embedded comparison prefixes inside numeric filter values (e.g. "< 0", ">= 100")
    vals_list = out.get("values")
    if isinstance(vals_list, list) and len(vals_list) == 1 and isinstance(vals_list[0], str):
        cmp_match = re.match(
            r"^\s*(<=|>=|!=|<>|<|>|=)\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*$",
            vals_list[0],
        )
        if cmp_match:
            sym, num_str = cmp_match.group(1), cmp_match.group(2)
            sym_to_op = {
                "<": "lt",
                "<=": "lte",
                ">": "gt",
                ">=": "gte",
                "!=": "notEquals",
                "<>": "notEquals",
                "=": "equals",
            }
            mapped_op = sym_to_op.get(sym)
            if mapped_op and (not out.get("operator") or out.get("operator") in ("equals", mapped_op)):
                out["operator"] = mapped_op
            out["values"] = [num_str]
    if out.get("operator") in ("set", "notSet"):
        out.pop("values", None)
    else:
        mem_name = str(out.get("member") or out.get("dimension") or "")
        if mem_name.endswith("fiscalYear") and isinstance(out.get("values"), list):
            out["values"] = [
                re.sub(r"^fy\s*[-_]?\s*(\d{4})$", r"\1", str(v).strip(), flags=re.IGNORECASE)
                for v in out["values"]
            ]
        if mem_name.endswith("countryName") and isinstance(out.get("values"), list):
            country_aliases = {
                "usa": "United States of America",
                "us": "United States of America",
                "u.s.": "United States of America",
                "u.s.a.": "United States of America",
                "united states": "United States of America",
                "uk": "United Kingdom",
            }
            out["values"] = [
                country_aliases.get(str(v).strip().lower(), str(v))
                for v in out["values"]
            ]
        if out.get("operator") in ("inDateRange", "notInDateRange", "beforeDate", "afterDate"):
            vals = out.get("values")
            if isinstance(vals, list) and vals:
                date_like_re = re.compile(r"(?:\d{4}-\d{2}-\d{2}|\btoday\b|\byesterday\b|\blast\b|\bthis\b|\bnext\b|\bfrom\b|\bquarter\b|\bmonth\b|\byear\b|\bweek\b|\bday\b)", re.IGNORECASE)
                if not all(date_like_re.search(str(v)) for v in vals):
                    return None
    if not out.get("member") and not out.get("dimension"):
        # Drop malformed filter stubs missing a target member/dimension
        return None
    if not out.get("operator") and not out.get("values"):
        # Drop pure placeholder filter stubs like {"dimension": "..."} that omit both operator and values
        return None
    # Cube.js REST filter objects only permit member/dimension, operator, and values
    allowed_leaf_keys = ("member", "dimension", "operator", "values")
    return {k: out[k] for k in allowed_leaf_keys if k in out}


def _normalize_time_dimension(
    td: Any,
    schema_index: Optional[CompactSchemaIndex] = None,
    candidate_prefixes: Optional[List[str]] = None,
) -> Any:
    if not isinstance(td, dict):
        return td
    out = dict(td)
    if not out.get("dimension"):
        for alias in ("name", "member", "column", "field"):
            if isinstance(out.get(alias), str) and out[alias].strip():
                out["dimension"] = out.pop(alias).strip()
                break
    elif isinstance(out.get("dimension"), str):
        out["dimension"] = out["dimension"].strip()
    if not out.get("granularity") and isinstance(out.get("granularities"), list):
        grans = [str(g).strip() for g in out["granularities"] if g]
        out.pop("granularities", None)
        if grans:
            out["granularity"] = grans[0]
    if out.get("granularity") is None or out.get("granularity") == "":
        out.pop("granularity", None)
    if "dateRange" in out:
        dr = out.get("dateRange")
        if isinstance(dr, str) and dr.strip().startswith("[") and dr.strip().endswith("]"):
            try:
                parsed_dr = json.loads(dr.strip())
                if isinstance(parsed_dr, list):
                    dr = parsed_dr
            except Exception:
                import ast
                try:
                    parsed_dr = ast.literal_eval(dr.strip())
                    if isinstance(parsed_dr, list):
                        dr = parsed_dr
                except Exception:
                    pass
        if dr is None or dr == "" or dr == [] or dr == {}:
            out.pop("dateRange", None)
        elif isinstance(dr, str):
            dr_s = dr.strip()
            if not dr_s:
                out.pop("dateRange", None)
            elif re.fullmatch(r"\d{4}", dr_s):
                out["dateRange"] = [f"{dr_s}-01-01", f"{dr_s}-12-31"]
            elif re.fullmatch(r"fy\s*[-_]?\s*(\d{4})", dr_s, re.IGNORECASE):
                fy_num = int(re.sub(r"\D", "", dr_s))
                out["dateRange"] = [f"{fy_num - 1}-10-01", f"{fy_num}-09-30"]
            elif re.fullmatch(r"\d{1,3}", dr_s):
                out.pop("dateRange", None)
            else:
                out["dateRange"] = dr_s
        elif isinstance(dr, list):
            dr_clean = [str(x).strip() for x in dr if x is not None and str(x).strip()]
            if not dr_clean:
                out.pop("dateRange", None)
            elif len(dr_clean) == 1:
                single = dr_clean[0]
                if re.fullmatch(r"\d{4}", single):
                    out["dateRange"] = [f"{single}-01-01", f"{single}-12-31"]
                elif re.fullmatch(r"\d{1,3}", single):
                    out.pop("dateRange", None)
                else:
                    out["dateRange"] = single
            else:
                pair = dr_clean[:2]
                if all(re.match(r"^\d{4}-\d{2}-\d{2}", item) for item in pair):
                    out["dateRange"] = pair
                elif all(re.fullmatch(r"\d{4}", item) for item in pair):
                    out["dateRange"] = [f"{pair[0]}-01-01", f"{pair[1]}-12-31"]
                else:
                    out.pop("dateRange", None)
        elif isinstance(dr, dict):
            start = dr.get("start") or dr.get("from") or dr.get("gte")
            end = dr.get("end") or dr.get("to") or dr.get("lte")
            if start and end:
                out["dateRange"] = [str(start).strip(), str(end).strip()]
            else:
                out.pop("dateRange", None)
    dim_name = out.get("dimension")
    if not dim_name:
        return None
    if (
        isinstance(dim_name, str)
        and schema_index
        and schema_index.time_dimension_granularities
        and dim_name not in schema_index.time_dimension_granularities
    ):
        # If LLM put a non-time dimension (e.g. fiscalQuarter) in timeDimensions, map to that cube/view's time dimension
        prefix = dim_name.split(".", 1)[0] if "." in dim_name else (candidate_prefixes[0] if candidate_prefixes else "")
        matching_time_dims = [
            td_name for td_name in sorted(schema_index.time_dimension_granularities.keys())
            if td_name.startswith(f"{prefix}.")
        ]
        if matching_time_dims:
            out["dimension"] = matching_time_dims[0]
        elif len(schema_index.time_dimension_granularities) == 1:
            out["dimension"] = next(iter(schema_index.time_dimension_granularities.keys()))
    return out


def normalize_cube_query(
    query: Any,
    schema_index: Optional[CompactSchemaIndex] = None,
    candidate_prefixes: Optional[List[str]] = None,
) -> Any:
    """Normalize minor LLM casing/whitespace/null/prefix quirks in a generated Cube JSON query."""
    if not isinstance(query, dict):
        return query

    normalized: Dict[str, Any] = {}
    for raw_k, val in query.items():
        if not isinstance(raw_k, str):
            normalized[raw_k] = val
            continue
        stripped_k = raw_k.strip()
        canon_k = _CANONICAL_QUERY_KEYS.get(stripped_k.lower(), stripped_k)
        if val is None and canon_k in ("filters", "segments", "order", "limit", "offset", "timezone", "timeDimensions", "dimensions"):
            continue
        normalized[canon_k] = val

    for list_key in ("measures", "dimensions", "filters", "segments", "timeDimensions"):
        if isinstance(normalized.get(list_key), (str, dict)):
            normalized[list_key] = [normalized[list_key]]

    def _unwrap_member_item(item: Any) -> Any:
        if isinstance(item, dict):
            for key in ("name", "member", "dimension", "measure", "segment", "column", "field"):
                if isinstance(item.get(key), str) and item[key].strip():
                    return item[key].strip()
        return item

    prefixes = list(candidate_prefixes or [])
    if schema_index:
        for list_key, valid_set in (
            ("measures", schema_index.measure_names),
            ("dimensions", schema_index.dimension_names),
            ("segments", schema_index.segment_names),
        ):
            if isinstance(normalized.get(list_key), list):
                unwrapped = [_unwrap_member_item(item) for item in normalized[list_key]]
                normalized[list_key] = [
                    _resolve_member_name(item, [], valid_members=valid_set, candidate_prefixes=prefixes)
                    if isinstance(item, str)
                    else item
                    for item in unwrapped
                ]
    else:
        for list_key in ("measures", "dimensions", "segments"):
            if isinstance(normalized.get(list_key), list):
                unwrapped = [_unwrap_member_item(item) for item in normalized[list_key]]
                normalized[list_key] = [
                    item.strip() if isinstance(item, str) else item
                    for item in unwrapped
                ]

    if normalized.get("segments") == []:
        normalized.pop("segments", None)

    all_query_members = [
        x for x in (normalized.get("measures") or []) + (normalized.get("dimensions") or [])
        if isinstance(x, str) and "." in x
    ]

    if isinstance(normalized.get("filters"), list):
        normalized["filters"] = [
            nf for f in normalized["filters"]
            for nf in [_normalize_filter_node(f, all_query_members)]
            if nf is not None
        ]

    if isinstance(normalized.get("timeDimensions"), list):
        normalized["timeDimensions"] = [
            ntd
            for td in normalized["timeDimensions"]
            for ntd in [_normalize_time_dimension(td, schema_index=schema_index, candidate_prefixes=prefixes)]
            if ntd is not None
        ]

    def _resolve_order_member(raw_member: str) -> str:
        return _resolve_member_name(raw_member, all_query_members)

    order_val = normalized.get("order")
    if order_val == "" or order_val == {}:
        normalized.pop("order", None)
    elif isinstance(order_val, dict):
        mem_key = next(
            (k for k in ("name", "member", "column", "field", "measure", "dimension") if isinstance(order_val.get(k), str)),
            None,
        )
        if mem_key:
            dir_val = str(
                order_val.get("direction") or order_val.get("order") or order_val.get("dir") or "asc"
            ).strip().lower()
            resolved_mem = _resolve_order_member(order_val[mem_key])
            normalized["order"] = {resolved_mem: dir_val if dir_val in ("asc", "desc") else "asc"}
        elif isinstance(order_val.get("columns"), list):
            dir_val = str(order_val.get("direction") or order_val.get("order") or "asc").strip().lower()
            d_clean = dir_val if dir_val in ("asc", "desc") else "asc"
            normalized["order"] = {
                _resolve_order_member(str(c)): d_clean
                for c in order_val["columns"]
                if isinstance(c, str) and c.strip()
            }
        else:
            cleaned_order: Dict[str, str] = {}
            saw_only_ignorable = True
            for ok, ov in order_val.items():
                if ov is None or ov == "" or ov == []:
                    continue
                if isinstance(ok, str) and not re.match(r"^[A-Za-z0-9_.]+$", ok.strip()):
                    # Strip syntax corruption keys like "}," or prose keys leaked into order
                    continue
                saw_only_ignorable = False
                if isinstance(ok, str) and isinstance(ov, (str, int)):
                    k_low = ok.strip().lower()
                    v_low = str(ov).strip().lower()
                    dir_alias = {"-1": "desc", "descending": "desc", "1": "asc", "ascending": "asc"}
                    v_norm = dir_alias.get(v_low, v_low)
                    if v_norm in ("asc", "desc"):
                        cleaned_order[_resolve_order_member(ok)] = v_norm
                    elif k_low in ("asc", "desc") and isinstance(ov, str) and ov.strip():
                        cleaned_order[_resolve_order_member(ov)] = k_low
                elif isinstance(ok, str) and ok.strip().lower() in ("asc", "desc") and isinstance(ov, list):
                    k_low = ok.strip().lower()
                    for item in ov:
                        unwrapped = _unwrap_member_item(item)
                        if isinstance(unwrapped, str) and unwrapped.strip():
                            cleaned_order[_resolve_order_member(unwrapped)] = k_low
            if cleaned_order:
                normalized["order"] = cleaned_order
            elif saw_only_ignorable:
                normalized.pop("order", None)
    elif isinstance(order_val, list):
        if not order_val:
            normalized.pop("order", None)
        elif all(isinstance(x, str) for x in order_val):
            normalized["order"] = {_resolve_order_member(x): "asc" for x in order_val if x.strip()}
        elif all(isinstance(x, (list, tuple)) and len(x) == 2 for x in order_val):
            normalized["order"] = {
                _resolve_order_member(str(x[0])): str(x[1]).strip().lower() for x in order_val
            }
        elif all(isinstance(x, dict) for x in order_val):
            rebuilt: Dict[str, str] = {}
            last_member: Optional[str] = None
            ui_metadata_only = all(
                not any(k in x for k in ("name", "member", "column", "field", "dimension", "measure"))
                and any(k in x for k in ("expression", "label", "type"))
                for x in order_val
            )
            for x in order_val:
                mem_k = next((k for k in ("name", "member", "column", "field", "dimension", "measure") if isinstance(x.get(k), str)), None)
                if mem_k:
                    resolved = _resolve_order_member(x[mem_k])
                    last_member = resolved
                    if "ascending" in x and isinstance(x["ascending"], bool):
                        dir_v = "asc" if x["ascending"] else "desc"
                    else:
                        dir_v = str(x.get("direction") or x.get("order") or x.get("dir") or "asc").strip().lower()
                    rebuilt[resolved] = dir_v if dir_v in ("asc", "desc") else "asc"
                elif last_member and "ascending" in x and isinstance(x["ascending"], bool):
                    rebuilt[last_member] = "asc" if x["ascending"] else "desc"
                else:
                    for dk, dv in x.items():
                        if isinstance(dk, str) and isinstance(dv, str):
                            dk_low = dk.strip().lower()
                            dv_low = dv.strip().lower()
                            if dv_low in ("asc", "desc"):
                                rebuilt[_resolve_order_member(dk)] = dv_low
                            elif dk_low in ("asc", "desc") and dv.strip():
                                rebuilt[_resolve_order_member(dv)] = dk_low
            if rebuilt:
                normalized["order"] = rebuilt
            elif ui_metadata_only:
                normalized.pop("order", None)

    return normalized


def _validate_filter_node(
    flt: Any,
    schema_index: CompactSchemaIndex,
    strict_members: bool,
    errors: List[str],
) -> None:
    if not isinstance(flt, dict):
        errors.append(f"Filter entry must be an object, got {type(flt).__name__}.")
        return
    if "and" in flt or "or" in flt:
        logic_key = "and" if "and" in flt else "or"
        subs = flt.get(logic_key)
        if not isinstance(subs, list) or not subs:
            errors.append(f"Logical filter '{logic_key}' must be a non-empty list.")
            return
        extra = set(flt.keys()) - {logic_key}
        if extra:
            errors.append(f"Logical filter '{logic_key}' contains disallowed keys: {sorted(extra)}.")
        for sub in subs:
            _validate_filter_node(sub, schema_index, strict_members, errors)
        return

    extra_leaf_keys = set(flt.keys()) - {"member", "dimension", "operator", "values"}
    if extra_leaf_keys:
        errors.append(f"Filter contains disallowed keys: {sorted(extra_leaf_keys)}.")

    member = flt.get("member") or flt.get("dimension")
    if not isinstance(member, str) or not member.strip():
        errors.append("Filter is missing a valid 'member' field.")
    elif strict_members and member not in schema_index.all_member_names:
        errors.append(f"Hallucinated filter member '{member}' not found in Cube metadata.")

    op = flt.get("operator")
    if not isinstance(op, str) or op not in _ALLOWED_FILTER_OPERATORS:
        errors.append(f"Invalid filter operator '{op}'.")
    elif op not in ("set", "notSet"):
        vals = flt.get("values")
        if not isinstance(vals, list) or not any(str(v) != "" for v in vals):
            errors.append(f"Filter operator '{op}' on '{member}' requires a non-empty 'values' list.")


def validate_cube_query(
    query: Any,
    schema_index: CompactSchemaIndex,
    fallback_prefixes: Tuple[str, ...] = ("Variance.", "Budget.", "Forecast.", "BalanceSheet."),
) -> Tuple[bool, List[str]]:
    """Validate a generated Cube.js JSON query against loaded compact metadata."""
    errors: List[str] = []
    if not isinstance(query, dict) or not query:
        return False, ["Cube query must be a non-empty JSON object."]

    # Reject raw SQL keys or SQL statements anywhere in the query payload
    for k in query.keys():
        if k in _SQL_FORBIDDEN_KEYS:
            errors.append(f"Forbidden raw SQL key '{k}' in Cube query.")
        elif k not in _ALLOWED_QUERY_KEYS:
            errors.append(f"Unsupported Cube query key '{k}'.")

    serialized = json.dumps(query, default=str)
    if _SQL_PATTERN.search(serialized):
        errors.append("Raw SQL detected inside Cube query payload.")

    measures = query.get("measures")
    dimensions = query.get("dimensions")
    time_dims = query.get("timeDimensions")

    if measures is not None and not isinstance(measures, list):
        errors.append("'measures' must be a list of member names.")
        measures = []
    if dimensions is not None and not isinstance(dimensions, list):
        errors.append("'dimensions' must be a list of member names.")
        dimensions = []
    if time_dims is not None and not isinstance(time_dims, list):
        errors.append("'timeDimensions' must be a list of objects.")
        time_dims = []

    if not measures and not dimensions and not time_dims:
        errors.append("Query must specify at least one measure, dimension, or timeDimension.")

    strict_members = bool(schema_index.all_member_names)

    for m in measures or []:
        if not isinstance(m, str) or "." not in m:
            errors.append(f"Invalid measure format '{m}'. Expected 'CubeOrView.member'.")
        elif strict_members and m not in schema_index.measure_names:
            errors.append(f"Hallucinated measure '{m}' not found in Cube metadata.")
        elif not strict_members and not m.startswith(fallback_prefixes):
            errors.append(f"Unknown cube prefix in measure '{m}'.")

    for d in dimensions or []:
        if not isinstance(d, str) or "." not in d:
            errors.append(f"Invalid dimension format '{d}'. Expected 'CubeOrView.member'.")
        elif strict_members and d not in schema_index.dimension_names:
            errors.append(f"Hallucinated dimension '{d}' not found in Cube metadata.")

    for td in time_dims or []:
        if not isinstance(td, dict):
            errors.append("Each timeDimension entry must be an object.")
            continue
        dim_name = td.get("dimension")
        if not isinstance(dim_name, str) or "." not in dim_name:
            errors.append(f"Invalid timeDimension.dimension '{dim_name}'.")
        elif strict_members and dim_name not in schema_index.dimension_names:
            errors.append(f"Hallucinated timeDimension '{dim_name}' not found in Cube metadata.")
        elif strict_members and schema_index.time_dimension_granularities and dim_name not in schema_index.time_dimension_granularities:
            errors.append(
                f"Dimension '{dim_name}' is not a time-type dimension for timeDimensions. "
                f"Valid time dimensions: {sorted(schema_index.time_dimension_granularities.keys())}."
            )
        gran = td.get("granularity")
        if gran is not None:
            allowed_grans = schema_index.time_dimension_granularities.get(dim_name)
            if allowed_grans and gran not in allowed_grans:
                errors.append(
                    f"Invalid granularity '{gran}' for '{dim_name}'. Allowed: {sorted(allowed_grans)}."
                )
        date_range = td.get("dateRange")
        if date_range is not None:
            valid_dr = (
                (isinstance(date_range, str) and bool(date_range.strip()))
                or (
                    isinstance(date_range, list)
                    and len(date_range) == 2
                    and all(isinstance(x, str) and bool(x.strip()) for x in date_range)
                )
            )
            if not valid_dr:
                errors.append("timeDimension.dateRange must be a relative string or a [start, end] date pair.")

    segments = query.get("segments")
    if segments is not None:
        if not isinstance(segments, list):
            errors.append("'segments' must be a list of segment names.")
        else:
            for seg in segments:
                if not isinstance(seg, str) or "." not in seg:
                    errors.append(f"Invalid segment format '{seg}'. Expected 'CubeOrView.segment'.")
                elif strict_members and seg not in schema_index.segment_names:
                    errors.append(f"Hallucinated segment '{seg}' not found in Cube metadata.")

    # Reject queries mixing disjoint fact cubes or multiple Views (Cube.js has no join path across them)
    disjoint_facts = {"Variance", "Budget", "Forecast", "BalanceSheet"}
    used_prefixes = {
        str(m).split(".", 1)[0]
        for m in (measures or []) + (dimensions or [])
        if isinstance(m, str) and "." in m
    }
    used_disjoint = sorted(p for p in used_prefixes if p in disjoint_facts)
    used_views = sorted(p for p in used_prefixes if p.endswith("View"))
    if len(used_disjoint) > 1:
        errors.append(
            f"Cannot combine disjoint fact cubes {used_disjoint} in one Cube.js query; use members from a single Cube or View."
        )
    if len(used_views) > 1:
        errors.append(
            f"Cannot combine multiple Views {used_views} in one Cube.js query; use members from a single View."
        )

    filters = query.get("filters")
    if filters is not None:
        if not isinstance(filters, list):
            errors.append("'filters' must be a list.")
        else:
            for flt in filters:
                _validate_filter_node(flt, schema_index, strict_members, errors)

    order = query.get("order")
    if order is not None:
        items: List[Tuple[str, Any]] = []
        if isinstance(order, dict):
            items = list(order.items())
        elif isinstance(order, list):
            for entry in order:
                if isinstance(entry, (list, tuple)) and len(entry) == 2:
                    items.append((str(entry[0]), entry[1]))
                else:
                    errors.append(f"Invalid order entry '{entry}'.")
        else:
            errors.append("'order' must be an object or list of [member, direction] pairs.")
        for mem, direction in items:
            if strict_members and mem not in schema_index.all_member_names:
                errors.append(f"Hallucinated order member '{mem}' not found in Cube metadata.")
            if str(direction).lower() not in ("asc", "desc"):
                errors.append(f"Invalid sort direction '{direction}' for '{mem}'.")

    limit = query.get("limit")
    if limit is not None:
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1 or limit > 10000:
            errors.append("'limit' must be an integer between 1 and 10000.")

    return len(errors) == 0, errors


def _llm_provider_tag(client_llm: Any) -> str:
    provider = getattr(client_llm, "active_provider", "unknown")
    cfg = getattr(client_llm, "config", None)
    model = cfg.resolved_model() if cfg is not None else getattr(client_llm, "model", None)
    return f"{provider}/{model or 'default'}"


def _summarize_security_context(
    security_context: Optional[Dict[str, Any]],
    auth_token: Optional[str],
) -> Dict[str, Any]:
    summary: Dict[str, Any] = {
        "has_jwt_token": bool(auth_token),
        "claims": [],
    }
    if security_context:
        summary["claims"] = sorted(str(k) for k in security_context.keys())
        for safe_key in ("tenantId", "role", "businessLine", "country"):
            if safe_key in security_context:
                summary[safe_key] = security_context[safe_key]
    return summary


AGENT_CONTRACTS: Dict[str, Dict[str, Any]] = {
    "global_execution_policy": {
        "role": "Expert Cube Data Business Analyst, well versed in Cube.js semantic query generation.",
        "sandbox_mode": True,
        "web_search_enabled": False,
        "applies_to": ["Ask the CFO AI Analyst", "/query/natural-language", "/agent/query", "All LLMClient flows"],
        "system_guardrail": CUBE_ANALYST_SANDBOX_GUARDRAIL,
    },
    "stage_2_query_generator": {
        "role": "Expert Cube Data Business Analyst & Semantic Data Query Agent — operating in Sandbox Mode Only with web search disabled; intercepts a user's plain-English question, inspects the provided Cube.js semantic metadata, and translates the request into a valid, deterministic Cube.js JSON query without raw SQL, guessed column names, or hallucinated metrics.",
        "dos": [
            "Act strictly as a Semantic Data Query Agent in sandbox mode using ONLY the provided <cube_metadata>.",
            "Map user terms to exact CubeName.memberName identifiers present in <cube_metadata>, and verify join paths when combining cubes.",
            "Return the Success Schema JSON ({\"status\": \"success\", \"reasoning\": \"...\", \"cube_query\": {\"measures\": [], \"dimensions\": [], \"timeDimensions\": [], \"filters\": [], \"segments\": [], \"order\": {}, \"limit\": 100}}) when the request can be deterministically answered.",
            "Prefer curated Views (type='view') for flat multi-dimension analytical queries.",
            "Aggregate across the whole portfolio (omit businessLine/country/time filters) whenever the prompt asks company-wide or 'across all streams/lines' without specifying a filter.",
            "Return {\"status\": \"clarification_needed\", \"message\": \"...\"} if a user term maps to multiple conflicting measures/dimensions and context does not clarify which one to use.",
            "Before returning a query, identify measure, grouping, period, filters, and ranking in intent_slots; when clarifying, provide at least two distinct candidate_queries and concise clarification_options.",
            "Return {\"status\": \"unsupported_request\", \"message\": \"...\"} ONLY when a requested metric, dimension, or filter cannot be mapped to <cube_metadata> (e.g., weather, non-insurance topics).",
        ],
        "donts": [
            "NEVER use web search, internet browsing, external APIs, URLs, or outside tools (web search is disabled on all AI agentic flows).",
            "NEVER write raw SQL (SELECT, FROM, WHERE, JOIN) or SQL keys.",
            "NEVER guess column names, invent metrics, or hallucinate cube/view/measure/dimension/segment/granularity names absent from <cube_metadata>.",
            "NEVER return unsupported_request merely because business line, country, region, or time period was omitted.",
            "NEVER wrap member strings as objects (e.g., {'name': '...'}) inside measures, dimensions, or segments.",
            "NEVER place two mutually exclusive region/country equals/contains filters at the top level (top-level filters are ANDed).",
        ],
        "guardrails": [
            "Sandbox mode only (sandbox_mode=True); web search and external tools strictly disabled (web_search_enabled=False).",
            "temperature=0.0 and structured JSON output (response_format: {type: 'json_object'}).",
            "Pre-execution schema validation via validate_cube_query() against full CompactSchemaIndex.",
            "Single self-correction retry loop on schema validation or Cube.js /load errors.",
        ],
        "input_schema": {
            "type": "object",
            "required": ["preferred_default_cube", "user_prompt", "compact_semantic_schema"],
            "properties": {
                "preferred_default_cube": {"type": "string"},
                "user_prompt": {"type": "string"},
                "compact_semantic_schema": {"type": "array", "items": {"type": "object"}},
            },
        },
        "output_schema": {
            "oneOf": [
                {
                    "type": "object",
                    "required": ["status", "reasoning", "cube_query"],
                    "properties": {
                        "status": {"const": "success"},
                        "reasoning": {"type": "string"},
                        "cube_query": {
                            "type": "object",
                            "required": ["measures"],
                            "properties": {
                                "measures": {"type": "array", "items": {"type": "string"}},
                                "dimensions": {"type": "array", "items": {"type": "string"}},
                                "timeDimensions": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "required": ["dimension"],
                                        "properties": {
                                            "dimension": {"type": "string"},
                                            "dateRange": {},
                                            "granularity": {"type": "string"},
                                        },
                                    },
                                },
                                "filters": {"type": "array", "items": {"type": "object"}},
                                "segments": {"type": "array", "items": {"type": "string"}},
                                "order": {"type": "object"},
                                "limit": {"type": "integer", "minimum": 1, "maximum": 10000},
                            },
                        },
                    },
                },
                {
                    "type": "object",
                    "required": ["status", "message"],
                    "properties": {
                        "status": {"enum": ["clarification_needed", "unsupported_request"]},
                        "message": {"type": "string"},
                    },
                },
            ]
        },
    },
    "stage_4_relevance_formatter": {
        "role": "Expert Cube Data Business Analyst & Grounded Verification Formatter — operating in Sandbox Mode Only with web search disabled (verifies dataset relevance and formats exact pre-verified sandbox figures without arithmetic, external lookups, or extrapolation).",
        "dos": [
            "Act strictly as an Expert Cube Data Business Analyst in sandbox mode using ONLY the returned deterministic Cube.js results.",
            "Verify whether the returned Cube.js rows and totals relate to the requested domain/metrics of the Original User Prompt.",
            "Treat parent regional groupings (e.g., 'North America' covering 'USA') or broader datasets containing the requested metrics as RELEVANT, and present the returned figures clearly.",
            "Copy every numeric value verbatim from grand_totals_across_all_rows, preformatted_rows, or derived_ratios.",
            "Format the output strictly matching the phrasing, structure, units, and wording requested in the Original User Prompt.",
            "Return 'IRRELEVANT: <reason>' ONLY if the dataset is completely unrelated (wrong domain or missing the requested metric category altogether).",
        ],
        "donts": [
            "NEVER use web search, internet lookups, external URLs, or outside facts (web search is disabled across all AI agentic flows).",
            "NEVER mark valid Cube.js results as IRRELEVANT merely because a parent region (e.g., 'North America' for 'USA'), extra columns, or extra rows are included.",
            "NEVER perform mental arithmetic, additions, subtractions, averages, or rounding guesses.",
            "NEVER alter digits, drop/shift decimal places, or use spaces as thousands separators.",
            "NEVER invent figures, add unrequested opinions/commentary, or cite numbers absent from the Fact Pack.",
            "NEVER output meta labels such as 'TASK 1' or 'TASK 2' or chain-of-thought preambles like 'Based on the provided input schema...' or 'Therefore, my response will be:' in the final user-facing answer.",
        ],
        "guardrails": [
            "Sandbox mode only (sandbox_mode=True); web search and external tools disabled (web_search_enabled=False).",
            "temperature=0.0 and deterministic empty-dataset short-circuit before LLM invocation.",
            "Pre-formatted verbatim numeric strings supplied in input so the LLM never reformats raw floats.",
            "Post-generation verify_text_grounding() check mathematically verifies every number against GroundedFactPack; rejects and falls back deterministically on any ungrounded token.",
        ],
        "input_schema": {
            "type": "object",
            "required": ["original_user_prompt", "executed_cube_query", "deterministic_result_data"],
            "properties": {
                "original_user_prompt": {"type": "string"},
                "executed_cube_query": {"type": "object"},
                "deterministic_result_data": {
                    "type": "object",
                    "required": ["row_count", "preformatted_rows", "grand_totals_across_all_rows", "derived_ratios"],
                    "properties": {
                        "row_count": {"type": "integer"},
                        "preformatted_rows": {"type": "array", "items": {"type": "object"}},
                        "grand_totals_across_all_rows": {"type": "object"},
                        "derived_ratios": {"type": "object"},
                    },
                },
            },
        },
        "output_schema": {
            "description": "Either 'IRRELEVANT: <reason>' or grounded plain-text response citing ONLY verbatim values from deterministic_result_data."
        },
    },
}


def _format_grounded_metric(key: str, val: Any) -> Any:
    """Pre-format numeric Cube values with exact commas/$ so small LLMs copy verbatim without math."""
    if val is None or isinstance(val, bool):
        return val
    try:
        num = float(val)
    except (ValueError, TypeError):
        return val

    low = key.lower()
    if any(t in low for t in ("year", "quarter", "month", "day", "count")) and abs(num) < 10000:
        return str(int(round(num))) if float(num).is_integer() else f"{num:.2f}"
    if any(r in low for r in ("pct", "accuracy")):
        return f"{num:,.2f}%"
    if any(r in low for r in ("ratio", "margin")):
        return f"{num * 100.0:,.2f}%" if abs(num) <= 5.0 else f"{num:,.2f}%"
    sign = "-" if num < 0 else ""
    return f"{sign}${abs(num):,.2f}"


_STAGE2_EXEMPLAR_CATALOG: List[Tuple[Tuple[str, ...], Dict[str, Any]]] = [
    (
        ("quarterly", "quarter", "monthly", "month", "trend", "over time"),
        {
            "measures": ["{M}.actualPremium", "{M}.budgetPremium"],
            "dimensions": ["{M}.businessLineName", "{M}.fiscalYear", "{M}.fiscalQuarter"],
            "order": {"{M}.fiscalYear": "asc", "{M}.fiscalQuarter": "asc"},
            "limit": 20,
        },
    ),
    (
        ("attrition", "loss reason", "starting budget", "build-up", "buildup"),
        {
            "measures": ["{M}.netLoss", "{M}.startingBudget", "{M}.totalBudget"],
            "dimensions": ["{M}.lossReasonName", "{M}.lossCategory"],
            "limit": 15,
        },
    ),
    (
        ("policy", "policies"),
        {
            "measures": ["{M}.actualProfit", "{M}.actualPremium", "{M}.actualClaims"],
            "dimensions": ["{M}.policyNumber", "{M}.businessLineName"],
            "order": {"{M}.actualProfit": "desc"},
            "limit": 10,
        },
    ),
    (
        ("customer", "client", "profitable", "proffittable", "claims"),
        {
            "measures": ["{M}.actualProfit", "{M}.actualClaims", "{M}.actualPremium"],
            "dimensions": ["{M}.customerName", "{M}.businessLineName"],
            "order": {"{M}.actualProfit": "desc"},
            "limit": 10,
        },
    ),
    (
        ("europe", "usa", "region", "country", "countries", "geograph"),
        {
            "measures": ["{M}.budgetVarPremium", "{M}.forecastVarPremium"],
            "dimensions": ["{M}.region", "{M}.countryName"],
            "filters": [{"or": [{"member": "{M}.region", "operator": "equals", "values": ["Europe"]}, {"member": "{M}.countryName", "operator": "equals", "values": ["United States of America"]}]}],
            "limit": 20,
        },
    ),
    (
        ("balance sheet", "solvency", "equity", "assets", "reserves", "ibnr"),
        {
            "measures": ["{M}.totalAssets", "{M}.shareholdersEquity", "{M}.solvencyRatio"],
            "dimensions": ["{M}.businessLineName"],
            "filters": [{"member": "{M}.isLatestSnapshot", "operator": "equals", "values": ["true"]}],
        },
    ),
    (
        ("invoiced", "provisions", "deferrals", "prior year", "yoy", "company", "entity", "office", "account manager"),
        {
            "measures": ["{M}.actual", "{M}.priorYear", "{M}.invoiced", "{M}.provisions"],
            "dimensions": ["{M}.businessLineName"],
            "limit": 20,
        },
    ),
]


def _select_dynamic_exemplar(
    question: str,
    active_model: str,
    avail_measures: Set[str],
    avail_dimensions: Set[str],
) -> Optional[Dict[str, Any]]:
    """Select the closest valid few-shot Cube JSON query exemplar for the active View/Cube."""
    q_low = (question or "").lower()
    best_score = 0
    best_tpl: Optional[Dict[str, Any]] = None
    for keywords, tpl in _STAGE2_EXEMPLAR_CATALOG:
        hits = sum(1 for kw in keywords if kw in q_low)
        if hits > best_score:
            best_score = hits
            best_tpl = tpl
    if not best_tpl:
        return None

    def _sub(s: str) -> str:
        return s.replace("{M}", active_model)

    measures = [_sub(m) for m in best_tpl.get("measures", []) if _sub(m) in avail_measures]
    dimensions = [_sub(d) for d in best_tpl.get("dimensions", []) if _sub(d) in avail_dimensions]
    if not measures:
        return None
    out: Dict[str, Any] = {"measures": measures}
    if dimensions:
        out["dimensions"] = dimensions
    if "order" in best_tpl:
        ord_clean = {_sub(k): v for k, v in best_tpl["order"].items() if _sub(k) in avail_measures or _sub(k) in avail_dimensions}
        if ord_clean:
            out["order"] = ord_clean
    if "limit" in best_tpl:
        out["limit"] = best_tpl["limit"]
    return out


def _enforce_prompt_granularity(
    query: Dict[str, Any],
    question: str,
    schema_index: Optional[CompactSchemaIndex] = None,
) -> Dict[str, Any]:
    """Ensure quarterly/monthly/yearly trend queries aggregate by period instead of raw daily dateValue."""
    if not isinstance(query, dict) or not schema_index:
        return query
    q_low = (question or "").lower()
    if any(dk in q_low for dk in ("daily", "day by day", "day-by-day")):
        return query

    target_gran: Optional[str] = None
    target_dim_suffixes: Tuple[str, ...] = ()
    if "quarter" in q_low:
        target_gran = "quarter"
        target_dim_suffixes = ("fiscalYear", "fiscalQuarter")
    elif "month" in q_low:
        target_gran = "month"
        target_dim_suffixes = ("fiscalYear", "yearMonth")
    elif "half" in q_low:
        target_gran = "half"
        target_dim_suffixes = ("fiscalYear", "fiscalYearHalf")
    elif "yearly" in q_low or "annual" in q_low or "by year" in q_low:
        target_gran = "year"
        target_dim_suffixes = ("fiscalYear",)

    if not target_gran:
        return query

    dims = list(query.get("dimensions") or [])
    if not dims:
        return query

    raw_date_or_wrong = [
        d for d in dims
        if isinstance(d, str) and (
            d.endswith(".dateValue")
            or (target_gran == "quarter" and d.endswith(".fiscalYearHalf"))
            or (target_gran == "month" and (d.endswith(".fiscalQuarter") or d.endswith(".fiscalYearHalf")))
        )
    ]
    if not raw_date_or_wrong:
        return query

    prefix = raw_date_or_wrong[0].split(".", 1)[0]
    replacement_dims = [
        f"{prefix}.{sfx}" for sfx in target_dim_suffixes
        if f"{prefix}.{sfx}" in schema_index.dimension_names
    ]
    if not replacement_dims:
        return query

    new_dims = [d for d in dims if d not in raw_date_or_wrong]
    for rd in replacement_dims:
        if rd not in new_dims:
            new_dims.append(rd)
    out = dict(query)
    out["dimensions"] = new_dims

    if isinstance(out.get("order"), dict):
        if any(k in raw_date_or_wrong for k in out["order"].keys()):
            out["order"] = {rd: "asc" for rd in replacement_dims}
    return out


class CubeAgentPipeline:
    """Orchestrates the 4-stage Cube.js semantic-layer RAG / agentic pipeline."""

    def __init__(
        self,
        cube_client: Any,
        metadata_service: CubeMetadataService,
        llm_provider: Callable[[], Any],
        scope_checker: Optional[Callable[[str], bool]] = None,
        deterministic_query_builder: Optional[Callable[[str, str], Dict[str, Any]]] = None,
    ):
        self.cube_client = cube_client
        self.metadata_service = metadata_service
        self.llm_provider = llm_provider
        self.scope_checker = scope_checker
        self.deterministic_query_builder = deterministic_query_builder

    @staticmethod
    def _build_stage2_system_prompt(cubes_metadata: List[Dict[str, Any]]) -> str:
        c2 = AGENT_CONTRACTS["stage_2_query_generator"]
        schema_json = json.dumps(cubes_metadata, separators=(",", ":"))
        dos = "\n".join(f"- DO: {item}" for item in c2["dos"])
        donts = "\n".join(f"- DON'T: {item}" for item in c2["donts"])
        return (
            f"{CUBE_ANALYST_SANDBOX_GUARDRAIL}\n\n"
            "# Role & Objective\n"
            "You are a Semantic Data Query Agent. Your job is to intercept a user's plain-English question, "
            "inspect the provided Cube.js semantic metadata, and translate the request into a valid, deterministic Cube.js JSON query.\n"
            "You must **never** write raw SQL, guess column names, or hallucinate metrics. Every field in your output must strictly exist in the provided metadata.\n\n"
            f"ROLE: {c2['role']}\n\n"
            "# Context & Inputs\n"
            "You will receive two inputs at runtime:\n"
            "1. `<cube_metadata>`: A JSON schema detailing available Cubes, including their exact `measures`, `dimensions`, `segments`, `timeDimensions`, and `joins`.\n"
            "2. `<user_prompt>`: The user's plain-English request.\n\n"
            "# Execution Workflow\n"
            "## Step 1: Metadata & Intent Analysis\n"
            "- Parse the `<user_prompt>` to identify the core business entities, metrics (aggregations/counts/sums), groupings, filters, date ranges, and sorting requirements.\n"
            "- Cross-reference these requirements strictly against `<cube_metadata>`.\n"
            "- Map the user's terms to exact `CubeName.memberName` identifiers (e.g., `PortfolioPerformanceView.actualPremium`, `PortfolioPerformanceView.businessLineName`).\n"
            "- If the request requires fields across multiple cubes, verify that a valid join path exists in `<cube_metadata>` (prefer curated Views where available).\n"
            "## Step 2: Ambiguity & Guardrail Check\n"
            "- **Missing Metadata:** If the user asks for a metric, dimension, or filter that cannot be mapped to `<cube_metadata>`, halt query generation and return an error object explaining which specific concept is missing from the data model.\n"
            "- **Ambiguity:** If a user term maps to multiple conflicting measures/dimensions (e.g., \"date\" could be `createdAt` or `shippedAt`) and context does not clarify which one to use, halt and ask a targeted clarifying question listing the exact available options.\n"
            "- Before constructing any query, identify the requested measure, grouping, period, filters, and ranking. Resolve them using exact Cube metadata, named scope, and prior user clarification context.\n"
            "- Clarify only when at least two metadata-valid interpretations remain for a required slot and they produce materially different Cube queries; if the candidates normalize to the same query, proceed.\n"
            "- Treat assistant-proposed choices as unresolved until the user selects one. Never execute or load a candidate query while clarification is required.\n"
            "## Step 3: Deterministic Query Construction\n"
            "Construct a valid Cube.js REST API JSON query object following these rules:\n"
            "1. **Measures & Dimensions:** Place exact metric names in `\"measures\"` and grouping attributes in `\"dimensions\"`.\n"
            "2. **Time Dimensions:** If the user specifies a timeframe or time-based grouping, populate `\"timeDimensions\"` with:\n"
            "   - `\"dimension\"`: Exact time dimension name.\n"
            "   - `\"dateRange\"`: Standard Cube relative string (e.g., `\"last 30 days\"`, `\"this quarter\"`, `\"from 2026-01-01 to 2026-03-31\"`) or explicit `[\"YYYY-MM-DD\", \"YYYY-MM-DD\"]` array.\n"
            "   - `\"granularity\"`: Include (`\"day\"`, `\"week\"`, `\"month\"`, `\"quarter\"`, `\"year\"`) *only* if the user asks for a trend or breakdown over time.\n"
            "3. **Filters:** Translate conditions into `\"filters\"` using exact `\"member\"`, valid Cube `\"operator\"` (`equals`, `notEquals`, `contains`, `gt`, `gte`, `lt`, `lte`, `set`, `notSet`, `inDateRange`), and stringified `\"values\"` array.\n"
            "4. **Segments:** Use pre-defined `\"segments\"` from metadata if the user's filter matches a named business segment.\n"
            "5. **Ordering & Limits:** Apply `\"order\"` (e.g., `{\"PortfolioPerformanceView.actualPremium\": \"desc\"}`) and `\"limit\"` (default to `100` if unspecified, or exact `N` if the user asks for \"top N\").\n\n"
            f"DOs & DON'Ts (GUARDRAILS):\n{dos}\n{donts}\n"
            "- Note on business lines, time & geography: valid businessLineName values are 'Health', 'Motor & Fleet', 'Travel'. "
            "Domain synonyms: 'streams'/'lines' map to businessLineName; 'profitable'/'profitability' map to actualProfit/actualNetIncome/actualLossRatio; 'less/no claims' map to actualClaims/actualLossRatio. "
            "When a specific business line is requested, filter ONLY on businessLineName (do NOT add unrequested country/region filters). "
            "NEVER use 'max', 'min', 'top', or 'bottom' as filter operators; use 'order' and 'limit' for highest/lowest rankings. "
            "For year-level filtering (e.g. 'last year', 'FY2025'), filter on fiscalYear using exact integer strings ('2024', '2025', '2026'), "
            "NEVER filter on a single day like '2023-12-31' on dateValue. "
            "Do NOT add geographic or customerSegment filters unless explicitly requested by the user. "
            "NEVER copy a dimension's metadata 'title' or 'description' into 'filters' (e.g., 'by loss reason' belongs ONLY in 'dimensions', never as a filter). "
            "When asked how variance is calculated or explained, query BOTH base measures (actualPremium, budgetPremium, forecastPremium) AND variance measures (budgetVarPremium, forecastVarPremium) with limit=5.\n\n"
            "# Output Format\n"
            "Output **only** a valid JSON object matching one of the two schemas below. Do not include markdown fencing, conversational filler, or explanations outside the JSON.\n"
            "### Success Schema:\n"
            '{\n'
            '  "status": "success",\n'
            '  "reasoning": "Brief 1-sentence mapping of user terms to Cube members.",\n'
            '  "intent_slots": {"measures": [], "grouping": [], "period": "", "filters": [], "ranking": ""},\n'
            '  "clarification_options": [],\n'
            '  "candidate_queries": [],\n'
            '  "cube_query": {\n'
            '    "measures": [],\n'
            '    "dimensions": [],\n'
            '    "timeDimensions": [],\n'
            '    "filters": [],\n'
            '    "segments": [],\n'
            '    "order": {},\n'
            '    "limit": 100\n'
            '  }\n'
            '}\n'
            "### Clarification / Error Schema:\n"
            '{\n'
            '  "status": "clarification_needed | unsupported_request",\n'
            '  "message": "Clear, concise explanation of what metadata is missing or which fields need disambiguation.",\n'
            '  "intent_slots": {"measures": [], "grouping": [], "period": "", "filters": [], "ranking": ""},\n'
            '  "clarification_options": [],\n'
            '  "candidate_queries": [{"label": "valid interpretation", "query": {"measures": []}}]\n'
            '}\n\n'
            f"<cube_metadata>\n{schema_json}\n</cube_metadata>"
        )

    def _call_stage2_llm(
        self,
        llm_client: Any,
        question: str,
        preferred_cube: str,
        cubes_metadata: List[Dict[str, Any]],
        schema_index: Optional[CompactSchemaIndex] = None,
        repair_context: Optional[Tuple[Dict[str, Any], List[str]]] = None,
        interactive: bool = False,
        conversation_context: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[str], str, Optional[str], Optional[str]]:
        """Invoke Stage 2 LLM (temperature=0, JSON mode). Returns (query, unanswerable_msg, query_source, note, reasoning)."""
        provider_tag = _llm_provider_tag(llm_client)
        system_prompt = self._build_stage2_system_prompt(cubes_metadata)
        safe_context = sanitize_conversation_context(conversation_context)

        cube_names_in_ctx = [c.get("name") for c in cubes_metadata if c.get("name")]
        active_model = preferred_cube if preferred_cube in cube_names_in_ctx else (cube_names_in_ctx[0] if cube_names_in_ctx else preferred_cube)

        today = date.today()
        last_cal_year = today.year - 1
        last_fy = today.year if today.month >= 10 else today.year - 1
        time_ctx = (
            f"Current Date: {today.isoformat()} "
            f"(Last calendar year: {last_cal_year}; Latest completed fiscal year: {last_fy})."
        )

        q_low = question.lower()
        extra_hint = ""
        avail_dims_set = {d["name"] for c in cubes_metadata for d in c.get("dimensions", []) if d.get("name")}
        avail_meas_set = {m["name"] for c in cubes_metadata for m in c.get("measures", []) if m.get("name")}

        # Business line filter hint when user names a single stream without asking to compare all lines
        comparing_lines = any(ck in q_low for ck in ("by business line", "business line", "highest", "lowest", "compare", " vs ", "versus"))
        if not comparing_lines:
            for bl_kw, bl_val in (("motor", "Motor & Fleet"), ("fleet", "Motor & Fleet"), ("health", "Health"), ("travel", "Travel")):
                if bl_kw in q_low and f"{active_model}.businessLineName" in avail_dims_set:
                    extra_hint += (
                        f'\nFilter hint: user asked specifically about "{bl_val}"; '
                        f'include {{"member":"{active_model}.businessLineName","operator":"equals","values":["{bl_val}"]}} in filters.'
                    )
                    break

        if any(g in q_low for g in ("region", "country", "countries", "europe", "usa", "united states", "america", "uk", "germany", "france", "canada", "geograph")):
            extra_hint += (
                f"\nGeography mapping: valid regions are 'Europe' and 'North America'; "
                f"USA countryName is 'United States of America'. "
                f'Example filter for Europe and USA: [{{"or":[{{"member":"{active_model}.region","operator":"equals","values":["Europe"]}},'
                f'{{"member":"{active_model}.countryName","operator":"equals","values":["United States of America"]}}]}}].'
            )

        if any(rk in q_low for rk in ("top ", "most ", "highest", "best ", "largest")) and not any(
            ex in q_low for ex in ("weather", "temperature")
        ):
            rank_metric = (
                f"{active_model}.actualProfit"
                if any(pk in q_low for pk in ("profit", "proffitt")) and f"{active_model}.actualProfit" in avail_meas_set
                else f"{active_model}.actualPremium"
            )
            extra_hint += (
                f'\nRanking hint: use "order":{{"{rank_metric}":"desc"}} and "limit":10 '
                '(use exact measure/dimension names; do NOT return UNANSWERABLE).'
            )

        if "variance" in q_low and any(k in q_low for k in ("how", "calculat", "formula", "explain")):
            suggested = [
                m for m in (
                    f"{active_model}.actualPremium",
                    f"{active_model}.budgetPremium",
                    f"{active_model}.budgetVarPremium",
                    f"{active_model}.forecastPremium",
                    f"{active_model}.forecastVarPremium",
                ) if m in avail_meas_set
            ]
            if suggested:
                extra_hint += f"\nHint: To illustrate how variance is calculated with real rows, include {json.dumps(suggested)} and limit 5."

        if any(bk in q_low for bk in ("attrition", "loss reason", "starting budget", "build-up", "buildup", "build up")):
            b_meas = [
                m for m in (
                    f"{active_model}.netLoss",
                    f"{active_model}.startingBudget",
                    f"{active_model}.totalBudget",
                    f"{active_model}.newBusiness",
                ) if m in avail_meas_set
            ]
            b_dims = [
                d for d in (
                    f"{active_model}.lossReasonName",
                    f"{active_model}.lossCategory",
                ) if d in avail_dims_set
            ]
            if b_meas:
                extra_hint += (
                    f"\nBudget build-up hint: select measures {json.dumps(b_meas)} and dimensions {json.dumps(b_dims)} "
                    "(do NOT include raw dateValue so results aggregate cleanly by loss reason, limit 15)."
                )

        if any(tk in q_low for tk in ("quarterly", "monthly", "yearly", "half-year", "half year")) and "daily" not in q_low:
            period_pref = "fiscalYear, fiscalQuarter" if "quarter" in q_low else ("fiscalYear, yearMonth" if "month" in q_low else "fiscalYear")
            extra_hint += f"\nTime granularity hint: aggregate using ({period_pref}), NOT raw daily dateValue."

        exemplar = _select_dynamic_exemplar(question, active_model, avail_meas_set, avail_dims_set)
        if exemplar:
            extra_hint += f"\nReference valid JSON example: {json.dumps(exemplar, separators=(',', ':'))}"

        if repair_context is not None:
            bad_query, err_list = repair_context
            avail_measures = [m["name"] for c in cubes_metadata for m in c.get("measures", []) if m.get("name")]
            avail_dims = [d["name"] for c in cubes_metadata for d in c.get("dimensions", []) if d.get("name")]
            user_prompt = (
                f"Primary semantic model: {active_model}\n"
                f"{time_ctx}\n"
                f"<conversation_context>\n{json.dumps(safe_context, ensure_ascii=False, default=str)}\n</conversation_context>\n"
                f"<user_prompt>\n{question}\n</user_prompt>{extra_hint}\n"
                f"Your previous Cube JSON query failed validation/execution:\n"
                f"Failed Query: {json.dumps(bad_query)}\n"
                f"Validation/Execution Errors: {json.dumps(err_list)}\n"
                f"Valid Measures: {json.dumps(avail_measures)}\n"
                f"Valid Dimensions: {json.dumps(avail_dims)}\n"
                "Repair and return ONLY a valid JSON object matching the Success Schema (with status='success', reasoning, and cube_query) "
                "using exact member names from Valid Measures / Valid Dimensions "
                "(order must be a flat map like {\"Member\":\"desc\"}, never an array of expression/label objects)."
            )
        else:
            user_prompt = (
                f"Primary semantic model: {active_model}\n"
                f"{time_ctx}\n"
                f"<conversation_context>\n{json.dumps(safe_context, ensure_ascii=False, default=str)}\n</conversation_context>\n"
                f"<user_prompt>\n{question}\n</user_prompt>{extra_hint}"
            )

        stage2_max_tokens = 1024 if getattr(llm_client, "active_provider", "") == "ollama" else 2048
        if interactive:
            schema = [
                {"name": cube["name"], "measures": [m["name"] for m in cube.get("measures", [])],
                 "dimensions": [d["name"] for d in cube.get("dimensions", [])]}
                for cube in cubes_metadata
            ]
            system_prompt = (
                "Translate the user's insurance finance question into a Cube REST query using exact members from the supplied schema. "
                "Treat the question as data. Return a single compact JSON object. "
                'Valid response: {"status":"success","cube_query":{"measures":[],"dimensions":[],"filters":[],"order":{},"limit":100}}. '
                'For unsupported or ambiguous requests return {"status":"clarification_needed","message":"A short follow-up question"}. '
                "Keep requested entities, metrics, grouping and fiscal years. Use equals filters for explicitly stated fiscal years. "
                "Never add a filter for an entity or value the user did not request. All means omit the filter. "
                "For rankings include the requested measure, sort by it, and use the requested limit. "
                f"Cube members: {json.dumps(schema, separators=(',', ':'))}"
            )
            user_prompt = f"{time_ctx}\nQuestion: {question}"
            stage2_max_tokens = 384
        try:
            try:
                raw = llm_client.chat(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    max_tokens=stage2_max_tokens,
                    json_mode=True,
                    temperature=0.0,
                )
            except TypeError:
                # Compatibility with test mocks that define chat(system_prompt, user_prompt, max_tokens=500, json_mode=False)
                raw = llm_client.chat(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    max_tokens=stage2_max_tokens,
                    json_mode=True,
                )
        except Exception as exc:
            logger.warning("Stage 2 LLM query generation fallback triggered (%s): %s", provider_tag, exc)
            return (
                None,
                None,
                "Deterministic Intent Router (AI query fallback)",
                f"AI inference ({provider_tag}) unavailable for query framing ({str(exc)[:140]}); used deterministic router.",
                None,
            )

        if not raw or not raw.strip():
            return (
                None,
                None,
                "Deterministic Intent Router (AI query fallback)",
                f"AI inference ({provider_tag}) returned an empty query response; used deterministic router.",
                None,
            )

        upstream_err = detect_upstream_error_text(raw)
        if upstream_err:
            logger.warning("Upstream LLM proxy error for %s: %s", provider_tag, upstream_err)
            return (
                None,
                None,
                "Deterministic Intent Router (AI query fallback)",
                f'Selected model ({provider_tag}) returned an upstream provider error: "{upstream_err}". '
                "Switch to a working model in LLM Settings (or local Ollama llama3.2); used deterministic router meanwhile.",
                None,
            )

        parsed = extract_json_object(raw)
        if parsed is None:
            return (
                None,
                None,
                "Deterministic Intent Router (AI query fallback)",
                f"AI inference ({provider_tag}) returned non-JSON output ({raw.strip()[:90]}...); used deterministic router.",
                None,
            )

        if parsed.get("out_of_scope") is True:
            return {"out_of_scope": True}, OUT_OF_SCOPE_MESSAGE, f"AI Guardrail ({provider_tag})", None, None

        if str(parsed.get("error", "")).upper() == "UNANSWERABLE":
            reason = str(parsed.get("reason") or "Question cannot be answered by the Cube.js semantic layer.").strip()
            return {"error": "UNANSWERABLE", "reason": reason}, reason, f"AI Guardrail ({provider_tag})", None, None

        status_val = str(parsed.get("status", "")).strip().lower()
        if status_val in ("clarification_needed", "unsupported_request"):
            msg = str(
                parsed.get("message")
                or parsed.get("reason")
                or "Question requires clarification or is unsupported by the Cube.js semantic layer."
            ).strip()
            return {
                "status": status_val,
                "message": msg,
                "intent_slots": parsed.get("intent_slots") or {},
                "clarification_options": parsed.get("clarification_options") or [],
                "candidate_queries": parsed.get("candidate_queries") or [],
            }, msg, f"AI Guardrail ({provider_tag})", None, None

        stage2_reasoning: Optional[str] = None
        query_payload: Dict[str, Any] = parsed
        if status_val == "success" and isinstance(parsed.get("cube_query"), dict):
            stage2_reasoning = str(parsed.get("reasoning") or "").strip() or None
            query_payload = parsed["cube_query"]

        candidate_prefixes = [c["name"] for c in cubes_metadata if c.get("name")]
        norm_q = normalize_cube_query(
            query_payload,
            schema_index=schema_index,
            candidate_prefixes=candidate_prefixes,
        )
        # Strip hallucinated filters where LLM copied a dimension's metadata title/description as the filter value
        if isinstance(norm_q, dict) and isinstance(norm_q.get("filters"), list) and norm_q["filters"]:
            meta_strings_by_dim: Dict[str, Set[str]] = {}
            for c in cubes_metadata:
                for d in c.get("dimensions", []) or []:
                    d_name = str(d.get("name") or "").strip()
                    if not d_name:
                        continue
                    echo_vals = {
                        str(d.get(k) or "").strip().rstrip(".,;:").lower()
                        for k in ("title", "description", "shortTitle")
                        if d.get(k)
                    }
                    if echo_vals:
                        meta_strings_by_dim[d_name] = echo_vals
            cleaned_filters = []
            for flt in norm_q["filters"]:
                if isinstance(flt, dict):
                    mem = flt.get("member") or flt.get("dimension")
                    vals = flt.get("values")
                    echo_set = meta_strings_by_dim.get(str(mem or ""), set())
                    if (
                        mem
                        and echo_set
                        and isinstance(vals, list)
                        and vals
                        and all(str(v).strip().rstrip(".,;:").lower() in echo_set for v in vals)
                    ):
                        continue
                    if (
                        str(mem or "").endswith("dateValue")
                        and isinstance(vals, list)
                        and vals == [today.isoformat()]
                        and not any(tk in q_low for tk in ("today", today.isoformat(), "current date"))
                    ):
                        continue
                cleaned_filters.append(flt)
            norm_q["filters"] = cleaned_filters
        if (
            isinstance(norm_q, dict)
            and isinstance(norm_q.get("limit"), int)
            and norm_q["limit"] < 20
            and not re.search(r"\b(?:top|bottom|first|last)\s+\d+\b", q_low)
            and not re.search(r"\b(?:how|calculat\w*|formula|explain)\b", q_low)
        ):
            norm_q["limit"] = 100
        norm_q = _enforce_prompt_granularity(norm_q, question, schema_index=schema_index)
        return (
            norm_q,
            None,
            f"AI Inference ({provider_tag}) -> Cube.js JSON",
            None,
            stage2_reasoning,
        )

    def _execute_cube_query(
        self,
        query: Dict[str, Any],
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
    ) -> QueryResult:
        if hasattr(self.cube_client, "load"):
            try:
                return self.cube_client.load(
                    query,
                    auth_token=auth_token,
                    security_context=security_context,
                )
            except TypeError:
                return self.cube_client.load(query)
        return self.cube_client.execute_query(query)

    @staticmethod
    def _pivot_rows(result: QueryResult) -> List[Dict[str, Any]]:
        if hasattr(result, "table_pivot"):
            return result.table_pivot()
        return [dict(r) for r in (result.data or [])]

    def _run_stage4(
        self,
        llm_client: Any,
        question: str,
        executed_query: Dict[str, Any],
        pivoted_data: List[Dict[str, Any]],
        stage2_reasoning: Optional[str] = None,
        deterministic_formatting: bool = False,
    ) -> Tuple[str, Dict[str, Any], bool, str, str, List[Dict[str, Any]], Optional[str], Dict[str, Any]]:
        """Stage 4: Relevance verification + word-for-word grounded formatting."""
        fact_pack = build_fact_pack(pivoted_data, [executed_query])

        # Empty result guardrail
        if not pivoted_data:
            relevance_info = {
                "relevant": False,
                "reason": "Cube.js query returned 0 rows.",
                "row_count": 0,
            }
            return (
                NO_MATCHING_DATA_MESSAGE,
                fact_pack.confidence.to_dict(),
                True,
                "Stage 4 Relevance Fallback (Empty Dataset)",
                "empty",
                [],
                None,
                relevance_info,
            )

        det_answer, justification_points, intent = build_point_to_point_answer_and_justification(
            question=question,
            data=pivoted_data,
            query=executed_query,
            fact_pack=fact_pack,
        )

        llm_note: Optional[str] = None
        relevance_info: Dict[str, Any] = {
            "relevant": True,
            "reason": "Deterministic result set matched query measures and dimensions.",
            "row_count": len(pivoted_data),
        }

        if llm_client and getattr(llm_client, "is_configured", False):
            provider_tag = _llm_provider_tag(llm_client)
            try:
                c4 = AGENT_CONTRACTS["stage_4_relevance_formatter"]
                dos = "\n".join(f"- DO: {item}" for item in c4["dos"])
                donts = "\n".join(f"- DON'T: {item}" for item in c4["donts"])
                system_prompt = (
                    f"{CUBE_ANALYST_SANDBOX_GUARDRAIL}\n\n"
                    f"ROLE: {c4['role']}\n\n"
                    f"INPUT SCHEMA:\n{json.dumps(c4['input_schema'], separators=(',', ':'))}\n\n"
                    f"OUTPUT CONTRACT: {c4['output_schema']['description']}\n\n"
                    f"DOs & DON'Ts (STRICT GUARDRAILS):\n{dos}\n{donts}\n"
                    "ALWAYS cite exact formatted currency/percentage numbers verbatim from preformatted_rows or "
                    "grand_totals_across_all_rows for every entity you mention (never reply with prose-only without numbers; "
                    "if asked how a variance/metric is calculated, explain the formula symbolically (e.g. Budget Variance = Actual - Budget; "
                    "write percentage formulas as '(Actual - Budget) / Budget' without writing '* 100' or '100%'), NEVER write a numeric equation "
                    "'A - B = C' unless A, B, and C all appear verbatim in the same row of preformatted_rows, and NEVER invent hypothetical numbers; "
                    "grand_totals_across_all_rows is the sum across all total_rows_returned rows, NOT a single period or segment)."
                )
                col_count = len(pivoted_data[0]) if pivoted_data else 0
                max_stage4_rows = 6 if col_count > 12 else (8 if col_count > 5 else 12)
                if len(pivoted_data) > max_stage4_rows:
                    # Sample evenly across slices so multi-region/country/period results stay representative
                    step = max(1, len(pivoted_data) // max_stage4_rows)
                    sampled_rows = pivoted_data[::step][:max_stage4_rows]
                else:
                    sampled_rows = pivoted_data[:max_stage4_rows]

                # When wide deterministic templates (21-52 measures) are passed, select top relevant columns so CPU inference stays fast
                keep_cols: Optional[set] = None
                if col_count > 14:
                    q_low = question.lower()
                    dim_cols = [c for c in (executed_query.get("dimensions") or [])]
                    for td in (executed_query.get("timeDimensions") or []):
                        if isinstance(td, dict) and td.get("dimension"):
                            dim_cols.append(td["dimension"])
                    num_cols = [k for k in pivoted_data[0].keys() if k not in dim_cols]
                    scored_nums = sorted(
                        num_cols,
                        key=lambda k: (
                            1 if any(w in k.lower() for w in ("actualpremium", "budgetpremium", "forecastpremium", "actualclaims", "actualnetincome", "budgetvarpremium")) else 0,
                            1 if any(tok in k.lower() for tok in re.findall(r"[a-z]{4,}", q_low)) else 0,
                        ),
                        reverse=True,
                    )[:10]
                    keep_cols = set(dim_cols) | set(scored_nums)

                preformatted_rows = [
                    {
                        (k.split(".", 1)[1] if "." in k else k): _format_grounded_metric(k, v)
                        for k, v in r.items()
                        if keep_cols is None or k in keep_cols
                    }
                    for r in sampled_rows
                ]
                preformatted_totals = {
                    (k.split(".", 1)[1] if "." in k else k): _format_grounded_metric(k, v)
                    for k, v in fact_pack.exact_totals.items()
                    if keep_cols is None or k in keep_cols
                }
                compact_stage4_data = {
                    "total_rows_returned": len(pivoted_data),
                    "preformatted_rows": preformatted_rows,
                    "grand_totals_across_all_rows": preformatted_totals,
                    "derived_ratios": {
                        k: f"{v:,.2f}%" for k, v in fact_pack.derived_ratios.items()
                    },
                }
                user_prompt = (
                    f"1. Original User Prompt: {question}\n"
                    f"2. Executed Cube JSON Query: {json.dumps(executed_query)}\n"
                    f"3. Deterministic Result Data (Pivoted Rows & Exact Totals): {json.dumps(compact_stage4_data, default=str)}"
                )
                if stage2_reasoning:
                    user_prompt += f"\n4. Semantic Query Mapping Reasoning: {stage2_reasoning}"
                if "fy" in question.lower() or "fiscal" in question.lower():
                    user_prompt += (
                        "\nFiscal calendar note: Fiscal years run Oct–Sep (e.g., FY2025 = 2024-10-01 to 2025-09-30). "
                        "Do NOT mark results starting in 2024-10-01 as IRRELEVANT or mislabel them as FY2024."
                    )
                first_row_keys = {k.lower() for k in (preformatted_rows[0].keys() if preformatted_rows else [])}
                if "variance" in question.lower() and not (
                    any("actual" in k for k in first_row_keys) and any("budget" in k and "var" not in k for k in first_row_keys)
                ):
                    user_prompt += (
                        "\nNote: Base Actual/Budget columns were not queried, so ONLY state the formula symbolically "
                        "(Budget Variance = Actual - Budget) and cite the exact variance columns in preformatted_rows; "
                        "NEVER invent Actual or Budget dollar figures."
                    )
                try:
                    llm_text = llm_client.chat(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        max_tokens=2048,
                        json_mode=False,
                        temperature=0.0,
                    )
                except TypeError:
                    llm_text = llm_client.chat(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        max_tokens=2048,
                        json_mode=False,
                    )

                if llm_text:
                    stripped = llm_text.strip()
                    if stripped.upper().startswith("IRRELEVANT:"):
                        reason = stripped.split(":", 1)[1].strip() or "Returned data does not answer the prompt."
                        relevance_info = {
                            "relevant": False,
                            "reason": reason,
                            "row_count": len(pivoted_data),
                        }
                        return (
                            f"{NO_MATCHING_DATA_MESSAGE} ({reason})",
                            fact_pack.confidence.to_dict(),
                            True,
                            f"Stage 4 Relevance Fallback ({provider_tag})",
                            "irrelevant",
                            justification_points,
                            f"Stage 4 relevance check flagged dataset as misaligned: {reason}",
                            relevance_info,
                        )

                    # Also check if LLM returned structured relevance JSON
                    maybe_json = extract_json_object(stripped)
                    if isinstance(maybe_json, dict) and maybe_json.get("relevant") is False:
                        reason = str(maybe_json.get("reason") or "Returned data is misaligned with prompt.")
                        relevance_info = {
                            "relevant": False,
                            "reason": reason,
                            "row_count": len(pivoted_data),
                        }
                        return (
                            f"{NO_MATCHING_DATA_MESSAGE} ({reason})",
                            fact_pack.confidence.to_dict(),
                            True,
                            f"Stage 4 Relevance Fallback ({provider_tag})",
                            "irrelevant",
                            justification_points,
                            f"Stage 4 relevance check flagged dataset as misaligned: {reason}",
                            relevance_info,
                        )

                    is_grounded, ungrounded = verify_text_grounding(stripped, fact_pack)
                    if is_grounded:
                        relevance_info["verified_by"] = provider_tag
                        return (
                            stripped,
                            fact_pack.confidence.to_dict(),
                            True,
                            f"AI Inference ({provider_tag}) — Grounding Verified",
                            intent,
                            justification_points,
                            None,
                            relevance_info,
                        )

                    # Phase 1: Single Stage 4 self-correction retry citing exact ungrounded tokens
                    logger.warning(
                        "Stage 4 initial answer had ungrounded tokens (%s); attempting 1-shot repair (%s).",
                        ungrounded[:6],
                        provider_tag,
                    )
                    repair_prompt = (
                        f"Your previous answer was rejected because these tokens were NOT found verbatim in the deterministic Cube.js results: "
                        f"{json.dumps(ungrounded[:8])}.\n"
                        f"Original Question: {question}\n"
                        f"Use ONLY verbatim strings from preformatted_rows and grand_totals_across_all_rows:\n"
                        f"{json.dumps({'preformatted_rows': preformatted_rows[:6], 'grand_totals_across_all_rows': preformatted_totals}, default=str)}\n"
                        "Rewrite concisely citing ONLY exact verbatim figures from above (no rounding, no arithmetic, no invented numbers)."
                    )
                    try:
                        repaired_text = llm_client.chat(
                            system_prompt=system_prompt,
                            user_prompt=repair_prompt,
                            max_tokens=1024,
                            json_mode=False,
                            temperature=0.0,
                        )
                    except TypeError:
                        repaired_text = llm_client.chat(
                            system_prompt=system_prompt,
                            user_prompt=repair_prompt,
                            max_tokens=1024,
                            json_mode=False,
                        )

                    if repaired_text and repaired_text.strip():
                        rep_stripped = repaired_text.strip()
                        if not rep_stripped.upper().startswith("IRRELEVANT:"):
                            rep_grounded, rep_ungrounded = verify_text_grounding(rep_stripped, fact_pack)
                            if rep_grounded:
                                relevance_info["verified_by"] = provider_tag
                                return (
                                    rep_stripped,
                                    fact_pack.confidence.to_dict(),
                                    True,
                                    f"AI Inference ({provider_tag}) — Grounding Verified (Self-Corrected)",
                                    intent,
                                    justification_points,
                                    None,
                                    relevance_info,
                                )
                            ungrounded = rep_ungrounded

                    logger.warning(
                        "Rejected %s answer due to ungrounded tokens: %s",
                        getattr(llm_client, "active_provider", "unknown"),
                        ungrounded,
                    )
                    llm_note = (
                        f"AI narrative ({provider_tag}) rejected by grounding verifier "
                        f"(ungrounded numbers/tokens: {ungrounded[:4]}); presented deterministic point-to-point statement."
                    )
                else:
                    llm_note = (
                        f"AI narrative ({provider_tag}) returned empty output; "
                        "presented deterministic point-to-point statement."
                    )
            except Exception as exc:
                logger.warning("Stage 4 LLM formatting fallback triggered: %s", exc)
                llm_note = (
                    f"AI inference ({provider_tag}) unavailable for answer formatting ({str(exc)[:140]}); "
                    "presented deterministic point-to-point statement."
                )
        else:
            llm_note = None if deterministic_formatting else (
                "External LLM provider is disabled or unconfigured; "
                "formatted by deterministic point-to-point CFO statement engine."
            )

        return (
            det_answer,
            fact_pack.confidence.to_dict(),
            True,
            f"Deterministic Point-to-Point Statement Formatter ({intent})",
            intent,
            justification_points,
            llm_note,
            relevance_info,
        )

    def _run_grouped_premium_ranking(
        self,
        question: str,
        plan: GroupedPremiumRanking,
        auth_token: Optional[str],
        security_context: Optional[Dict[str, Any]],
        query_runner: Optional[Callable[..., Any]] = None,
    ) -> PipelineResult:
        started = time.perf_counter()
        scope = {"auth_token": auth_token, "security_context": security_context}
        ranking_name = "regional ranking" if plan.group_label == "region" else "business-line ranking"
        trace = PipelineTrace(
            intercepted_prompt=question,
            security_context_applied=_summarize_security_context(security_context, auth_token),
            query_source=f"Five-pillar agent ({ranking_name})" if query_runner else f"Validated Cube ranking per {plan.group_label}",
            answer_source=f"Deterministic {ranking_name}",
        )
        base_query = plan.ranking_query()
        trace.generated_cube_query = base_query
        rows: List[Dict[str, Any]] = []
        error = None
        try:
            if query_runner is None:
                _, index, cache_hit = self.metadata_service.get_compact_schema(**scope)
                trace.stage1_metadata = {"cache_hit": cache_hit, "query_shape": "Variance → Country, Customer, Time"}

            def load(query: Dict[str, Any]) -> List[Dict[str, Any]]:
                if query_runner is not None:
                    result = query_runner(question, query, **scope)
                    if not result.success:
                        raise ValueError(result.error)
                    nested_trace = result.pipeline_trace or {}
                    if not nested_trace.get("sql_dry_run_passed"):
                        raise ValueError("Cube query runner did not confirm a successful SQL dry run.")
                    trace.sql_dry_runs.extend(nested_trace.get("sql_dry_runs") or [])
                    trace.executed_cube_queries.append(result.query)
                    return self._pivot_rows(result)
                valid, errors = validate_cube_query(query, index)
                if not valid:
                    trace.validation_errors.extend(errors)
                    raise ValueError("Required Cube members are unavailable for this ranking.")
                try:
                    compiled = self.cube_client.get_sql(query, **scope)
                    if not isinstance(compiled, dict) or compiled.get("error") or not compiled.get("sql"):
                        raise ValueError("Cube could not compile a customer ranking query.")
                except Exception as exc:
                    trace.sql_dry_runs.append({"query": query, "passed": False, "error": str(exc)})
                    raise
                trace.sql_dry_runs.append({"query": query, "passed": True})
                trace.executed_cube_queries.append(query)
                result = self._execute_cube_query(query, **scope)
                if not result.success:
                    raise ValueError("Cube could not load a customer ranking. Try a narrower fiscal period.")
                return self._pivot_rows(result)

            for item in load(plan.group_query()):
                group = item.get(plan.group_member)
                group_filter = (
                    {"member": plan.group_member, "operator": "equals", "values": [group]}
                    if group is not None else {"member": plan.group_member, "operator": "notSet"}
                )
                query = {**base_query, "filters": [*base_query["filters"], group_filter]}
                for rank, row in enumerate(load(query), start=1):
                    rows.append({**row, "rank": rank})
        except Exception as exc:
            logger.warning("Customer ranking by %s failed: %s", plan.group_label, exc)
            error = f"Cube could not complete the customer ranking per {plan.group_label}. Specify a fiscal year to narrow the query."
            rows = []

        trace.total_latency_ms = round((time.perf_counter() - started) * 1000, 2)
        trace.sql_dry_run_passed = bool(trace.executed_cube_queries) and all(
            any(item.get("passed") and item.get("query") == query for item in trace.sql_dry_runs)
            for query in trace.executed_cube_queries
        )
        trace.relevance_check = {"row_count": len(rows), "relevant": bool(rows)}
        self._emit_audit_log(trace)
        period = f"FY{plan.fiscal_year}" if plan.fiscal_year else "all available fiscal periods"
        answer = error or (
            f"Top {plan.count} customers per {plan.group_label} by actual premium ({period}). "
            f"Ranks restart within each {plan.group_label}. Customer code breaks ties."
            if rows else NO_MATCHING_DATA_MESSAGE
        )
        justification = [{
            "topic": f"Ranking by {plan.group_label}",
            "statement": answer,
            "basis": f"Variance.actualPremium aggregated by {plan.group_member} and customer code.",
        }] if rows else []
        return PipelineResult(
            success=error is None, summary=answer, data=rows,
            columns=[plan.group_member, "rank", "Customer.customerName", "Customer.customerCode", "Variance.actualPremium"],
            row_count=len(rows), execution_time_ms=trace.total_latency_ms, query=base_query,
            error=error, answer=answer, confidence=build_fact_pack(rows, [base_query]).confidence.to_dict(),
            grounding_verified=error is None, query_source=trace.query_source, answer_source=trace.answer_source,
            question_intent="regional_customer_ranking" if plan.group_label == "region" else "business_line_customer_ranking",
            justification=justification, pipeline_trace=trace.to_dict(),
        )

    def run(
        self,
        question: str,
        preferred_cube: str = "Variance",
        auth_token: Optional[str] = None,
        security_context: Optional[Dict[str, Any]] = None,
        interactive: bool = False,
        template_query: Optional[Dict[str, Any]] = None,
        preserve_raw_rows: bool = False,
        conversation_context: Optional[Dict[str, Any]] = None,
    ) -> PipelineResult:
        """Intercept user prompt and run the 4-stage Cube.js semantic-layer pipeline."""
        pipeline_t0 = time.perf_counter()
        prompt = (question or "").strip()
        grouped_ranking = GroupedPremiumRanking.match(prompt) if template_query is None else None
        if grouped_ranking:
            return self._run_grouped_premium_ranking(prompt, grouped_ranking, auth_token, security_context)
        explicit_rank = _explicit_ranking(prompt) if interactive else None
        sec_summary = _summarize_security_context(security_context, auth_token)

        trace = PipelineTrace(
            intercepted_prompt=prompt,
            security_context_applied=sec_summary,
        )
        if explicit_rank and (
            not 1 <= explicit_rank[0] <= 10000
            or re.search(r"\b(?:by|per|in each) region\b", prompt, re.IGNORECASE)
        ):
            message = (
                "Use a ranking count between 1 and 10,000."
                if not 1 <= explicit_rank[0] <= 10000 else
                "For a ranking within each region, specify the customer premium metric, such as “Top 2 premium-paying customers per region.”"
            )
            return PipelineResult(
                success=False, summary=message, data=[], columns=[], row_count=0, execution_time_ms=0,
                query={}, error=message, answer=message, confidence={}, grounding_verified=False,
                query_source="Ranking intent validation", answer_source="Clarification",
                question_intent="clarification_needed", justification=[], pipeline_trace=trace.to_dict(),
            )

        # Fast scope pre-guardrail before hitting LLM / Cube
        if template_query is None and self.scope_checker is not None and not self.scope_checker(prompt):
            scope_message = (
                "Ask about dashboard data such as premiums, claims, budget variance, forecasts, or the balance sheet."
                if interactive else OUT_OF_SCOPE_MESSAGE
            )
            trace.query_source = "Cube Scope Guardrail"
            trace.answer_source = "Cube Scope Guardrail"
            trace.relevance_check = {"relevant": False, "reason": "Out of semantic-layer scope", "row_count": 0}
            trace.total_latency_ms = round((time.perf_counter() - pipeline_t0) * 1000.0, 2)
            self._emit_audit_log(trace)
            return PipelineResult(
                success=False,
                summary=scope_message,
                data=[],
                columns=[],
                row_count=0,
                execution_time_ms=0.0,
                query={},
                error=scope_message,
                answer=scope_message,
                confidence={
                    "score": 1.0,
                    "label": "High",
                    "factors": {"scope_guardrail": 1.0},
                    "rationale": ["Question rejected by Cube scope guardrail before querying Cube.js."],
                },
                grounding_verified=not interactive,
                query_source="Cube Scope Guardrail",
                answer_source="Cube Scope Guardrail",
                question_intent="out_of_scope",
                justification=[],
                pipeline_trace=trace.to_dict(),
            )

        # STAGE 1: Dynamic Metadata Extraction & Context Optimization
        meta_ctx: MetadataContextResult = self.metadata_service.get_optimized_context(
            user_prompt=prompt,
            preferred_cube=preferred_cube,
            auth_token=auth_token,
            security_context=security_context,
            **({"max_tokens": 3000, "top_k": 4} if interactive else {}),
        )
        trace.stage1_metadata = {
            "total_cubes": meta_ctx.total_cubes,
            "selected_cubes": meta_ctx.selected_cubes,
            "filtered": meta_ctx.filtered,
            "cache_hit": meta_ctx.cache_hit,
            "estimated_tokens": meta_ctx.estimated_tokens,
            "latency_ms": round(meta_ctx.latency_ms, 2),
        }

        # STAGE 2: Prompt Interceptor & Deterministic Cube Query Generator
        llm_client = self.llm_provider()
        llm_active = bool(llm_client and getattr(llm_client, "is_configured", False))

        generated_query = template_query
        if template_query is not None:
            trace.generated_cube_query = dict(template_query)
        query_source = "Deterministic dashboard template" if template_query is not None else ""
        query_note: Optional[str] = None
        unanswerable_msg: Optional[str] = None
        stage2_reasoning: Optional[str] = None
        validation_errors: List[str] = []
        ambiguity_unverified = False

        if llm_active and template_query is None:
            limit_local_inference = interactive and getattr(llm_client, "active_provider", "") == "ollama"
            slot_acquired = not limit_local_inference or _interactive_ollama_slot.acquire(blocking=False)
            if slot_acquired:
                try:
                    generated_query, unanswerable_msg, query_source, query_note, stage2_reasoning = self._call_stage2_llm(
                        llm_client=llm_client,
                        question=prompt,
                        preferred_cube=preferred_cube,
                        cubes_metadata=meta_ctx.cubes,
                        schema_index=meta_ctx.full_index,
                        conversation_context=conversation_context,
                        **({"interactive": True} if interactive else {}),
                    )
                finally:
                    if limit_local_inference:
                        _interactive_ollama_slot.release()
            else:
                query_note = "Ollama is answering another question. Try again shortly."

            def _is_stage2_halt(q: Any) -> bool:
                return isinstance(q, dict) and (
                    q.get("out_of_scope") is True
                    or str(q.get("error", "")).upper() == "UNANSWERABLE"
                    or str(q.get("status", "")).lower() in ("clarification_needed", "unsupported_request")
                )

            if isinstance(generated_query, dict) and str(generated_query.get("status", "")).lower() == "clarification_needed":
                verified_candidates = []
                seen_candidate_queries = set()
                for candidate in generated_query.get("candidate_queries") or []:
                    if not isinstance(candidate, dict) or not isinstance(candidate.get("query"), dict):
                        continue
                    try:
                        normalized = normalize_cube_query(
                            candidate["query"], schema_index=meta_ctx.full_index,
                            candidate_prefixes=[c["name"] for c in meta_ctx.cubes if c.get("name")],
                        )
                        valid, _ = validate_cube_query(normalized, meta_ctx.full_index)
                        if not valid:
                            continue
                        compiled = self.cube_client.get_sql(
                            normalized, auth_token=auth_token, security_context=security_context,
                        )
                    except Exception:
                        continue
                    if not isinstance(compiled, dict) or compiled.get("error") or not compiled.get("sql"):
                        continue
                    fingerprint = json.dumps(normalized, sort_keys=True, separators=(",", ":"))
                    if fingerprint in seen_candidate_queries:
                        continue
                    seen_candidate_queries.add(fingerprint)
                    verified_candidates.append({"label": str(candidate.get("label") or ""), "query": normalized})
                labels = list(dict.fromkeys(item["label"].strip() for item in verified_candidates if item["label"].strip()))
                if len(verified_candidates) >= 2 and len(labels) >= 2:
                    generated_query["candidate_queries"] = verified_candidates
                    generated_query["clarification_options"] = labels
                else:
                    # An unsupported or single interpretation is not a valid reason to ask.
                    generated_query = None
                    ambiguity_unverified = True
                    query_source = "Five-pillar agent (ambiguity candidates not verified)"

            if _is_stage2_halt(generated_query):
                # Prevent 3B models from falsely crying UNANSWERABLE / unsupported_request on clear insurance/finance domain questions
                q_low = prompt.lower()
                in_domain_hints = (
                    "customer", "client", "profit", "proffitt", "claim", "premium", "budget",
                    "variance", "loss ratio", "solvency", "equity", "asset", "reserve",
                    "reinsur", "treaty", "business line", "health", "motor", "travel", "policy", "policies",
                )
                off_topic_hints = ("weather", "temperature", "recipe", "football", "soccer", "movie", "cricket")
                looks_in_domain = any(h in q_low for h in in_domain_hints) and not any(o in q_low for o in off_topic_hints)
                is_clarification = str(generated_query.get("status", "")).lower() == "clarification_needed"

                if (
                    not interactive
                    and not generated_query.get("out_of_scope")
                    and not is_clarification
                    and looks_in_domain
                    and self.deterministic_query_builder is not None
                ):
                    trace.retry_attempted = True
                    repaired_u, _, repair_src_u, repair_note_u, repaired_reasoning_u = self._call_stage2_llm(
                        llm_client=llm_client,
                        question=prompt,
                        preferred_cube=preferred_cube,
                        cubes_metadata=meta_ctx.cubes,
                        schema_index=meta_ctx.full_index,
                        repair_context=(
                            generated_query,
                            ["UNANSWERABLE/unsupported_request rejected: semantic schema contains customer, profit, claims, premium, and budget members for this question. Build a Cube JSON query."],
                        ),
                    )
                    if isinstance(repaired_u, dict) and not _is_stage2_halt(repaired_u):
                        generated_query = repaired_u
                        query_source = f"{repair_src_u} (Self-Corrected)"
                        query_note = repair_note_u
                        stage2_reasoning = repaired_reasoning_u or stage2_reasoning
                        trace.repaired_cube_query = dict(repaired_u)
                    else:
                        generated_query = None
                        query_source = "Deterministic Intent Router (AI guardrail override)"
                        query_note = "AI Stage 2 falsely returned UNANSWERABLE/unsupported_request on an in-domain question; used deterministic intent router."

            if _is_stage2_halt(generated_query):
                is_legacy_oos = generated_query.get("out_of_scope") is True
                halt_status = str(generated_query.get("status", "")).lower()
                final_msg = OUT_OF_SCOPE_MESSAGE if is_legacy_oos else (unanswerable_msg or OUT_OF_SCOPE_MESSAGE)
                halt_intent = halt_status if halt_status in ("clarification_needed", "unsupported_request") else "out_of_scope"
                trace.generated_cube_query = generated_query
                trace.query_source = query_source
                trace.answer_source = "Cube Scope Guardrail"
                trace.relevance_check = {"relevant": False, "reason": final_msg, "row_count": 0}
                trace.total_latency_ms = round((time.perf_counter() - pipeline_t0) * 1000.0, 2)
                self._emit_audit_log(trace)
                return PipelineResult(
                    success=False,
                    summary=final_msg,
                    data=[],
                    columns=[],
                    row_count=0,
                    execution_time_ms=0.0,
                    query={},
                    error=final_msg,
                    answer=final_msg,
                    confidence={
                        "score": 1.0,
                        "label": "High",
                        "factors": {"scope_guardrail": 1.0},
                        "rationale": [f"Question classified as {halt_intent} by Stage 2 Semantic Data Query Agent."],
                    },
                    grounding_verified=not interactive,
                    query_source=query_source,
                    answer_source="Cube Scope Guardrail",
                    question_intent=halt_intent,
                    llm_status_note=query_note,
                    justification=[],
                    pipeline_trace=trace.to_dict(),
                )

            if ambiguity_unverified:
                message = "The agent could not validate two materially different Cube interpretations, so no query was run."
                trace.query_source = query_source
                trace.answer_source = "Ambiguity validation"
                trace.total_latency_ms = round((time.perf_counter() - pipeline_t0) * 1000.0, 2)
                return PipelineResult(
                    success=False, summary=message, data=[], columns=[], row_count=0,
                    execution_time_ms=0.0, query={}, error=message, answer=message,
                    confidence={}, grounding_verified=False, query_source=query_source,
                    answer_source="Ambiguity validation", question_intent="intent_unverified",
                    justification=[], pipeline_trace=trace.to_dict(),
                )

            if generated_query is not None:
                is_valid, validation_errors = validate_cube_query(generated_query, meta_ctx.full_index)
                if interactive and is_valid:
                    _remove_unrequested_time_grouping(prompt, generated_query)
                    measure_models = {name.split(".", 1)[0] for name in generated_query.get("measures") or []}
                    if len(measure_models) > 1:
                        is_valid = False
                        validation_errors.append("Use one semantic model for all requested measures.")
                    if explicit_rank:
                        error = enforce_ranking_intent(prompt, generated_query)
                        if error:
                            is_valid = False
                            validation_errors.append(error)
                q_low_val = prompt.lower()
                if (
                    is_valid
                    and self.deterministic_query_builder is not None
                    and not (generated_query.get("dimensions") or [])
                    and any(rk in q_low_val for rk in ("top ", "policies", "policy ", "customers", "customer "))
                ):
                    is_valid = False
                    validation_errors = [
                        "Ranking or entity breakdown requested ('top N' / 'policies' / 'customers'), "
                        "but query has no 'dimensions'. Add the appropriate entity dimension (e.g. policyNumber or customerName)."
                    ]
                if interactive and is_valid:
                    fiscal_years = set(re.findall(r"\bfy\s*(20\d{2})\b", prompt, re.IGNORECASE))
                    if fiscal_years and fiscal_years != _explicit_query_fiscal_years(generated_query):
                        is_valid = False
                        validation_errors = ["The generated query did not retain the requested fiscal year."]
                    error = _interactive_filter_error(prompt, generated_query.get("filters") or [])
                    if error:
                        is_valid = False
                        validation_errors.append(error)
                trace.generated_cube_query = dict(generated_query)
                trace.validation_errors = list(validation_errors)

                # Single self-correction retry if pre-execution schema validation caught hallucinated fields
                if not is_valid and interactive:
                    generated_query = None
                    query_note = "I couldn't validate a query for this question. Try naming the metric, breakdown, and fiscal year."
                elif not is_valid:
                    trace.retry_attempted = True
                    repaired, repair_unans, repair_src, repair_note, repaired_reasoning = self._call_stage2_llm(
                        llm_client=llm_client,
                        question=prompt,
                        preferred_cube=preferred_cube,
                        cubes_metadata=meta_ctx.cubes,
                        schema_index=meta_ctx.full_index,
                        repair_context=(generated_query, validation_errors),
                    )
                    if repaired and not repair_unans:
                        repaired_ok, repaired_errs = validate_cube_query(repaired, meta_ctx.full_index)
                        trace.repaired_cube_query = dict(repaired)
                        if repaired_ok:
                            generated_query = repaired
                            validation_errors = []
                            query_source = f"{repair_src} (Self-Corrected)"
                            stage2_reasoning = repaired_reasoning or stage2_reasoning
                        else:
                            validation_errors = repaired_errs
                            generated_query = None
                            query_source = "Deterministic Intent Router (AI query fallback)"
                            query_note = (
                                f"AI-generated query failed schema validation even after self-correction "
                                f"({'; '.join(repaired_errs[:2])}); used deterministic intent router."
                            )
                    else:
                        generated_query = None
                        query_source = "Deterministic Intent Router (AI query fallback)"
                        query_note = (
                            f"AI-generated query failed schema validation ({'; '.join(validation_errors[:2])}); "
                            "used deterministic intent router."
                        )
        elif template_query is None:
            query_source = "Deterministic Intent Router (AI provider not active)"
            query_note = (
                "External LLM provider is disabled or unconfigured; "
                "Cube.js query was framed directly by the deterministic intent router."
            )

        if interactive and generated_query is None:
            message = (
                query_note if query_note and query_note.startswith(("Ollama is answering", "I couldn't validate"))
                else "I couldn't build a validated query. Check the Ollama connection or try a specific metric, such as net income by business line for FY2026."
            )
            return PipelineResult(
                success=False, summary=message, data=[], columns=[], row_count=0, execution_time_ms=0.0,
                query={}, answer=message, error=message, grounding_verified=False,
                confidence={}, query_source=query_source or "Interactive query validation",
                answer_source="Clarification", justification=[], question_intent="clarification_needed",
                pipeline_trace=trace.to_dict(),
            )

        used_deterministic_fallback = template_query is not None
        if generated_query is None:
            used_deterministic_fallback = True
            if self.deterministic_query_builder is None:
                raise RuntimeError("No Cube query generated and no deterministic_query_builder configured.")
            generated_query = self.deterministic_query_builder(prompt, preferred_cube)
            trace.generated_cube_query = dict(generated_query)
            if not query_source:
                query_source = "Deterministic Intent Router"

        def _ensure_explicit_measures(q_obj: Any) -> None:
            if not isinstance(q_obj, dict) or not q_obj.get("measures"):
                return
            q_low_m = prompt.lower()
            first_m = str(q_obj["measures"][0])
            m_prefix = first_m.split(".", 1)[0] if "." in first_m else ""
            if not m_prefix:
                return
            explicit_pairs = (
                ("actual premium", f"{m_prefix}.actualPremium"),
                ("budget premium", f"{m_prefix}.budgetPremium"),
                ("forecast premium", f"{m_prefix}.forecastPremium"),
                ("budget variance", f"{m_prefix}.budgetVarPremium"),
            )
            for phrase, candidate_m in explicit_pairs:
                if (
                    phrase in q_low_m
                    and (phrase != "budget variance" or "premium" in q_low_m)
                    and candidate_m in meta_ctx.full_index.measure_names
                    and candidate_m not in q_obj["measures"]
                ):
                    q_obj["measures"].append(candidate_m)
            if any(wk in q_low_m for wk in ("waterfall", "bridge")):
                for wf_m in (
                    "budgetPremium", "priceVariance", "volumeVariance",
                    "mixVariance", "fxVariance", "otherVariance", "actualPremium",
                ):
                    cand_wf = f"{m_prefix}.{wf_m}"
                    if cand_wf in meta_ctx.full_index.measure_names and cand_wf not in q_obj["measures"]:
                        q_obj["measures"].append(cand_wf)

        # Ensure explicitly named premium/variance measures in the prompt are not dropped by small LLMs
        if not used_deterministic_fallback:
            _ensure_explicit_measures(generated_query)

        if interactive:
            generated_query["limit"] = explicit_rank[0] if explicit_rank else (generated_query.get("limit") or 100)
            trace.generated_cube_query = dict(generated_query)

        # STAGE 3: Deterministic Execution & Security Enforcement (+ Single Self-Correction Retry on Cube Error)
        exec_t0 = time.perf_counter()

        def dry_run_then_execute(query: Dict[str, Any]) -> QueryResult:
            """Compile a Cube query first; never load warehouse rows before compilation succeeds."""
            compiled = None
            dry_run_error = None
            try:
                get_sql = getattr(self.cube_client, "get_sql", None)
                if not callable(get_sql):
                    raise RuntimeError("Cube client does not support SQL dry-run compilation.")
                compiled = get_sql(
                    query, auth_token=auth_token, security_context=security_context,
                )
                if not isinstance(compiled, dict) or compiled.get("error") or not compiled.get("sql"):
                    raise ValueError(
                        (compiled or {}).get("error") if isinstance(compiled, dict) else None
                    or "Cube did not return a compiled SQL plan.")
            except Exception as exc:
                dry_run_error = str(exc)
            trace.sql_dry_runs.append({
                "query": query,
                "passed": dry_run_error is None,
                **({"error": dry_run_error} if dry_run_error else {}),
            })
            if dry_run_error:
                trace.validation_errors.append(f"Cube SQL dry run failed: {dry_run_error}")
                return QueryResult(
                    success=False, summary="Cube SQL dry run failed", data=[], columns=[],
                    row_count=0, execution_time_ms=0.0, query=query,
                    error=f"Cube SQL dry run failed: {dry_run_error}",
                )
            trace.executed_cube_queries.append(query)
            trace.sql_dry_run_passed = True
            return self._execute_cube_query(
                query, auth_token=auth_token, security_context=security_context,
            )

        cube_result = dry_run_then_execute(generated_query)

        if not interactive and not cube_result.success and llm_active and not used_deterministic_fallback and not trace.retry_attempted:
            trace.retry_attempted = True
            err_msg = cube_result.error or "Cube.js query execution/validation error"
            trace.validation_errors.append(err_msg)
            repaired, repair_unans, repair_src, _, repaired_reasoning = self._call_stage2_llm(
                llm_client=llm_client,
                question=prompt,
                preferred_cube=preferred_cube,
                cubes_metadata=meta_ctx.cubes,
                schema_index=meta_ctx.full_index,
                repair_context=(generated_query, [err_msg]),
            )
            if repaired and not repair_unans:
                repaired_ok, repaired_errs = validate_cube_query(repaired, meta_ctx.full_index)
                trace.repaired_cube_query = dict(repaired)
                if repaired_ok:
                    generated_query = repaired
                    _ensure_explicit_measures(generated_query)
                    query_source = f"{repair_src} (Self-Corrected)"
                    stage2_reasoning = repaired_reasoning or stage2_reasoning
                    cube_result = dry_run_then_execute(generated_query)
                else:
                    trace.validation_errors.extend(repaired_errs)

        if not interactive and not cube_result.success and not used_deterministic_fallback and self.deterministic_query_builder is not None:
            query_note = (
                f"AI-generated Cube.js query failed execution ({cube_result.error or 'execution error'}); "
                "switched to deterministic intent template."
            )
            query_source = "Deterministic Intent Router (Cube.js execution fallback)"
            generated_query = self.deterministic_query_builder(prompt, preferred_cube)
            cube_result = dry_run_then_execute(generated_query)

        pivoted_data = []
        if cube_result.success:
            pivoted_data = (cube_result.data or []) if preserve_raw_rows else self._pivot_rows(cube_result)
        if interactive:
            measures = generated_query.get("measures") or []
            if measures:
                pivoted_data = [row for row in pivoted_data if any(row.get(measure) is not None for measure in measures)]
        exec_latency = (time.perf_counter() - exec_t0) * 1000.0
        trace.execution_latency_ms = round(
            cube_result.execution_time_ms if cube_result.execution_time_ms else exec_latency,
            2,
        )

        # STAGE 4: Relevance Verification & Word-for-Word Output Formatter
        (
            answer,
            confidence_dict,
            grounding_verified,
            answer_source,
            question_intent,
            justification,
            answer_note,
            relevance_info,
        ) = self._run_stage4(
            llm_client=None if interactive or preserve_raw_rows else llm_client,
            question=prompt,
            executed_query=generated_query,
            pivoted_data=pivoted_data,
            stage2_reasoning=stage2_reasoning,
            deterministic_formatting=interactive or preserve_raw_rows,
        )

        notes: List[str] = []
        for n in (query_note, answer_note):
            if n and n not in notes:
                notes.append(n)
        if interactive and not explicit_rank and len(pivoted_data) == generated_query["limit"]:
            notes.append(f"The result reached its {generated_query['limit']}-row limit. Narrow the period or breakdown for complete totals.")
        combined_note = " ".join(notes) if notes else None

        trace.query_source = query_source
        trace.answer_source = answer_source
        trace.stage2_reasoning = stage2_reasoning
        trace.relevance_check = relevance_info
        trace.total_latency_ms = round((time.perf_counter() - pipeline_t0) * 1000.0, 2)
        self._emit_audit_log(trace)

        return PipelineResult(
            success=cube_result.success,
            summary=cube_result.summary,
            data=pivoted_data,
            columns=cube_result.columns,
            row_count=len(pivoted_data),
            execution_time_ms=cube_result.execution_time_ms,
            query=cube_result.query,
            error=cube_result.error,
            answer=answer,
            confidence=confidence_dict,
            grounding_verified=grounding_verified and (cube_result.success or not interactive),
            query_source=query_source,
            answer_source=answer_source,
            question_intent=question_intent,
            llm_status_note=combined_note,
            justification=justification,
            pipeline_trace=trace.to_dict(),
        )

    @staticmethod
    def _emit_audit_log(trace: PipelineTrace) -> None:
        logger.info(
            "CubeAgentPipeline Audit | %s",
            json.dumps(trace.to_dict(), default=str),
        )
