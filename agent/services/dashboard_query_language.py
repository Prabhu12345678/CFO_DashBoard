"""Controlled finance requests for dashboard views with a fixed result shape."""

import json
import re
from typing import Any


_FILTER_PHRASES = {
    "equals": "is",
    "notEquals": "is not",
    "contains": "contains",
    "notContains": "does not contain",
    "startsWith": "starts with",
    "endsWith": "ends with",
    "gt": "is greater than",
    "gte": "is at least",
    "lt": "is less than",
    "lte": "is at most",
    "set": "is set",
    "notSet": "is unset",
}
_OPERATOR_BY_PHRASE = {phrase: operator for operator, phrase in _FILTER_PHRASES.items()}
_FILTER_PATTERN = re.compile(
    r"Keep rows where (\S+) (" + "|".join(
        sorted(_OPERATOR_BY_PHRASE, key=len, reverse=True)
    ) + r")(?: (.*))?\."
)
_SORT_DIRECTIONS = {"asc": "ascending", "desc": "descending"}


def dashboard_question(question: str, fields: dict[str, Any]) -> str:
    """Describe the columns, scope and ordering required by a dashboard view."""
    unsupported = fields.keys() - {"measures", "dimensions", "filters", "order", "limit"}
    if unsupported:
        raise ValueError(f"Unsupported dashboard request fields: {sorted(unsupported)}")

    lines = [" ".join(question.splitlines())]
    for field, phrase in (("measures", "Report measures"), ("dimensions", "Group by")):
        if field in fields:
            lines.append(f"{phrase} {', '.join(fields[field]) or 'none'}.")
    if "filters" in fields and not fields["filters"]:
        lines.append("Use all rows.")
    for item in fields.get("filters", []):
        values = ", ".join(json.dumps(str(value)) for value in item.get("values", []))
        predicate = f'{item["member"]} {_FILTER_PHRASES[item["operator"]]}'
        lines.append(f"Keep rows where {predicate}{' ' + values if values else ''}.")
    for member, direction in fields.get("order", {}).items():
        lines.append(f"Sort by {member} in {_SORT_DIRECTIONS[direction]} order.")
    if "limit" in fields:
        lines.append(f'Return at most {fields["limit"]} rows.')
    return "\n".join(lines)


def compile_dashboard_question(prompt: str) -> dict[str, Any]:
    """Compile the financial request text into Cube members, filters and ordering."""
    query: dict[str, Any] = {}
    for clause in prompt.splitlines()[1:]:
        if clause.startswith("Report measures ") or clause.startswith("Group by "):
            prefix, field = (
                ("Report measures ", "measures")
                if clause.startswith("Report measures ") else ("Group by ", "dimensions")
            )
            members = clause.removeprefix(prefix).removesuffix(".")
            query[field] = [] if members == "none" else members.split(", ")
        elif clause == "Use all rows.":
            query["filters"] = []
        elif match := _FILTER_PATTERN.fullmatch(clause):
            member, predicate, values = match.groups()
            query.setdefault("filters", []).append({
                "member": member,
                "operator": _OPERATOR_BY_PHRASE[predicate],
                "values": json.loads(f"[{values or ''}]"),
            })
        elif match := re.fullmatch(r"Sort by (\S+) in (ascending|descending) order\.", clause):
            member, direction = match.groups()
            query.setdefault("order", {})[member] = "asc" if direction == "ascending" else "desc"
        elif match := re.fullmatch(r"Return at most (\d+) rows\.", clause):
            query["limit"] = int(match[1])
        else:
            raise ValueError(f"Unrecognized dashboard query instruction: {clause}")
    return query
