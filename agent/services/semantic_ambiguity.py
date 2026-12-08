"""Metadata-grounded ambiguity checks for natural-language Cube requests."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional


_FLAVORS = ("actual", "budget", "forecast")
_TOKEN_SPLIT = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|[^a-zA-Z0-9]+")
_GROUPING = re.compile(r"\b(?:grouped by|broken down by|split by|by|per|across|for each)\s+(.+)$", re.I)
_SLOT_STOP = re.compile(r"\b(?:in|for fiscal year|for fy|where|limited to|excluding|sort|return|with)\b", re.I)


def _norm(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _words(value: Any) -> str:
    return _norm(_TOKEN_SPLIT.sub(" ", str(value or "")))


def _concept_pattern(concept: str) -> str:
    tokens = concept.split()
    if not tokens:
        return ""
    # Keep the optional plural marker as regex syntax. Appending ``s?`` before
    # escaping the token turns the question mark into a literal character.
    escaped = [re.escape(token) for token in tokens]
    escaped[-1] += "s?"
    return r"\b" + r"\s+".join(escaped) + r"\b"


def _context_text(context: Optional[Dict[str, Any]]) -> str:
    if not isinstance(context, dict):
        return ""
    # Treat context as business facts only. The schema and system policy remain authoritative.
    allowed = {
        key: value for key, value in context.items()
        if key in {"clarification_answer", "selected_options", "business_context", "selected_cube"}
    }
    history = context.get("conversation_history", context.get("messages", context.get("conversation", [])))
    if isinstance(history, list):
        user_messages = [
            item.get("content", item.get("text", "")) for item in history
            if isinstance(item, dict) and str(item.get("role", "user")).casefold() == "user"
        ]
        allowed["prior_user_messages"] = user_messages[-3:]
    elif isinstance(history, str):
        allowed["conversation"] = history
    return _norm(json.dumps(allowed, ensure_ascii=False, default=str))


def sanitize_conversation_context(context: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Keep user statements and explicit answers; omit assistant suggestions and routing flags."""
    if not isinstance(context, dict):
        return {}
    safe = {
        key: context[key] for key in ("clarification_answer", "selected_options", "business_context", "selected_cube")
        if key in context
    }
    history = context.get("conversation_history", context.get("messages", context.get("conversation", [])))
    if isinstance(history, list):
        safe["conversation_history"] = [
            {"role": "user", "content": item.get("content", item.get("text", ""))}
            for item in history
            if isinstance(item, dict) and str(item.get("role", "user")).casefold() == "user"
        ]
    elif isinstance(history, str):
        safe["conversation_history"] = history
    return safe


def _scope_cubes(text: str) -> set[str]:
    selected = re.search(r"selected_cube['\"]?\s*[:=]\s*['\"]?(variance|budget|forecast|balancesheet)\b", text, re.I)
    if selected:
        return {next(name for name in ("Variance", "Budget", "Forecast", "BalanceSheet")
                     if name.casefold() == selected[1].casefold())}
    aliases = {
        "Variance": ("insurance portfolio", "actuals"),
        "Budget": ("budget plan", "budgeting"),
        "Forecast": ("forecast plan", "forecasting"),
        "BalanceSheet": ("balance sheet", "solvency"),
    }
    return {
        cube for cube, names in aliases.items()
        if any(re.search(rf"\b{re.escape(alias)}\b", text) for alias in names)
    }


def _member_names(member: Dict[str, Any]) -> List[str]:
    name = str(member.get("name") or "")
    raw = name.split(".")[-1]
    aliases = [member.get("title"), member.get("shortTitle"), _words(raw)]
    result = []
    for alias in aliases:
        value = _words(alias)
        if value and value not in result:
            result.append(value)
    return result


def _redact_scoped_measures(prompt: str, catalog: List[Dict[str, Any]]) -> str:
    """Remove measures explicitly tied to a fact scope before checking ambiguity."""
    scope_aliases = {
        "Variance": ("insurance portfolio", "portfolio"),
        "Budget": ("budget plan",),
        "Forecast": ("forecast plan",),
        "BalanceSheet": ("balance sheet",),
    }
    result = prompt
    for cube in catalog:
        aliases = scope_aliases.get(str(cube.get("name")), ())
        if not aliases:
            continue
        scope_pattern = "(?:" + "|".join(
            r"\s+".join(re.escape(word) for word in alias.split()) for alias in aliases
        ) + ")"
        for member in cube.get("measures") or []:
            for alias in _member_names(member):
                measure_pattern = r"[\s']+".join(re.escape(word) for word in alias.split())
                result = re.sub(
                    rf"\b{measure_pattern}\s+from\s+(?:the\s+)?{scope_pattern}\b",
                    " ", result,
                )
    return result


