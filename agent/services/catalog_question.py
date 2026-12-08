"""Resolve explicitly scoped finance requests from the live Cube catalog."""

from datetime import date, datetime
import re


_SCOPE_ALIASES = {
    "Variance": ("insurance portfolio", "portfolio"),
    "Budget": ("budget plan",),
    "Forecast": ("forecast plan",),
    "BalanceSheet": ("balance sheet",),
}
_RANK = re.compile(
    r"which (?P<count>\d+) combinations have the (?P<direction>highest|lowest) "
    r"(?P<metric>.+?) in (?P<scope>[^?]+)\?\s*(?P<request>.+)",
    re.IGNORECASE,
)
_FILTER = re.compile(r"\s+(limited to|excluding|where either|with)\s+(.+)$", re.IGNORECASE)
_DATE_RANGE = re.compile(
    r",?\s+from ([a-z]+ \d{1,2}, \d{4}) through ([a-z]+ \d{1,2}, \d{4})$",
    re.IGNORECASE,
)
_FISCAL_YEAR = re.compile(r"\s+(?:in|for)\s+(?:fiscal year\s+|fy\s*)(\d{4})$", re.IGNORECASE)
_GRAIN = re.compile(r"\s+(day|week|month|quarter|year) by \1$", re.IGNORECASE)
_JOIN_WORDS = re.compile(r",\s*(?:and\s+)?|\s+and\s+", re.IGNORECASE)


class UnresolvedRequest(ValueError):
    """A phrase needs interpretation beyond exact catalog labels."""


def _text(value):
    return " ".join(value.casefold().split())


def _humanize(value):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", value)


def _one(options):
    unique = list(dict.fromkeys(options))
    if len(unique) != 1:
        raise UnresolvedRequest
    return unique[0]


def _members(cube, field, label):
    """Prefer display labels over technical member aliases."""
    label = _text(label)
    exact, aliases = [], []
    for member in cube.get(field, []):
        name = member["name"]
        title = _text(member.get("title") or "")
        prefixes = sorted({
            _text(cube.get("title") or ""), _text(_humanize(cube["name"])), _text(cube["name"]),
        }, key=len, reverse=True)
        display = {title, _text(member.get("shortTitle") or "")}
        for prefix in prefixes:
            if prefix and title.startswith(prefix + " "):
                display.add(title[len(prefix) + 1:])
        if label and label in display:
            exact.append(name)
        elif label in {_text(name), _text(_humanize(name.rsplit(".", 1)[-1]))}:
            aliases.append(name)
    return exact or aliases


def _read_list(text, resolve):
    # Try the whole label first so a measure such as "interest and dividends"
    # is not divided into two unrelated measures.
    try:
        return [resolve(text)]
    except UnresolvedRequest:
        for separator in reversed(list(_JOIN_WORDS.finditer(text))):
            try:
                tail = resolve(text[separator.end():].strip())
                return _read_list(text[:separator.start()].strip(), resolve) + [tail]
            except UnresolvedRequest:
                continue
    raise UnresolvedRequest


def _scope(catalog, label):
    label = _text(label).removeprefix("the ")
    candidates = []
    for name, cube in catalog.items():
        aliases = (name, _humanize(name), cube.get("title") or "", *_SCOPE_ALIASES.get(name, ()))
        if label and label in {_text(alias).removeprefix("the ") for alias in aliases}:
            candidates.append(name)
    return _one(candidates)


def _linked_dimensions(catalog, facts, label):
    common = set.intersection(*(
        {join["target"] for join in catalog[fact].get("joins", []) if join.get("target")}
        for fact in facts
    ))
    # A shared dimension gives multiple fact cubes one explicit grain.
    linked = [
        member for cube in sorted(common) if cube in catalog
        for member in _members(catalog[cube], "dimensions", label)
    ]
    if linked:
        label_text = _text(label)
        # Unqualified fiscal periods refer to the calendar, not version metadata.
        calendar = [member for member in linked if member.startswith("Time.")]
        if calendar and label_text.startswith(("fiscal ", "calendar ")):
            return _one(calendar)
        named = [
            member for member in linked
            if label_text.startswith(_text(_humanize(member.split(".")[0])) + " ")
        ]
        if named:
            return _one(named)
        exact_member_name = [
            member for member in linked
            if label_text == _text(_humanize(member.split(".")[-1]))
        ]
        if exact_member_name:
            return _one(exact_member_name)
        return _one(linked)
    if len(facts) != 1:
        raise UnresolvedRequest
    return _one(_members(catalog[facts[0]], "dimensions", label))


def _filter_member(clause, resolve):
    words = clause.split()
    for length in range(len(words) - 1, 0, -1):
        try:
            member = resolve(" ".join(words[:length]))
        except UnresolvedRequest:
            continue
        return member, " ".join(words[length:])
    raise UnresolvedRequest


