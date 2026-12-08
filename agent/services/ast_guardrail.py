#!/usr/bin/env python3
"""
Pillars 4 & 5: Deterministic AST Guardrail, Cube.js `/v1/sql` Dry-Run Validation,
Bounded Self-Correction Loop, and `/v1/load` Execution.
"""

from __future__ import annotations

from collections import deque
import json
import logging
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from agent.services.cube_query_grammar import validate_cube_query_grammar
from agent.services.locked_schema_builder import generate_locked_query

logger = logging.getLogger(__name__)


def _filter_leaves(filters):
    for node in filters:
        if isinstance(node, dict):
            if "and" in node or "or" in node:
                for key in ("and", "or"):
                    children = node.get(key)
                    if isinstance(children, list):
                        yield from _filter_leaves(children)
            else:
                yield node


def _extract_referenced_cubes(query: Dict[str, Any]) -> Set[str]:
    cubes: Set[str] = set()
    for field in ("measures", "dimensions"):
        for item in query.get(field) or []:
            if isinstance(item, str) and "." in item:
                cubes.add(item.split(".", 1)[0])
    for td in query.get("timeDimensions") or []:
        if isinstance(td, dict):
            dim = td.get("dimension", "")
            if isinstance(dim, str) and "." in dim:
                cubes.add(dim.split(".", 1)[0])
    for flt in _filter_leaves(query.get("filters") or []):
        member = flt.get("member") or flt.get("dimension")
        if isinstance(member, str) and "." in member:
            cubes.add(member.split(".", 1)[0])
    return cubes


def _are_cubes_connected(
    referenced: Set[str],
    cubes_by_name: Dict[str, Dict[str, Any]],
) -> bool:
    """
    Return True if all `referenced` cubes form a single connected component
    in the subgraph of `joins` induced by `referenced`.
    (Prevents joining two dimension cubes like BusinessLine + BusinessUnit
    without a fact cube like Variance in the query.)
    """
    if len(referenced) <= 1:
        return True

    adj: Dict[str, Set[str]] = {name: set() for name in referenced}
    for name in referenced:
        cube = cubes_by_name.get(name) or {}
        for j in cube.get("joins") or []:
            target = j.get("target")
            if target and target in referenced:
                adj.setdefault(name, set()).add(target)
                adj.setdefault(target, set()).add(name)

    start = next(iter(referenced))
    visited: Set[str] = {start}
    queue: deque[str] = deque([start])

    while queue:
        curr = queue.popleft()
        for nbr in adj.get(curr, set()):
            if nbr not in visited:
                visited.add(nbr)
                queue.append(nbr)

    return referenced.issubset(visited)


def validate_query_ast(
    query: Dict[str, Any],
    cubes_by_name: Dict[str, Dict[str, Any]],
) -> Tuple[bool, List[str]]:
    """
    Pre-Flight AST Validator:
    1. At least one measure or dimension is present.
    2. All referenced cubes form a single connected component in the `joins` graph.
    3. All filter values match cached `allowedValues` when present.
    """
    errors: List[str] = []
    grammar_ok, grammar_details = validate_cube_query_grammar(query)
    if not grammar_ok:
        errors.extend(grammar_details.get("errors") or ["Grammar validation failed."])

    measures = query.get("measures") or []
    dimensions = query.get("dimensions") or []

    if not measures and not dimensions:
        errors.append("Query must include at least one measure or dimension.")

    referenced = _extract_referenced_cubes(query)
    unknown = [c for c in referenced if c not in cubes_by_name]
    if unknown:
        errors.append(f"Unknown cubes referenced: {', '.join(sorted(unknown))}")
    elif not _are_cubes_connected(referenced, cubes_by_name):
        errors.append(
            f"Disconnected cubes in query: {', '.join(sorted(referenced))} cannot be joined."
        )

    # Build allowedValues lookup
    allowed_map: Dict[str, Set[str]] = {}
    for cube in cubes_by_name.values():
        for d in cube.get("dimensions") or []:
            dname = d.get("name")
            vals = d.get("allowedValues") or d.get("allowed_values")
            if dname and vals:
                allowed_map[dname] = {str(v) for v in vals}

    for flt in _filter_leaves(query.get("filters") or []):
        member = str(flt.get("member") or flt.get("dimension") or "")
        if member in allowed_map and flt.get("operator") in ("equals", "notEquals"):
            allowed = allowed_map[member]
            for val in flt.get("values") or []:
                if str(val) not in allowed:
                    errors.append(
                        f"Filter value '{val}' for '{member}' is not in allowedValues: {sorted(allowed)}"
                    )

    return (len(errors) == 0, errors)