def _measure_options(question: str, catalog: List[Dict[str, Any]], context_text: str, context=None):
    prompt = _norm(question)
    scope = _scope_cubes(prompt + " " + context_text)
    # A named semantic view is already an explicit business scope. Its measures
    # should not be treated as generic Variance/Budget/Forecast alternatives.
    for cube in catalog:
        if cube.get("type") != "view" and not str(cube.get("name") or "").endswith("View"):
            continue
        aliases = (str(cube.get("name") or ""), str(cube.get("title") or ""))
        prompt_words = _words(prompt + " " + context_text)
        if any(
            alias and re.search(rf"(?<!\w){re.escape(_words(alias))}(?!\w)", prompt_words)
            for alias in aliases
        ):
            scope.add(str(cube.get("name")))
    explicit_answer = " ".join(str(value) for key in ("clarification_answer", "selected_options")
                               for value in ([context.get(key)] if isinstance(context, dict) and key in context else []))
    # Also honor an answer typed into the natural-language prompt, for example
    # "...net income. Use actual net income." This keeps manual follow-ups
    # equivalent to choosing one of the structured clarification options.
    directive = re.search(
        r"\b(?:use|choose|select|i mean|specifically)\s+"
        r"(actual|budget|forecast)(?:\s+[a-z][a-z0-9% ]{0,50})?\s*[.!?]?$",
        prompt,
        re.I,
    )
    if directive:
        explicit_answer = directive[0]
    if isinstance(context, dict):
        history = context.get("conversation_history", context.get("messages", context.get("conversation", [])))
        if isinstance(history, list):
            last_user = next((str(item.get("content", item.get("text", ""))) for item in reversed(history)
                              if isinstance(item, dict) and str(item.get("role", "user")).casefold() == "user"), "")
            if re.fullmatch(r"\s*(?:actual|budget|forecast)(?:\s+premium)?\s*[.!]?\s*", last_user, re.I):
                explicit_answer = last_user
    selected_flavor = next((value for value in _FLAVORS if re.search(rf"\b{value}\b", _norm(explicit_answer))), None)
    mentioned_flavors = [value for value in _FLAVORS if re.search(rf"\b{value}\b", prompt)]
    if selected_flavor is None and len(mentioned_flavors) == 1:
        # Phrases such as "forecast gross written premium" qualify the metric
        # even when modifiers separate the flavor from the catalog alias.
        selected_flavor = mentioned_flavors[0]
    options: Dict[str, Dict[str, Any]] = {}
    generic_concepts: Dict[str, List[Dict[str, Any]]] = {}

    fact_priority = {"Variance": 0, "Budget": 1, "Forecast": 2, "BalanceSheet": 3}
    for cube in sorted(catalog, key=lambda item: (fact_priority.get(str(item.get("name")), 10), str(item.get("name")))):
        cube_name = str(cube.get("name") or "")
        if scope and cube_name not in scope and not any(cube_name.startswith(name) for name in scope):
            continue
        for member in cube.get("measures") or []:
            member_name = str(member.get("name") or "")
            if not member_name:
                continue
            aliases = _member_names(member)
            # A generic concept such as "premium" may refer to distinct
            # measure flavors. Exact qualified labels and scope are resolved below.
            flavor = next((item for item in _FLAVORS if re.search(rf"\b{item}\b", " ".join(aliases))), None)
            # The Variance cube exposes convenience copies of budget and forecast
            # measures. Clarification alternatives should use their source facts.
            preferred_cube = {"actual": "Variance", "budget": "Budget", "forecast": "Forecast"}.get(flavor)
            if preferred_cube and cube_name != preferred_cube:
                continue
            for alias in aliases:
                tokens = alias.split()
                concept = " ".join(tokens[1:]) if tokens and tokens[0] in _FLAVORS else alias
                pattern = _concept_pattern(concept)
                if not concept or not re.search(pattern, prompt):
                    continue
                unbounded_pattern = pattern[2:-2]
                unqualified_prompt = prompt
                for qualifier in _FLAVORS:
                    unqualified_prompt = re.sub(
                        rf"\b{qualifier}\s+{unbounded_pattern}\b", " ", unqualified_prompt,
                    )
                has_unqualified_occurrence = bool(re.search(pattern, unqualified_prompt))
                nearby_qualifier = None if has_unqualified_occurrence else next((
                    value for value in _FLAVORS
                    if re.search(rf"\b{value}\s+{unbounded_pattern}\b", prompt)
                    or re.search(rf"{pattern}\s+{value}\b", prompt)
                ), None)
                if nearby_qualifier and flavor != nearby_qualifier:
                    continue
                if nearby_qualifier is None and any(
                    re.search(rf"\b{value}\s+{unbounded_pattern}\b", context_text)
                    or re.search(rf"{pattern}\s+{value}\b", context_text)
                    for value in _FLAVORS
                ):
                    context_flavor = next(value for value in _FLAVORS if re.search(
                        rf"\b{value}\s+{unbounded_pattern}\b|{pattern}\s+{value}\b",
                        context_text,
                    ))
                    if flavor != context_flavor:
                        continue
                if nearby_qualifier is None and selected_flavor and flavor != selected_flavor:
                    continue
                label = f"{flavor} {concept}" if flavor else concept
                options.setdefault(label, {"label": label, "member": member_name, "cube": cube_name})
                generic_concepts.setdefault(concept, []).append(options[label])

    # Only a single underspecified metric slot is eligible for a clarification.
    # Explicitly named multiple measures are left to the normal query compiler.
    ambiguous = []
    for concept, candidates in generic_concepts.items():
        labels = {candidate["label"] for candidate in candidates}
        concept_pattern = _concept_pattern(concept)
        concept_body = concept_pattern[2:-2]
        generic_prompt = _redact_scoped_measures(prompt, catalog)
        concept_words = concept.split()
        # A phrase such as "forecast net earned premium" already names a
        # specific measure. Its trailing "premium" must not be mistaken for
        # a separate request for an unspecified premium measure.
        for cube in catalog:
            for member in cube.get("measures") or []:
                for alias in _member_names(member):
                    words = alias.split()
                    if len(words) <= len(concept_words):
                        continue
                    for index in range(len(words) - len(concept_words) + 1):
                        if words[index:index + len(concept_words)] == concept_words:
                            specific_pattern = r"\b" + r"\s+".join(re.escape(word) for word in words) + r"\b"
                            generic_prompt = re.sub(specific_pattern, " ", generic_prompt)
        for qualifier in _FLAVORS:
            generic_prompt = re.sub(rf"\b{qualifier}\s+{concept_body}\b", " ", generic_prompt)
        if len(labels) > 1 and re.search(concept_pattern, generic_prompt):
            ambiguous.append((concept, list({item["label"]: item for item in candidates}.values())))
    if len(ambiguous) != 1:
        return None
    concept, candidates = ambiguous[0]
    return concept, candidates