def _filters(kind, clause, resolve, catalog):
    def predicate(text, default_operator="equals"):
        match = re.fullmatch(r"(.+?)\s+is\s+(not\s+)?(.+)", text.strip(), re.IGNORECASE)
        if match:
            member = resolve(match[1])
            operator = "notEquals" if match[2] else default_operator
            values_text = match[3]
        else:
            member, values_text = _filter_member(text.strip(), resolve)
            operator = default_operator
        values = [value.strip().strip(".,") for value in re.split(r"\s+or\s+", values_text, flags=re.IGNORECASE)]
        if not values or any(not value for value in values):
            raise UnresolvedRequest
        allowed = next((
            dimension.get("allowedValues") or dimension.get("allowed_values")
            for cube in catalog.values()
            for dimension in cube.get("dimensions", [])
            if dimension.get("name") == member
            and (dimension.get("allowedValues") or dimension.get("allowed_values"))
        ), None)
        if allowed:
            allowed_lookup = {str(value).casefold(): str(value) for value in allowed}
            if any(value.casefold() not in allowed_lookup for value in values):
                raise UnresolvedRequest
            values = [allowed_lookup[value.casefold()] for value in values]
        return {"member": member, "operator": operator, "values": values}

    def either_group(text):
        text = re.sub(r"^either\s+", "", text.strip(), flags=re.IGNORECASE)
        branches = [part.strip() for part in re.split(r"\s+or\s+", text, flags=re.IGNORECASE)]
        if len(branches) < 2:
            raise UnresolvedRequest
        return {"or": [predicate(branch) for branch in branches]}

    def additional(text):
        text = text.strip().strip(".,")
        conjunction = re.search(r",?\s+and\s+either\s+", text, re.IGNORECASE)
        if conjunction:
            left = text[:conjunction.start()].strip(" ,")
            right = text[conjunction.end():].strip()
            return {"and": [predicate(left), either_group(right)]}
        if re.match(r"^either\s+", text, re.IGNORECASE):
            return either_group(text)
        clauses = [part.strip(" ,") for part in re.split(r",?\s+and\s+", text, flags=re.IGNORECASE)]
        if len(clauses) > 1:
            return {"and": [additional(part) for part in clauses]}
        return predicate(text)

    # A generated edge case can combine a value list ("limited to region A or B")
    # with a second boolean clause ("with region is A, and either ... or ...").
    initial, extra = clause, None
    split = re.split(r",?\s+with\s+", clause, maxsplit=1, flags=re.IGNORECASE)
    if len(split) == 2:
        initial, extra = split[0].strip(), split[1].strip()
    elif kind == "with":
        initial, extra = "", clause

    result = []
    if initial:
        if kind == "where either":
            result.append(either_group(initial))
        else:
            result.append(predicate(initial, "notEquals" if kind == "excluding" else "equals"))
    if extra:
        result.append(additional(extra))
    if not result:
        raise UnresolvedRequest
    return result


def _orders(instructions, resolve, query, grain, ranking, rank_member):
    order = {}
    limit = None
    if ranking:
        limit = int(ranking["count"])
        order[rank_member] = "desc" if ranking["direction"].casefold() == "highest" else "asc"
    if grain:
        if not instructions or not re.fullmatch(
            r"sort from earliest to latest(?:, then by .+ in (?:ascending|descending) order)?",
            instructions[0], re.IGNORECASE,
        ):
            raise UnresolvedRequest
        order["Time.dateValue"] = "asc"
        then = re.search(r", then by (.+)", instructions.pop(0), re.IGNORECASE)
        if then:
            instructions.insert(0, f"Sort by {then[1]}")

    for instruction in instructions:
        sort = re.fullmatch(
            r"(sort|break ties) by (.+?) in (ascending|descending) order"
            r"(?: and return the first (\d+) rows)?", instruction, re.IGNORECASE,
        )
        cap = re.fullmatch(r"return at most (\d+) rows", instruction, re.IGNORECASE)
        if sort:
            if sort[1].casefold() == "break ties" and not ranking:
                raise UnresolvedRequest
            sort_members = _read_list(sort[2], resolve)
            if not set(sort_members) <= set(query["measures"] + query.get("dimensions", [])):
                raise UnresolvedRequest
            if set(order).intersection(sort_members):
                raise UnresolvedRequest
            order.update(dict.fromkeys(sort_members, "asc" if sort[3].casefold() == "ascending" else "desc"))
        elif not cap:
            raise UnresolvedRequest

        requested_limit = cap[1] if cap else sort[4]
        if requested_limit:
            if limit is not None:
                raise UnresolvedRequest
            limit = int(requested_limit)

    if order:
        query["order"] = order
    if limit is not None:
        if not 1 <= limit <= 10000:
            raise UnresolvedRequest
        query["limit"] = limit


