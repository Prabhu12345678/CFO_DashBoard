"""Catalog evidence shared by scope detection, Cube retrieval and query generation."""

import re
from typing import Any, Dict, List


def _phrase(value):
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(value))
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def catalog_evidence(question, catalog):
    text = " " + _phrase(question) + " "
    explicit = set(re.findall(r"\b[A-Za-z_]\w*\.[A-Za-z_]\w*\b", question.casefold()))
    members, cubes, values = set(), set(), {}
    for cube in catalog:
        name = cube["name"]
        cube_phrase = _phrase(name)
        if f" {cube_phrase} " in text or f" {cube_phrase}s " in text:
            cubes.add(name)
        for field in ("measures", "dimensions", "timeDimensions"):
            for item in cube.get(field) or []:
                member = item["name"]
                labels = [item.get("shortTitle"), item.get("title"), member.split(".")[-1]]
                if member.casefold() in explicit or any(
                    f" {_phrase(label)} " in text for label in labels if label and len(_phrase(label)) > 2
                ):
                    members.add(member)
                for value in item.get("allowedValues") or []:
                    label = _phrase(value)
                    if len(label) > 2 and not label.isdecimal() and f" {label} " in text:
                        values.setdefault(member, []).append(value)
    return members, cubes, values


def dimension_listing(question, catalog):
    """Resolve an unqualified request for the distinct values of one named dimension."""
    match = re.fullmatch(
        r"(?:list|show|give me|what are)\s+(?:me\s+)?(?:(?:all|the|distinct|available|unique)\s+)*(.+?)",
        question.strip().rstrip("?.!"), re.I,
    )
    if not match:
        return None
    label = _phrase(match[1])
    options = set()
    for cube in catalog:
        for member in cube.get("dimensions") or []:
            leaf = member["name"].split(".")[-1]
            labels = {_phrase(value) for value in (member["name"], member.get("title"), member.get("shortTitle"), leaf) if value}
            if leaf.lower().endswith("name"):
                labels.add(_phrase(leaf[:-4]))
            if label in labels or any(label == (value[:-1] + "ies" if value.endswith("y") else value + "s") for value in labels):
                options.add(member["name"])
    if len(options) == 1:
        member = options.pop()
        return {"dimensions": [member], "order": {member: "asc"}}
    return None

def _format_cell_value(member: str, value: Any) -> str:
    if value is None:
        return "unavailable"
    return str(value)


def _contextual_lead(question: str, rows: List[Dict[str, Any]], query: Dict[str, Any], labels: Dict[str, str]) -> str:
    """Build a direct, grounded 1-sentence answer in the context of the user's question."""
    q = (question or "").strip()
    if not q or not rows:
        return ""
    ql = q.casefold()
    first = rows[0]

    # Solvency / insolvency evaluative framing
    solvency_key = next(
        (k for k in first if k.endswith(".solvencyRatio") and first[k] is not None),
        None,
    )
    if solvency_key is not None:
        try:
            ratio = float(first[solvency_key])
            pct = ratio * 100.0
            if re.search(r"\b(?:insolven|heading toward|at risk|solvent|is the company)\b", ql):
                if ratio >= 1.0:
                    return (
                        f"No — based on the BalanceSheet cube, the company is not heading toward insolvency. "
                        f"Its Solvency Coverage Ratio is {ratio:.4f} ({pct:.1f}% of Required Solvency Capital), "
                        f"well above the 1.00 (100%) solvency threshold."
                    )
                return (
                    f"Yes — based on the BalanceSheet cube, the Solvency Coverage Ratio is {ratio:.4f} "
                    f"({pct:.1f}% of Required Solvency Capital), which is below the 1.00 (100%) solvency threshold."
                )
        except (TypeError, ValueError):
            pass

    # Profitability / net income evaluative framing
    net_income_key = next(
        (k for k in first if k.endswith(".actualNetIncome") and first[k] is not None),
        None,
    )
    if net_income_key is not None and re.match(r"^(?:is|are|was|were)\b", ql) and "profit" in ql:
        try:
            ni = float(first[net_income_key])
            status = "profitable" if ni > 0 else "operating at a net loss"
            return f"{'Yes' if ni > 0 else 'No'} — based on the Cube data, actual net income is {ni:,.2f} ({status})."
        except (TypeError, ValueError):
            pass

    # Budget-to-Forecast bridge framing
    if (
        "Forecast.totalBudget" in first
        and "Forecast.budgetVariance" in first
        and "Forecast.forecast" in first
    ):
        try:
            bud = float(first["Forecast.totalBudget"])
            var = float(first["Forecast.budgetVariance"])
            fcst = float(first["Forecast.forecast"])
            sign = "+" if var >= 0 else "-"
            return (
                f"Based on the Forecast cube, the Budget-to-Forecast bridge moves from Total Budget "
                f"(${bud:,.2f}) by Budget Variance ({sign}${abs(var):,.2f}) to Forecast (${fcst:,.2f}). "
                f"(The 5-part price/volume/mix/FX/other waterfall in the Variance cube bridges Budget to Actuals.)"
            )
        except (TypeError, ValueError):
            pass

    # General single-row direct answer framing
    if len(rows) == 1:
        parts = [f"{labels.get(k, k)} is {_format_cell_value(k, v)}" for k, v in first.items()]
        cubes = sorted({k.split(".", 1)[0] for k in first if "." in k})
        cube_note = f" ({', '.join(cubes)})" if cubes else ""
        return f"Based on the connected Cube{cube_note}, " + ", ".join(parts) + "."

    # Multi-row summary lead
    cubes = sorted({k.split(".", 1)[0] for k in first if "." in k})
    cube_note = f" ({', '.join(cubes)})" if cubes else ""
    return f"Based on the connected Cube{cube_note}, here are {len(rows)} matching result(s):"