def _requested_grouping(question: str, candidate: Dict[str, Any], catalog: List[Dict[str, Any]]) -> List[str]:
    match = _GROUPING.search(question)
    if not match:
        return []
    phrase = _SLOT_STOP.split(match[1], maxsplit=1)[0].strip(" .?!")
    cube_by_name = {str(c.get("name")): c for c in catalog}
    fact = candidate["cube"]
    available = {fact}
    frontier = [fact]
    from agent.services.cube_metadata_service import _FACT_TO_DIMENSION_DEPS
    while frontier:
        current = frontier.pop()
        joins = cube_by_name.get(current, {}).get("joins", []) or []
        targets = [join.get("target") for join in joins if join.get("target")]
        if not targets:
            targets = _FACT_TO_DIMENSION_DEPS.get(current, [])
        for target in targets:
            if target and target not in available:
                available.add(target)
                frontier.append(target)
    found = []
    for cube_name in sorted(available):
        for member in cube_by_name.get(cube_name, {}).get("dimensions", []) or []:
            name = member.get("name")
            aliases = _member_names(member)
            if name and any(
                re.search(rf"\b{re.escape(alias)}\b", phrase, re.I)
                or (len(phrase.split()) == 1 and alias.startswith(f"{phrase.casefold()} "))
                for alias in aliases
            ):
                found.append(name)
    return list(dict.fromkeys(found))