def _compile(question, catalog):
    prompt = " ".join(question.strip().split()).rstrip(".?")
    prompt = re.sub(r"^for an end-to-end view,\s*", "", prompt, flags=re.IGNORECASE)
    ranking = _RANK.fullmatch(prompt)
    body = ranking["request"] if ranking else prompt
    trailing_filter = re.search(r",\s*with\s+(.+)$", body, re.IGNORECASE)
    if trailing_filter:
        trailing_filter_text = trailing_filter[1].strip().rstrip(".")
        body = body[:trailing_filter.start()].rstrip(" ,")
    else:
        trailing_filter_text = None
    body, *instructions = re.split(r"\.\s+(?=(?:sort|break ties|return)\b)", body, flags=re.IGNORECASE)
    body = re.sub(r"^(?:show(?: me)?|report|give me|break down|compare|calculate|what (?:is|was|are|were))\s+", "", body, flags=re.IGNORECASE)
    filter_clause = _FILTER.search(body)
    if filter_clause:
        body = body[:filter_clause.start()].rstrip(" ,")
    dates = _DATE_RANGE.search(body)
    if dates:
        body = body[:dates.start()]
    fiscal = _FISCAL_YEAR.search(body)
    if fiscal:
        body = body[:fiscal.start()]
    grouping = re.search(r",?\s+grouped by\s+(.+)$", body, re.IGNORECASE)
    if not grouping and not re.search(r"\b(day|week|month|quarter|year) by \1\b", body, re.I):
        grouping = re.search(r"\s+by\s+(.+)$", body, re.I)
    if grouping:
        body = body[:grouping.start()]

    grain = None
    scope_match = re.fullmatch(r"(.+?)\s+for\s+(.+)", body, re.IGNORECASE)
    if scope_match or ranking:
        fact = _scope(catalog, scope_match[2] if scope_match else ranking["scope"])
        if ranking and _scope(catalog, ranking["scope"]) != fact:
            raise UnresolvedRequest
        metric_text = scope_match[1] if scope_match else body
        grain_match = _GRAIN.search(metric_text)
        if grain_match:
            grain = grain_match[1].casefold()
            metric_text = metric_text[:grain_match.start()]
        measures = _read_list(metric_text, lambda label: _one(_members(catalog[fact], "measures", label)))
    else:
        def qualified_measure(text):
            match = re.fullmatch(r"(.+?)\s+from\s+(.+)", text, re.IGNORECASE)
            if match:
                return _one(_members(catalog[_scope(catalog, match[2])], "measures", match[1]))
            label = text.removeprefix("the ").rstrip("?")
            return _one([member for cube in catalog.values() for member in _members(cube, "measures", label)])

        measures = _read_list(body, qualified_measure)

    if len(set(measures)) != len(measures):
        raise UnresolvedRequest
    facts = list(dict.fromkeys(member.split(".")[0] for member in measures))

    def dimension(label):
        return _linked_dimensions(catalog, facts, label)

    query = {"measures": measures}
    if grouping:
        query["dimensions"] = _read_list(grouping[1], dimension)

    filters = []
    if grain or dates:
        if not grain or not dates or not all(
            any(j.get("target") == "Time" for j in catalog[fact].get("joins", [])) for fact in facts
        ):
            raise UnresolvedRequest
        start, end = [datetime.strptime(text.title(), "%B %d, %Y").date() for text in dates.groups()]
        if start > end:
            raise UnresolvedRequest
        if fiscal:
            year = int(fiscal[1])
            if (start, end) != (date(year - 1, 10, 1), date(year, 9, 30)):
                # Keep the explicit year as a separate filter for a narrower date window.
                filters.append({"member": dimension("fiscal year"), "operator": "equals", "values": [fiscal[1]]})
        query["timeDimensions"] = [{
            "dimension": "Time.dateValue", "granularity": grain,
            "dateRange": [start.isoformat(), end.isoformat()],
        }]
    elif fiscal:
        filters.append({"member": dimension("fiscal year"), "operator": "equals", "values": [fiscal[1]]})
    if filter_clause:
        filters.extend(_filters(filter_clause[1].casefold(), filter_clause[2], dimension, catalog))
    if trailing_filter_text:
        filters.extend(_filters("with", trailing_filter_text, dimension, catalog))
    if filters:
        query["filters"] = filters

    def order_member(label):
        candidates = [
            member for fact in facts for member in _members(catalog[fact], "measures", label)
            if member in measures
        ]
        if candidates:
            return _one(candidates)
        return dimension(label)

    rank_member = None
    if ranking:
        rank_member = order_member(ranking["metric"])
        if rank_member not in measures or not query.get("dimensions"):
            raise UnresolvedRequest
    _orders(instructions, order_member, query, grain, ranking, rank_member)
    return query


def compile_catalog_question(question, cubes):
    """Return a query only when the whole request maps to explicit catalog terms."""
    catalog = {cube["name"]: cube for cube in cubes}
    try:
        return _compile(question, catalog)
    except ValueError:
        return None

