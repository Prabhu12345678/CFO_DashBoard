#!/usr/bin/env python3
"""
Pillar 3: Dynamic Enum-Locked Query Generation (Ollama + Llama 3.2).

- `build_locked_json_schema`: Constructs a strict JSON Schema per request using `enum`
  locks for `measures`, `dimensions`, `timeDimensions`, and `anyOf` per-dimension
  filter branches (locking `allowedValues` where present).
- Enforces top-level `status` enum (`"COMPLETE"`, `"AMBIGUOUS"`, `"UNSUPPORTED"`)
  with required `clarification_needed`.
- `generate_locked_query`: Calls local Ollama (`llama3.2:3b`) using `format` JSON
  schema constraint with `temperature: 0` and `top_p: 0.1`.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

import requests

from agent.tools.llm_client import post_ollama_chat

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434").rstrip("/")
DEFAULT_OLLAMA_MODEL = os.getenv("OLLAMA_CHAT_MODEL", os.getenv("LLM_MODEL", "llama3.2")) or "llama3.2"
DEFAULT_LLM_TIMEOUT_SECONDS = max(float(os.getenv("LLM_TIMEOUT_SECONDS", "600") or 600), 1.0)

_FILTER_OPERATORS = [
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
]


def build_locked_json_schema(cubes: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Build a strict JSON Schema locking all Cube.js query fields to the exact
    measures, dimensions, timeDimensions, and allowedValues present in `cubes`.
    """
    measure_names: List[str] = []
    dimension_names: List[str] = []
    time_dimension_names: List[str] = []
    filter_branches: List[Dict[str, Any]] = []

    for cube in cubes:
        for m in cube.get("measures") or []:
            name = m.get("name")
            if name and name not in measure_names:
                measure_names.append(name)

        for d in cube.get("dimensions") or []:
            name = d.get("name")
            if not name:
                continue
            if name not in dimension_names:
                dimension_names.append(name)

            allowed = d.get("allowedValues") or d.get("allowed_values")
            if allowed and len(allowed) <= 15:
                values_schema: Dict[str, Any] = {
                    "type": "array",
                    "items": {"type": "string", "enum": list(allowed)},
                    "minItems": 1,
                }
            else:
                values_schema = {
                    "type": "array",
                    "items": {"type": "string"},
                }

            if allowed and len(allowed) <= 15 and len(filter_branches) < 12:
                filter_branches.append(
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["member", "operator", "values"],
                        "properties": {
                            "member": {"type": "string", "enum": [name]},
                            "operator": {"type": "string", "enum": _FILTER_OPERATORS},
                            "values": values_schema,
                        },
                    }
                )

        for td in cube.get("timeDimensions") or cube.get("time_dimensions") or []:
            name = td.get("name")
            if name and name not in time_dimension_names:
                time_dimension_names.append(name)

    measures_prop: Dict[str, Any] = (
        {"type": "array", "items": {"type": "string", "enum": measure_names}}
        if measure_names
        else {"type": "array", "maxItems": 0}
    )
    dimensions_prop: Dict[str, Any] = (
        {"type": "array", "items": {"type": "string", "enum": dimension_names}}
        if dimension_names
        else {"type": "array", "maxItems": 0}
    )
    time_dims_prop: Dict[str, Any] = (
        {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["dimension"],
                "properties": {
                    "dimension": {"type": "string", "enum": time_dimension_names},
                    "granularity": {
                        "type": "string",
                        "enum": ["day", "week", "month", "quarter", "year"],
                    },
                    "dateRange": {
                        "oneOf": [
                            {"type": "string"},
                            {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2},
                        ]
                    },
                },
            },
        }
        if time_dimension_names
        else {"type": "array", "maxItems": 0}
    )
    locked_filter_members = {
        branch["properties"]["member"]["enum"][0] for branch in filter_branches
    }
    other_filter_members = [
        name for name in [*dimension_names, *time_dimension_names]
        if name not in locked_filter_members
    ]
    if other_filter_members:
        filter_branches.append(
            {
                "type": "object",
                "additionalProperties": False,
                "required": ["member", "operator", "values"],
                "properties": {
                    "member": {"type": "string", "enum": other_filter_members},
                    "operator": {"type": "string", "enum": _FILTER_OPERATORS},
                    "values": {"type": "array", "items": {"type": "string"}},
                },
            }
        )

    filters_prop: Dict[str, Any] = (
        {"type": "array", "items": {"anyOf": filter_branches}}
        if filter_branches
        else {"type": "array", "maxItems": 0}
    )
    intent_slots_prop = {
        "type": "object",
        "additionalProperties": False,
        "required": ["measures", "grouping", "period", "filters", "ranking"],
        "properties": {
            "measures": {"type": "array", "items": {"type": "string"}},
            "grouping": {"type": "array", "items": {"type": "string"}},
            "period": {"type": "string"},
            "filters": {"type": "array", "items": {"type": "string"}},
            "ranking": {"type": "string"},
        },
    }

    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["status", "clarification_needed", "query", "intent_slots", "clarification_options", "candidate_queries"],
        "properties": {
            "status": {
                "type": "string",
                "enum": ["COMPLETE", "AMBIGUOUS", "UNSUPPORTED"],
            },
            "clarification_needed": {
                "type": "string",
            },
            "clarification_options": {"type": "array", "items": {"type": "string"}},
            "candidate_queries": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["label", "query"],
                    "properties": {"label": {"type": "string"}, "query": {"type": "object"}},
                },
            },
            "intent_slots": intent_slots_prop,
            "query": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "measures": measures_prop,
                    "dimensions": dimensions_prop,
                    "timeDimensions": time_dims_prop,
                    "filters": filters_prop,
                    "order": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["member", "direction"],
                            "properties": {
                                "member": {
                                    "type": "string",
                                    "enum": [*measure_names, *dimension_names, *time_dimension_names],
                                },
                                "direction": {"type": "string", "enum": ["asc", "desc"]},
                            },
                        },
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10000},
                },
            },
        },
    }