def _requested_filters(question: str, candidate: Dict[str, Any], catalog: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    prompt = _norm(question)
    if not re.search(r"\b(?:where|limited to|excluding|except|is not|not equal)\b", prompt):
        return []
    cube_by_name = {str(c.get("name")): c for c in catalog}
    available = {candidate["cube"]}
    frontier = [candidate["cube"]]
    from agent.services.cube_metadata_service import _FACT_TO_DIMENSION_DEPS
    while frontier:
        current = frontier.pop()
        joins = cube_by_name.get(current, {}).get("joins", []) or []
        targets = [join.get("target") for join in joins if join.get("target")]
        if not targets:
            targets = _FACT_TO_DIMENSION_DEPS.get(current, [])
        for target in targets:
            if target and target not in available:
                available.add(target)
                frontier.append(target)
    matched: Dict[str, Dict[str, Any]] = {}
    for cube_name in sorted(available):
        for member in cube_by_name.get(cube_name, {}).get("dimensions", []) or []:
            name = member.get("name")
            allowed = member.get("allowedValues") or member.get("allowed_values") or []
            if not name or not allowed:
                continue
            values = [value for value in allowed if re.search(rf"(?<!\w){re.escape(str(value).casefold())}(?!\w)", prompt)]
            if not values:
                continue
            preceding = prompt[max(0, prompt.find(str(values[0]).casefold()) - 24):prompt.find(str(values[0]).casefold())]
            operator = "notEquals" if re.search(r"\b(?:excluding|except|not)\b", preceding) else "equals"
            matched[name] = {"member": name, "operator": operator, "values": [str(value) for value in values]}
    leaves = list(matched.values())
    if len(leaves) > 1 and re.search(r"\b(?:either|or)\b", prompt):
        return [{"or": leaves}]
    return leaves


def _filter_members(nodes: Iterable[Dict[str, Any]]) -> List[str]:
    result = []
    for node in nodes or []:
        if not isinstance(node, dict):
            continue
        if node.get("member"):
            result.append(str(node["member"]))
        for key in ("and", "or"):
            result.extend(_filter_members(node.get(key) or []))
    return list(dict.fromkeys(result))


def detect_query_ambiguity(
    question: str,
    catalog: List[Dict[str, Any]],
    cube_client: Any,
    context: Optional[Dict[str, Any]] = None,
    auth_token: Optional[str] = None,
    security_context: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Return a clarification only when distinct metadata-valid measures remain plausible."""
    context_text = _context_text(context)
    match = _measure_options(question, catalog, context_text, context)
    if not match:
        return None
    concept, candidates = match
    year = re.search(r"\b(?:fy|fiscal year)\s*(\d{4})\b", question, re.I)
    viable = []
    for candidate in candidates:
        query: Dict[str, Any] = {"measures": [candidate["member"]]}
        dimensions = _requested_grouping(question, candidate, catalog)
        if _GROUPING.search(question) and not dimensions:
            continue
        if dimensions:
            query["dimensions"] = dimensions
        filters = _requested_filters(question, candidate, catalog)
        if year:
            filters.insert(0, {"member": "Time.fiscalYear", "operator": "equals", "values": [year[1]]})
        if filters:
            query["filters"] = filters
        ranking = re.search(r"\b(?:top|bottom)\s+(\d+)\b", question, re.I)
        if ranking:
            direction = "asc" if re.search(r"\b(?:lowest|bottom)\b", question, re.I) else "desc"
            query["order"] = {candidate["member"]: direction}
            query["limit"] = int(ranking[1])
        try:
            scope = {}
            if auth_token is not None:
                scope["auth_token"] = auth_token
            if security_context is not None:
                scope["security_context"] = security_context
            sql = cube_client.get_sql(query, **scope)
            if isinstance(sql, dict) and sql.get("sql") and not sql.get("error"):
                viable.append({"label": candidate["label"], "query": query})
        except Exception:
            continue

    distinct = {json.dumps(item["query"], sort_keys=True, separators=(",", ":")): item for item in viable}
    if len(distinct) < 2:
        return None
    choices = list(distinct.values())
    labels = [item["label"] for item in choices]
    question_text = f"Which {concept} measure do you mean: " + ", ".join(labels[:-1]) + f", or {labels[-1]}?"
    return {
        "question": question_text,
        "options": labels,
        "intent_slots": {
            "measures": [item["query"]["measures"][0] for item in choices],
            "grouping": list(dict.fromkeys(dim for item in choices for dim in item["query"].get("dimensions", []))),
            "period": f"FY{year[1]}" if year else "unspecified",
            "filters": list(dict.fromkeys(member for item in choices for member in _filter_members(item["query"].get("filters", [])))),
            "ranking": "top/bottom ranking" if any("limit" in item["query"] for item in choices) else "none",
        },
        "plausible_interpretations": choices,
    }