def dry_run_and_execute(
    prompt: str,
    cubes: List[Dict[str, Any]],
    cubejs_client: Any,
    llm_generator: Optional[Callable[..., Dict[str, Any]]] = None,
    max_retries: int = 2,
    validate_intent: Optional[Callable[[Dict[str, Any]], Optional[str]]] = None,
    auth_token: Optional[str] = None,
    security_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Generate (or accept) a locked query, validate AST, dry-run against Cube.js `/v1/sql`,
    retry up to `max_retries` times on `/v1/sql` compilation errors, and execute
    `/v1/load` only after `/v1/sql` succeeds.
    """
    generator = llm_generator or generate_locked_query
    scope = {}
    if auth_token is not None:
        scope["auth_token"] = auth_token
    if security_context is not None:
        scope["security_context"] = security_context
    cubes_by_name = {c["name"]: c for c in cubes if c.get("name")}
    correction_error: Optional[str] = None

    for attempt in range(max_retries + 1):
        gen_result = generator(prompt, cubes, correction_error=correction_error)
        status = gen_result.get("status", "COMPLETE")

        if status != "COMPLETE":
            if str(status).upper() == "AMBIGUOUS":
                candidates = []
                seen = set()
                for item in gen_result.get("candidate_queries") or []:
                    query = item.get("query") if isinstance(item, dict) else None
                    if not isinstance(query, dict) or not (query.get("measures") or query.get("dimensions")):
                        continue
                    try:
                        if isinstance(query.get("order"), list):
                            query["order"] = {row["member"]: row["direction"] for row in query["order"]}
                        ast_ok, _ = validate_query_ast(query, cubes_by_name)
                        if not ast_ok or (validate_intent and validate_intent(query)):
                            continue
                        compiled = cubejs_client.get_sql(query, **scope)
                    except Exception:
                        continue
                    if not isinstance(compiled, dict) or compiled.get("error") or not compiled.get("sql"):
                        continue
                    key = json.dumps(query, sort_keys=True, separators=(",", ":"))
                    if key not in seen:
                        seen.add(key)
                        candidates.append({"label": str(item.get("label") or ""), "query": query})
                choice_labels = list(dict.fromkeys(item["label"].strip() for item in candidates if item["label"].strip()))
                if len(candidates) >= 2 and len(choice_labels) >= 2:
                    return {
                        "success": False,
                        "status": "AMBIGUOUS",
                        "clarification_needed": gen_result.get("clarification_needed", "Which interpretation do you mean?"),
                        "clarification_options": choice_labels,
                        "candidate_queries": candidates,
                        "intent_slots": gen_result.get("intent_slots") or {},
                        "attempts": attempt + 1,
                    }
                correction_error = (
                    "AMBIGUOUS requires at least two distinct candidate_queries that pass Cube metadata validation and SQL compilation. "
                    "Resolve the intent from available context and metadata, or return a clear unsupported status."
                )
                if attempt < max_retries:
                    continue
                return {
                    "success": False,
                    "status": "AMBIGUITY_UNVERIFIED",
                    "error": correction_error,
                    "intent_slots": gen_result.get("intent_slots") or {},
                    "attempts": attempt + 1,
                }
            return {
                "success": False,
                "status": status,
                "clarification_needed": gen_result.get("clarification_needed", ""),
                "clarification_options": gen_result.get("clarification_options") or [],
                "candidate_queries": [],
                "intent_slots": gen_result.get("intent_slots") or {},
                "attempts": attempt + 1,
            }

        query = gen_result.get("query") or {}
        ast_ok, ast_errors = validate_query_ast(query, cubes_by_name)
        if ast_ok and validate_intent:
            intent_error = validate_intent(query)
            if intent_error:
                ast_ok = False
                ast_errors.append(intent_error)
        if not ast_ok:
            correction_error = "; ".join(ast_errors)
            if attempt >= max_retries:
                return {
                    "success": False,
                    "status": "AST_VALIDATION_FAILED",
                    "error": correction_error,
                    "attempts": attempt + 1,
                }
            correction_error += "\nPrevious query: " + json.dumps(query)
            continue

        # Dry-run compiler check via POST /cubejs-api/v1/sql
        try:
            sql_result = cubejs_client.get_sql(query, **scope)
            if not isinstance(sql_result, dict) or sql_result.get("error") or not sql_result.get("sql"):
                raise ValueError("Cube did not return a compiled SQL plan.")
        except Exception as exc:
            correction_error = str(exc)
            if attempt >= max_retries:
                return {
                    "success": False,
                    "status": "SQL_DRY_RUN_FAILED",
                    "error": correction_error,
                    "query": query,
                    "sql_dry_run_passed": False,
                    "attempts": attempt + 1,
                }
            correction_error += "\nPrevious query: " + json.dumps(query)
            continue

        # Dry-run succeeded -> execute /v1/load
        exec_fn = getattr(cubejs_client, "execute_query", None) or getattr(cubejs_client, "query")
        load_result = exec_fn(query, **scope)
        if (isinstance(load_result, dict) and load_result.get("success") is False) or getattr(load_result, "success", None) is False:
            return {
                "success": False, "status": "CUBE_LOAD_FAILED",
                "error": "Cube could not load the requested data. Try a narrower period or breakdown.",
                "query": query,
                "sql": sql_result,
                "attempts": attempt + 1,
            }
        return {
            "success": True,
            "status": "COMPLETE",
            "query": query,
            "clarification_options": gen_result.get("clarification_options") or [],
            "candidate_queries": [],
            "intent_slots": gen_result.get("intent_slots") or {},
            "sql": sql_result,
            "result": load_result,
            "attempts": attempt + 1,
        }

    return {
        "success": False,
        "status": "MAX_RETRIES_EXCEEDED",
        "error": correction_error or "Unknown error",
        "attempts": max_retries + 1,
    }