def interpret_cube_terms(
    question: str,
    cubes: List[Dict[str, Any]],
    ollama_base_url: Optional[str] = None,
    model: Optional[str] = None,
    timeout_seconds: float = DEFAULT_LLM_TIMEOUT_SECONDS,
    conversation_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Map user phrases to exact Cube members before query interpretation.

    This is a semantic hinting stage only: it cannot create Cube members or
    queries, and failures return an empty interpretation so the guarded query
    path can continue with the original user text.
    """
    members: Dict[str, Dict[str, Any]] = {}
    for cube in cubes:
        for kind, field in (("measure", "measures"), ("dimension", "dimensions"), ("time", "timeDimensions")):
            items = (
                cube.get("timeDimensions") or cube.get("time_dimensions") or []
                if kind == "time" else cube.get(field) or []
            )
            for item in items:
                name = item.get("name")
                if not name:
                    continue
                members[name] = {
                    "name": name,
                    "type": kind,
                    "title": str(item.get("title") or name),
                    "description": str(item.get("description") or ""),
                    "allowed_values": item.get("allowedValues") or item.get("allowed_values") or [],
                }
    if not members:
        return {"status": "unavailable", "normalized_question": question, "mappings": [], "intent_slots": {}}

    member_names = sorted(members)
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["mappings", "intent_slots"],
        "properties": {
            "mappings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["phrase", "member"],
                    "properties": {
                        "phrase": {"type": "string"},
                        "member": {"type": "string", "enum": member_names},
                    },
                },
            },
            "intent_slots": {
                "type": "object",
                "additionalProperties": False,
                "required": ["measures", "grouping", "period", "filters", "ranking"],
                "properties": {
                    "measures": {"type": "array", "items": {"type": "string", "enum": member_names}},
                    "grouping": {"type": "array", "items": {"type": "string", "enum": member_names}},
                    "period": {"type": "string"},
                    "filters": {"type": "array", "items": {"type": "string", "enum": member_names}},
                    "ranking": {"type": "string"},
                },
            },
        },
    }
    schema_lines = [
        f"- {item['name']} | {item['type']} | {item['title']} | {item['description']}"
        f" | allowed values: {', '.join(map(str, item['allowed_values'][:20]))}"
        for item in members.values()
    ]
    system = (
        "You are the first semantic interpretation stage of a Cube.js analytics agent. "
        "Analyze the original request and map informal business phrases to the most relevant exact Cube members below. "
        "Use only supplied member names. Preserve the user's requested scope, time period, filters, grouping, and ranking. "
        "Do not invent measures, dimensions, values, dates, calculations, or answer data. "
        "If a phrase has multiple materially different meanings, include only clear phrase-to-member matches and leave that slot unresolved; "
        "the downstream ambiguity checker will decide whether to ask a question. "
        "A phrase in mappings must be copied from the user's request."
    )
    user = (
        "Cube schema references (exact member, type, title, description, allowed filter values):\n"
        + "\n".join(schema_lines)
        + "\n\nConversation context (user-provided facts and clarification choices only):\n"
        + json.dumps(conversation_context or {}, ensure_ascii=False, default=str)
        + "\n\nOriginal user request:\n"
        + question
    )
    base_url = (ollama_base_url or DEFAULT_OLLAMA_BASE_URL).rstrip("/")
    model_name = model or DEFAULT_OLLAMA_MODEL
    payload = {
        "model": model_name,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "stream": True,
        "keep_alive": "15m",
        "format": schema,
        "options": {"temperature": 0.0, "top_p": 0.1, "num_predict": 192, "num_ctx": 8192},
    }
    try:
        data = post_ollama_chat(
            f"{base_url}/api/chat",
            payload,
            timeout=(min(3.0, timeout_seconds), max(1.0, timeout_seconds)),
        )
        content = (data.get("message") or {}).get("content") or "{}"
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("Ollama semantic interpretation must be a JSON object")
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        logger.warning("Ollama Cube-language interpretation unavailable; continuing with original text: %s", error)
        return {"status": "unavailable", "normalized_question": question, "mappings": [], "intent_slots": {}}

    valid_mappings = []
    seen = set()
    for mapping in parsed.get("mappings") or []:
        if not isinstance(mapping, dict):
            continue
        phrase = str(mapping.get("phrase") or "").strip()
        member = str(mapping.get("member") or "")
        key = (phrase.casefold(), member)
        if (
            phrase and phrase.casefold() in question.casefold() and member in members
            and key not in seen
        ):
            valid_mappings.append({"phrase": phrase, "member": member, "title": members[member]["title"]})
            seen.add(key)

    raw_slots = parsed.get("intent_slots") if isinstance(parsed.get("intent_slots"), dict) else {}
    def slot_values(name):
        value = raw_slots.get(name, [])
        return value if isinstance(value, list) else []

    valid_slots = {
        "measures": [name for name in slot_values("measures") if name in members and members[name]["type"] == "measure"],
        "grouping": [name for name in slot_values("grouping") if name in members and members[name]["type"] in {"dimension", "time"}],
        "period": str(raw_slots.get("period") or ""),
        "filters": [name for name in slot_values("filters") if name in members and members[name]["type"] in {"dimension", "time"}],
        "ranking": str(raw_slots.get("ranking") or ""),
    }
    normalized_question = question
    for mapping in sorted(valid_mappings, key=lambda item: len(item["phrase"]), reverse=True):
        normalized_question = re.sub(
            rf"(?<!\w){re.escape(mapping['phrase'])}(?!\w)",
            f"{mapping['title']} [{mapping['member']}]",
            normalized_question,
            count=1,
            flags=re.IGNORECASE,
        )
    return {
        "status": "complete", "normalized_question": normalized_question,
        "mappings": valid_mappings, "intent_slots": valid_slots, "model": model_name,
    }


def _format_cubes_context(cubes: List[Dict[str, Any]]) -> str:
    """Render compact connected cubes, joins, measures, dimensions, and allowed values for fast inference."""
    blocks: List[str] = []
    for c in cubes:
        cname = c.get("name", "")
        cjoins = [j.get("target", "") for j in (c.get("joins") or []) if j.get("target")]
        join_str = ",".join(cjoins) if cjoins else "none"
        parts = [f"{cname} (joins:{join_str})"]

        measures = [
            m["name"].split(".", 1)[-1]
            for m in (c.get("measures") or [])
            if m.get("name")
        ]
        if measures:
            parts.append("measures=" + ",".join(measures))

        dims: List[str] = []
        for d in (c.get("dimensions") or []):
            dname = d.get("name")
            if not dname:
                continue
            dims.append(dname.split(".", 1)[-1])
        if dims:
            parts.append("dims=" + ",".join(dims))

        tdims = [
            td["name"].split(".", 1)[-1]
            for td in (c.get("timeDimensions") or c.get("time_dimensions") or [])
            if td.get("name")
        ]
        if tdims:
            parts.append("time=" + ",".join(tdims))

        blocks.append(" | ".join(parts))
    return "\n".join(blocks)


def _normalize_generated_result(result: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize small LLM JSON variations into the strict five-pillar contract."""
    raw_status = str(result.get("status") or "COMPLETE").strip().upper()
    if raw_status in {"SUCCESS", "OK", "VALID"}:
        raw_status = "COMPLETE"
    elif raw_status not in {"COMPLETE", "AMBIGUOUS", "UNSUPPORTED"}:
        raw_status = "COMPLETE" if result.get("query") else "UNSUPPORTED"

    clarification_needed = result.get("clarification_needed")
    if not isinstance(clarification_needed, str):
        clarification_needed = "" if not clarification_needed else str(clarification_needed)

    clarification_options = result.get("clarification_options")
    if not isinstance(clarification_options, list):
        clarification_options = []

    candidate_queries = result.get("candidate_queries")
    if not isinstance(candidate_queries, list):
        candidate_queries = []

    raw_slots = result.get("intent_slots") if isinstance(result.get("intent_slots"), dict) else {}
    raw_query = result.get("query")
    query: Dict[str, Any] = dict(raw_query) if isinstance(raw_query, dict) else {}

    def _slot_list(key: str, fallback: List[str]) -> List[str]:
        val = raw_slots.get(key)
        return [str(x) for x in val] if isinstance(val, list) and val else fallback

    query_filters = [
        str(f.get("member") or f.get("dimension"))
        for f in (query.get("filters") or [])
        if isinstance(f, dict) and (f.get("member") or f.get("dimension"))
    ]
    intent_slots = {
        "measures": _slot_list("measures", [str(m) for m in (query.get("measures") or []) if isinstance(m, str)]),
        "grouping": _slot_list("grouping", [str(d) for d in (query.get("dimensions") or []) if isinstance(d, str)]),
        "period": str(raw_slots.get("period") or ""),
        "filters": _slot_list("filters", query_filters),
        "ranking": str(raw_slots.get("ranking") or (f"limit {query['limit']}" if query.get("limit") else "")),
    }
    for list_key in ("measures", "dimensions", "segments"):
        if list_key in query and isinstance(query[list_key], list):
            normalized_items: List[str] = []
            for item in query[list_key]:
                if isinstance(item, str) and item:
                    normalized_items.append(item)
                elif isinstance(item, dict) and item.get("name"):
                    normalized_items.append(str(item["name"]))
            if normalized_items:
                query[list_key] = normalized_items
            else:
                query.pop(list_key, None)

    if isinstance(query.get("order"), list):
        order_dict: Dict[str, str] = {}
        for item in query["order"]:
            if isinstance(item, dict) and item.get("member"):
                direction = str(item.get("direction") or "desc").lower()
                order_dict[str(item["member"])] = direction if direction in {"asc", "desc"} else "desc"
        if order_dict:
            query["order"] = order_dict
        else:
            query.pop("order", None)
    elif isinstance(query.get("order"), dict) and not query["order"]:
        query.pop("order", None)

    if isinstance(query.get("filters"), list):
        norm_filters: List[Dict[str, Any]] = []
        for flt in query["filters"]:
            if not isinstance(flt, dict):
                continue
            if "and" in flt or "or" in flt:
                norm_filters.append(flt)
                continue
            member = flt.get("member") or flt.get("dimension")
            operator = flt.get("operator") or "equals"
            values = flt.get("values")
            if member:
                if values is None:
                    val_list: List[str] = []
                elif isinstance(values, list):
                    val_list = [str(v) for v in values]
                else:
                    val_list = [str(values)]
                if val_list and all(
                    v.strip().lower() in {"all", "*", "any", "", "val", "value"}
                    or (v.strip().startswith("<") and v.strip().endswith(">"))
                    for v in val_list
                ):
                    continue
                norm_filters.append({"member": str(member), "operator": str(operator), "values": val_list})
        if norm_filters:
            query["filters"] = norm_filters
        else:
            query.pop("filters", None)

    for int_key in ("limit", "offset"):
        if int_key in query and (query[int_key] is None or query[int_key] == ""):
            query.pop(int_key, None)

    return {
        "status": raw_status,
        "clarification_needed": clarification_needed,
        "clarification_options": [str(x) for x in clarification_options],
        "candidate_queries": candidate_queries,
        "intent_slots": intent_slots,
        "query": query,
    }


def _repair_query_for_cubes(query: Dict[str, Any], cubes: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Repair common view/time member mismatches using exact members in `cubes`."""
    if not query:
        return query
    available_cubes = {c["name"]: c for c in cubes if c.get("name")}
    all_members = {
        item["name"]
        for c in cubes
        for field in ("measures", "dimensions", "timeDimensions", "time_dimensions")
        for item in (c.get(field) or [])
        if item.get("name")
    }
    used_cubes = {
        m.split(".", 1)[0]
        for m in [
            *(query.get("measures") or []),
            *(query.get("dimensions") or []),
            *(td.get("dimension", "") for td in (query.get("timeDimensions") or []) if isinstance(td, dict)),
        ]
        if isinstance(m, str) and "." in m
    }
    view_cubes = [c for c in used_cubes if c.endswith("View") and c in available_cubes]
    primary_cube = view_cubes[0] if len(view_cubes) == 1 else (
        next((c for c in used_cubes if c in available_cubes and (available_cubes[c].get("measures") or [])), None)
    )

    def remap(member: str) -> str:
        if member in all_members:
            return member
        if "." not in member:
            if primary_cube and f"{primary_cube}.{member}" in all_members:
                return f"{primary_cube}.{member}"
            for c in cubes:
                candidate = f"{c['name']}.{member}"
                if candidate in all_members:
                    return candidate
            return member
        cube_name, leaf = member.split(".", 1)
        if primary_cube and f"{primary_cube}.{leaf}" in all_members:
            return f"{primary_cube}.{leaf}"
        if cube_name not in available_cubes:
            for c in cubes:
                candidate = f"{c['name']}.{leaf}"
                if candidate in all_members:
                    return candidate
        return member

    if view_cubes:
        vc = view_cubes[0]
        def remap_view(member: str) -> str:
            if "." in member and member.split(".", 1)[0] != vc:
                candidate = f"{vc}.{member.split('.', 1)[1]}"
                if candidate in all_members:
                    return candidate
            return remap(member)
        fn = remap_view
    else:
        fn = remap

    for key in ("measures", "dimensions"):
        if isinstance(query.get(key), list):
            query[key] = [fn(m) for m in query[key]]
    if isinstance(query.get("order"), dict):
        query["order"] = {fn(k): v for k, v in query["order"].items()}
    if isinstance(query.get("filters"), list):
        for flt in query["filters"]:
            if isinstance(flt, dict) and flt.get("member"):
                flt["member"] = fn(str(flt["member"]))
    if isinstance(query.get("timeDimensions"), list):
        for td in query["timeDimensions"]:
            if isinstance(td, dict) and td.get("dimension"):
                td["dimension"] = fn(str(td["dimension"]))
    return query


def _parse_llm_json(content: str) -> Dict[str, Any]:
    """Parse JSON from LLM output, stripping optional markdown fences or surrounding text."""
    text = (content or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            parsed = json.loads(text[start : end + 1])
        else:
            raise
    if not isinstance(parsed, dict):
        raise ValueError("Expected a query generation object.")
    return parsed


def generate_locked_query(
    prompt: str,
    cubes: List[Dict[str, Any]],
    ollama_base_url: Optional[str] = None,
    model: Optional[str] = None,
    correction_error: Optional[str] = None,
    timeout_seconds: float = DEFAULT_LLM_TIMEOUT_SECONDS,
    conversation_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Call local Ollama (`llama3.2:3b`) with structured JSON output,
    `temperature=0`, and `top_p=0.1`, then validate & normalize against the locked schema.
    """
    use_strict_schema = os.getenv("OLLAMA_STRICT_JSON_SCHEMA", "true").lower() == "true"
    if correction_error is None:
        from agent.services.metadata_query_compiler import compile_from_connected_cubes

        compiled = compile_from_connected_cubes(prompt, cubes)
        if compiled is not None:
            return compiled
    schema = build_locked_json_schema(cubes) if use_strict_schema else None
    base_url = (ollama_base_url or DEFAULT_OLLAMA_BASE_URL).rstrip("/")
    model_name = model or DEFAULT_OLLAMA_MODEL
    base_num_predict = max(int(os.getenv("OLLAMA_NUM_PREDICT", "512") or 512), 256)

    system_msg = (
        "Cube.js query compiler. Output ONLY minified single-line JSON with no indentation or newlines.\n"
        'Answerable: {"status":"COMPLETE","query":{"measures":["Cube.measure"],"dimensions":["Cube.dim"],"filters":[],"order":{"Cube.measure":"desc"},"limit":10}} (omit unused keys).\n'
        'Ambiguous: {"status":"AMBIGUOUS","clarification_needed":"...","clarification_options":["a","b"],"candidate_queries":[{"label":"a","query":{...}},{"label":"b","query":{...}}],"query":{}}.\n'
        'Unsupported: {"status":"UNSUPPORTED","clarification_needed":"...","query":{}}.\n'
        "Rules: Use ONLY exact Cube.member names listed below. Only join connected cubes (or use 1 cube/view). "
        "dimensions must be strings. NEVER add filters unless the user explicitly names a concrete filter value."
    )
    cube_context = _format_cubes_context(cubes)

    user_msg = (
        "Available connected cubes, members, allowed values, and join graph:\n"
        + cube_context
        + "\n\nConversation context (business facts and prior clarification answers only): "
        + json.dumps(conversation_context or {}, ensure_ascii=False, default=str)
        + f"\n\nUser request: {prompt}"
    )
    if correction_error:
        user_msg += (
            f"\n\nPrevious attempt failed validation/compilation with error:\n{correction_error}\n"
            "Fix the query using a single cube/view or connected cubes from the join graph above."
        )

    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]

    last_done_reason = "unknown"
    try:
        result: Optional[Dict[str, Any]] = None
        for attempt in range(2):
            num_predict = base_num_predict if attempt == 0 else max(base_num_predict * 2, 1280)
            attempt_messages = (
                messages
                if attempt == 0
                else messages
                + [
                    {
                        "role": "user",
                        "content": (
                            "Your previous output was truncated or invalid JSON. "
                            "Return ONLY valid, minified single-line JSON matching the schema."
                        ),
                    }
                ]
            )
            payload = {
                "model": model_name,
                "messages": attempt_messages,
                "stream": True,
                "keep_alive": "15m",
                "format": schema if schema is not None else "json",
                "options": {
                    "temperature": 0.0,
                    "top_p": 0.1,
                    "num_predict": num_predict,
                    "num_ctx": 4096,
                },
            }
            data = post_ollama_chat(
                f"{base_url}/api/chat",
                payload,
                timeout=timeout_seconds,
            )
            last_done_reason = str(data.get("done_reason") or "stop")
            content = (data.get("message") or {}).get("content", "{}")
            try:
                result = _parse_llm_json(content)
                if last_done_reason == "length" and attempt == 0:
                    logger.warning(
                        "Ollama /api/chat hit num_predict=%s (done_reason=length); retrying with higher cap",
                        num_predict,
                    )
                    continue
                break
            except (json.JSONDecodeError, ValueError) as parse_exc:
                if attempt == 0:
                    logger.warning(
                        "Ollama /api/chat returned unparseable JSON (done_reason=%s): %s; retrying",
                        last_done_reason,
                        parse_exc,
                    )
                    continue
                raise

        if result is None:
            raise ValueError("Empty response from local LLM.")
        normalized = _normalize_generated_result(result)
        normalized["query"] = _repair_query_for_cubes(normalized.get("query") or {}, cubes)
        return normalized
    except requests.exceptions.Timeout as exc:
        logger.error("Ollama /api/chat timed out: %s", exc)
        msg = f"Local LLM inference timed out: {exc}"
    except requests.exceptions.RequestException as exc:
        error_response = getattr(exc, "response", None)
        details = error_response.text[:500] if error_response is not None else str(exc)
        logger.error("Ollama /api/chat request failed: %s", details)
        msg = f"Local LLM request failed: {exc}"
    except (json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        logger.error("Ollama /api/chat returned invalid JSON (done_reason=%s): %s", last_done_reason, exc)
        msg = f"Local LLM returned invalid JSON (done_reason={last_done_reason}): {exc}"

    return {
        "status": "UNSUPPORTED",
        "clarification_needed": msg,
        "query": {},
        "intent_slots": {"measures": [], "grouping": [], "period": "", "filters": [], "ranking": ""},
        "clarification_options": [],
        "candidate_queries": [],
    }
