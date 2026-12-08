"""Deterministic metadata-grounded Cube.js query compiler for connected cubes."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from agent.services.ast_guardrail import _are_cubes_connected, validate_query_ast

_STOPWORDS = {
    "a", "an", "the", "of", "for", "in", "on", "at", "to", "by", "per", "with",
    "from", "and", "or", "is", "are", "was", "were", "be", "been", "what", "which",
    "who", "how", "much", "many", "show", "me", "give", "list", "get", "find",
    "calculate", "compute", "compare", "comparison", "versus", "vs", "between",
    "total", "sum", "average", "avg", "had", "have", "has", "did", "do", "does",
    "our", "we", "all", "across", "each", "every", "top", "bottom", "highest",
    "lowest", "largest", "smallest", "most", "least", "best", "worst", "trend",
    "over", "time", "fiscal", "year", "fy", "quarter", "month",
}

_FLAVOR_PREFIXES = ("actual", "budget", "forecast")


def _split_camel(text: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(text or ""))


def _tokens(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", _split_camel(text).casefold())


def _content_tokens(text: str) -> Set[str]:
    return {t for t in _tokens(text) if t not in _STOPWORDS and len(t) > 1}


def _extract_question_and_values(prompt: str) -> Tuple[str, Dict[str, List[Any]]]:
    lines = [line.strip() for line in (prompt or "").splitlines() if line.strip()]
    question = lines[0] if lines else ""
    if question.lower().startswith("original user request:"):
        question = question.split(":", 1)[1].strip()
    evidence_values: Dict[str, List[Any]] = {}
    for line in lines[1:]:
        if line.startswith("Catalog values mentioned in the request:"):
            raw = line.split(":", 1)[1].strip()
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    evidence_values = parsed
            except ValueError:
                pass
    return question, evidence_values


def _is_connected(cube_names: Set[str], cubes_by_name: Dict[str, Dict[str, Any]]) -> bool:
    if not cube_names:
        return False
    if any(name.endswith("View") for name in cube_names) and len(cube_names) > 1:
        return False
    return _are_cubes_connected(cube_names, cubes_by_name)


def compile_from_connected_cubes(
    prompt: str,
    cubes: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """
    Deterministically compile a Cube.js query from connected `cubes` metadata
    when the question clearly maps to valid measures, dimensions, filters, and joins.
    Returns None when the request should be handled by the LLM.
    """
    question, evidence_values = _extract_question_and_values(prompt)
    if not question or not cubes:
        return None

    # Let the LLM handle complex boolean/negation logic
    if re.search(r"\b(?:excluding|except|not equal|neither|nor)\b", question, re.IGNORECASE):
        return None

    cubes_by_name = {c["name"]: c for c in cubes if c.get("name")}
    q_lower = question.casefold()
    q_tokens = _content_tokens(question)
    if not q_tokens:
        return None

    # 1. Detect requested flavors (actual / budget / forecast / variance)
    requested_flavors = [
        f for f in _FLAVOR_PREFIXES
        if re.search(rf"\b{f}(?:s|ed)?\b", q_lower)
    ]
    wants_variance = bool(re.search(r"\bvariance\b", q_lower))

    # 2. Score candidate measures across all cubes
    scored_measures: List[Tuple[float, str, str]] = []
    for cube in cubes:
        cname = cube.get("name", "")
        if not cname:
            continue
        is_view = cname.endswith("View")
        for m in cube.get("measures") or []:
            mname = m.get("name")
            if not mname or mname.endswith(".recordCount"):
                continue
            leaf = mname.split(".", 1)[-1]
            label = " ".join((
                _split_camel(leaf),
                str(m.get("shortTitle") or ""),
                str(m.get("title") or ""),
            ))
            m_tokens = _content_tokens(label)
            if "var" in m_tokens:
                m_tokens.add("variance")
            if not m_tokens:
                continue
            overlap = len(q_tokens & m_tokens)
            if overlap == 0:
                continue

            score = float(overlap) * 2.0
            # Precision bonus: penalize extra unrequested words in the measure name
            extra = len(m_tokens - q_tokens)
            score -= extra * 0.35

            # Exact phrase bonus
            leaf_phrase = " ".join(_tokens(leaf))
            if leaf_phrase and leaf_phrase in " ".join(_tokens(question)):
                score += 4.0

            # Cube / domain bonuses
            if cname == "BalanceSheet" and any(w in q_lower for w in ("balance sheet", "asset", "liabilit", "equity", "solvency", "cash", "reserve")):
                score += 2.5
            if cname == "Variance" and wants_variance:
                score += 2.0
            if wants_variance and ("Var" in leaf or "variance" in label.lower()):
                score += 2.5
            elif not wants_variance and ("Var" in leaf or "Pct" in leaf or "Ratio" in leaf) and not any(w in q_lower for w in ("ratio", "pct", "percent", "%", "margin")):
                score -= 2.0

            # Flavor alignment
            if requested_flavors:
                if any(leaf.lower().startswith(f) for f in requested_flavors):
                    score += 1.5
                elif any(leaf.lower().startswith(f) for f in _FLAVOR_PREFIXES):
                    score -= 1.5
            elif leaf.lower().startswith("actual"):
                score += 0.5

            # Prefer base fact cubes over flattened views when both exist
            if is_view:
                score -= 0.8

            scored_measures.append((score, cname, mname))

    if not scored_measures:
        return None

    scored_measures.sort(key=lambda x: x[0], reverse=True)
    best_score, primary_cube, top_measure = scored_measures[0]
    if best_score < 2.0:
        return None

    # Collect measures from `primary_cube`:
    # - If multiple flavors were requested (e.g. "compare budget and actual claims"), pick best measure per flavor.
    selected_measures: List[str] = []
    if len(requested_flavors) >= 2 and not wants_variance:
        for flavor in requested_flavors:
            for sc, cn, mn in scored_measures:
                leaf = mn.split(".", 1)[-1].lower()
                if cn == primary_cube and leaf.startswith(flavor) and sc >= best_score - 2.0:
                    if mn not in selected_measures:
                        selected_measures.append(mn)
                    break
    if not selected_measures:
        selected_measures = [top_measure]

    # 3. Resolve dimensions (grouping) connected to `primary_cube`
    selected_dims: List[str] = []
    grouping_phrases: List[str] = []
    for match in re.finditer(r"\b(?:by|per|for each|across|grouped by)\s+([a-z0-9 &_-]+?)(?=\s+(?:for|in|where|with|from|and|having|ordered|sorted)\b|[?.!]|$)", q_lower):
        grouping_phrases.append(match.group(1).strip())
    which_match = re.search(r"\b(?:which|top\s+\d+|bottom\s+\d+)\s+([a-z0-9 _-]+?)(?=\s+(?:had|have|has|paid|with|in|for|by)\b|[?.!]|$)", q_lower)
    if which_match:
        grouping_phrases.append(which_match.group(1).strip())

    # Time granularity keywords
    if re.search(r"\bmonthly\b", q_lower):
        grouping_phrases.append("year month")
    elif re.search(r"\bquarterly\b", q_lower):
        grouping_phrases.append("fiscal quarter")
    elif re.search(r"\b(?:yearly|annually)\b", q_lower):
        grouping_phrases.append("fiscal year")

    def _find_best_dimension(phrase: str) -> Optional[str]:
        p_tokens = _content_tokens(phrase)
        if not p_tokens:
            return None
        best_dim: Optional[str] = None
        best_dscore = 0.0
        for cube in cubes:
            cname = cube.get("name", "")
            if not cname:
                continue
            if not _is_connected({primary_cube, cname}, cubes_by_name):
                continue
            cname_tokens = _content_tokens(cname)
            for d in cube.get("dimensions") or []:
                dname = d.get("name")
                if not dname:
                    continue
                leaf = dname.split(".", 1)[-1]
                d_tokens = _content_tokens(" ".join((
                    _split_camel(leaf),
                    str(d.get("shortTitle") or ""),
                    str(d.get("title") or ""),
                )))
                all_d_tokens = d_tokens | cname_tokens
                # Handle common abbreviations like amName -> account manager name
                if cname == "AccountManager" and leaf == "amName":
                    all_d_tokens |= {"account", "manager", "managers", "name"}
                overlap = len(p_tokens & all_d_tokens)
                # Also allow singular/plural match (e.g. managers -> manager, countries -> country)
                for pt in p_tokens:
                    stem = pt[:-3] + "y" if pt.endswith("ies") else (pt[:-1] if pt.endswith("s") and len(pt) > 3 else pt)
                    if stem in all_d_tokens and pt not in all_d_tokens:
                        overlap += 1
                if overlap == 0:
                    continue
                dscore = float(overlap) * 2.0
                if leaf.lower().endswith("name") or leaf.lower().endswith("type"):
                    dscore += 0.6
                if cname != primary_cube and (p_tokens & cname_tokens):
                    dscore += 1.0
                if dscore > best_dscore:
                    best_dscore = dscore
                    best_dim = dname
        return best_dim

    for phrase in grouping_phrases:
        dim = _find_best_dimension(phrase)
        if dim and dim not in selected_dims:
            selected_dims.append(dim)

    # If the user gave keyword-only dimension terms (e.g. "customer variance budget region")
    # without "by ...", do not silently drop those dimensions—let ambiguity/RAG prompt them.
    if not selected_dims and not grouping_phrases:
        dim_keywords = {
            "customer", "customers", "client", "clients", "region", "regions",
            "country", "countries", "channel", "channels", "product", "products",
            "entity", "entities", "company", "companies", "manager", "managers",
            "treaty", "specialty", "segment", "office",
        }
        if q_tokens & dim_keywords:
            return None

    # 4. Resolve explicit filters (fiscal year/quarter + evidence_values)
    filters: List[Dict[str, Any]] = []
    year_match = re.search(r"\b(?:in|for)?\s*(?:fiscal\s+year\s+|fy\s*)?(20\d{2})\b", q_lower)
    if year_match:
        year_val = year_match.group(1)
        year_member = None
        if "Time" in cubes_by_name and _is_connected({primary_cube, "Time"}, cubes_by_name):
            if any(d.get("name") == "Time.fiscalYear" for d in (cubes_by_name["Time"].get("dimensions") or [])):
                year_member = "Time.fiscalYear"
        if not year_member:
            candidate = f"{primary_cube}.fiscalYear"
            if any(d.get("name") == candidate for d in (cubes_by_name[primary_cube].get("dimensions") or [])):
                year_member = candidate
        if year_member:
            filters.append({"member": year_member, "operator": "equals", "values": [year_val]})

    # Deduplicate evidence_values by value: skip measure/cube-only words unless the dimension itself is named,
    # and when multiple dimensions share a value (e.g. "Health"), pick the best-matching dimension.
    metric_and_cube_words = {
        tok
        for mn in selected_measures
        for tok in _content_tokens(mn)
    } | {tok for cn in cubes_by_name for tok in _content_tokens(cn)} | {
        "premium", "claims", "expenses", "profit", "income", "budget",
        "forecast", "actual", "variance", "reinsurance", "assets",
        "liabilities", "equity", "ceded",
    }
    by_value: Dict[str, List[str]] = {}
    for member, vals in evidence_values.items():
        mcube = member.split(".", 1)[0]
        if not _is_connected({primary_cube, mcube}, cubes_by_name):
            continue
        for v in vals or []:
            by_value.setdefault(str(v), []).append(member)

    for val_str, members in by_value.items():
        val_tokens = _content_tokens(val_str)
        # Skip values that only matched a metric/cube keyword (e.g. "Premium", "Reinsurance")
        # unless the dimension's own cube/leaf name is explicitly in the question.
        generic_dim_words = {"type", "name", "code", "level", "id", "status", "category"}
        def _dim_relevance(m: str) -> Tuple[int, int]:
            mcube, mleaf = m.split(".", 1)
            cube_hit = 1 if (_content_tokens(mcube) & q_tokens) else 0
            leaf_hit = len((_content_tokens(mleaf) - generic_dim_words) & q_tokens)
            return (cube_hit, leaf_hit)

        ranked_members = sorted(dict.fromkeys(members), key=_dim_relevance, reverse=True)
        best_member = ranked_members[0]
        if val_tokens and val_tokens <= metric_and_cube_words and _dim_relevance(best_member) == (0, 0):
            continue
        if best_member in selected_dims:
            continue
        filters.append({"member": best_member, "operator": "equals", "values": [val_str]})

    # 5. Ordering & limit
    order: Dict[str, str] = {}
    limit: Optional[int] = None
    rank_match = re.search(r"\b(top|bottom|highest|lowest)\s+(\d{1,5})\b", q_lower)
    if rank_match:
        direction = "desc" if rank_match.group(1) in {"top", "highest"} else "asc"
        order = {selected_measures[0]: direction}
        limit = int(rank_match.group(2))
    elif re.search(r"\b(highest|largest|most|top)\b", q_lower):
        order = {selected_measures[0]: "desc"}
        limit = 10
    elif re.search(r"\b(lowest|smallest|least|bottom)\b", q_lower):
        order = {selected_measures[0]: "asc"}
        limit = 10

    query: Dict[str, Any] = {"measures": selected_measures}
    if selected_dims:
        query["dimensions"] = selected_dims
    if filters:
        query["filters"] = filters
    if order:
        query["order"] = order
    if limit is not None:
        query["limit"] = limit

    ok, _ = validate_query_ast(query, cubes_by_name)
    if not ok:
        return None

    return {
        "status": "COMPLETE",
        "clarification_needed": "",
        "clarification_options": [],
        "candidate_queries": [],
        "intent_slots": {
            "measures": selected_measures,
            "grouping": selected_dims,
            "period": year_match.group(1) if year_match else "",
            "filters": [f["member"] for f in filters],
            "ranking": f"limit {limit}" if limit else "",
        },
        "query": query,
    }