def catalog_answer(rows, query, catalog, question=""):
    """Verbalize returned cells in the context of the user's question without inventing data."""
    if not rows:
        return "No matching records were found in the Cubes for that question.", [], "empty"
    labels = {item["name"]: item.get("shortTitle") or item.get("title") or item["name"]
              for cube in catalog for field in ("measures", "dimensions", "timeDimensions")
              for item in cube.get(field) or []}
    points = []
    for row in rows[:10]:
        cells = []
        for member, value in row.items():
            label = labels.get(member, member)
            cells.append(f"{label}: {_format_cell_value(member, value)}")
        points.append({"topic": "Cube result", "statement": ", ".join(cells), "basis": ", ".join(row)})
    lines = []
    lead = _contextual_lead(question, rows, query or {}, labels)
    if lead:
        lines.append(lead)
    lines.extend(point["statement"] for point in points)
    if len(rows) > len(points):
        lines.append(f"Showing {len(points)} of {len(rows)} returned rows.")
    return "\n".join(lines), points, "catalog_result"

def aggregate_from_catalog(question, catalog, evidence_values):
    """Resolve a single metric when every content word names a metric or an explicit filter."""
    text = question.casefold()
    filters = []
    if re.search(r"\b(?:or|not|excluding|except|versus|vs|compare|change|growth from)\b", text):
        return None
    year = re.search(r"\b(?:fy\s*|fiscal year\s+)(\d{4})\b", text)
    if year:
        filters.append({"member": "Time.fiscalYear", "operator": "equals", "values": [year[1]]})
        text = text[:year.start()] + " " + text[year.end():]
    scoped_values = {}
    for value in dict.fromkeys(value for values in evidence_values.values() for value in values):
        scope = re.search(r"\b(?:in|for|within)\s+" + re.escape(str(value).casefold()) + r"\b", text)
        if scope:
            scoped_values[value] = [member for member, values in evidence_values.items() if value in values]
    filler = set("how much what is was were did do does we our the a for in within of show give me please calculate report".split())
    tokens = set(_phrase(text).split()) - filler
    matches = []
    for cube in catalog:
        for item in cube.get("measures") or []:
            labels = (item.get("shortTitle"), item.get("title"), item["name"].split(".")[-1])
            for label in labels:
                if not label:
                    continue
                metric_words = set(_phrase(label).split())
                # A value such as CLAIMS is also a metric word. Preserve its
                # metric meaning unless an independent scope identifies it.
                scopes = {value: members for value, members in scoped_values.items()
                          if not set(_phrase(value).split()) <= metric_words}
                remainder = text
                for value in scopes:
                    remainder = re.sub(r"\b(?:in|for|within)\s+" + re.escape(str(value).casefold()) + r"\b", " ", remainder)
                if set(_phrase(remainder).split()) - filler == metric_words:
                    matches.append((cube, item["name"], scopes))
                    break
    named = [entry for entry in matches if _phrase(entry[0]["name"]) in tokens]
    choices = {}
    for cube, measure, scopes in named or matches:
        scoped_filters = list(filters)
        joined = {join["target"] for join in cube.get("joins") or []}
        for value, members in scopes.items():
            local = [member for member in members if member.startswith(cube["name"] + ".")]
            linked = local or [member for member in members if member.split(".")[0] in joined]
            if len(linked) != 1:
                break
            scoped_filters.append({"member": linked[0], "operator": "equals", "values": [value]})
        else:
            query = {"measures": [measure]}
            if scoped_filters:
                query["filters"] = scoped_filters
            choices[measure] = query
    return choices
