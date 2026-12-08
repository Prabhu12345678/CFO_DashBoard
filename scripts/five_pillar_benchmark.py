"""Build and score a live, metadata-grounded five-pillar Ask AI benchmark."""

from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from random import Random
import re
from statistics import quantiles
import sys
from time import perf_counter, sleep

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.tools.cubejs_client import create_cubejs_client

FIXTURE = ROOT / "tests/fixtures/five_pillar_questions.jsonl"
SCHEMA = ROOT / "docker/cubejs/schema"
PILOT_SIZE = 50
COUNTS = {
    "totals": 125, "breakdown": 160, "filtered": 155, "ranking": 125,
    "time_series": 120, "deep_join": 190, "multi_fact": 60, "semantic_view": 65,
}
RUBRIC = {
    "answer": "The dashboard returns a successful, grounded response with a consistent row count.",
    "measures": "The result uses all and only the reference measures.",
    "grouping": "The result uses the requested dimensions and segments at exactly the expected grain.",
    "scope": "Filter logic, operators, values and time period match the independent reference.",
    "ordering": "Sort priority, direction, limits and offsets match the question.",
    "rows": "Dimension keys, row multiplicity, nulls and every numeric value match live Cube data exactly.",
    "five_pillar": "The execution trace records the expected Cube query and evidence of SQL dry-run gating.",
    "clarification": "Genuinely ambiguous requests receive a specific clarification before any Cube query runs.",
    "intent_slots": "For ambiguous requests, the agent records the plausible measure, grouping, period, filters, and ranking choices it needs clarified.",
}
FACTS = {
    "Variance": "the insurance portfolio",
    "Budget": "the budget plan",
    "Forecast": "the forecast plan",
    "BalanceSheet": "the balance sheet",
}
PREFERRED_DIMENSIONS = {
    "BusinessLine": "businessLineName", "Country": "countryName", "Customer": "customerName",
    "Policy": "policyStatus", "Product": "productName", "Channel": "channelName",
    "Time": "fiscalYear", "Currency": "currencyCode", "Company": "companyName",
    "BusinessUnit": "buName", "Entity": "entityName", "Reinsurance": "treatyType",
}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def phrase(items):
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else items[0]


def metadata(api):
    response = requests.get(f"{api}/cubes/schema/compact", timeout=25)
    response.raise_for_status()
    return {cube["name"]: cube for cube in response.json()["cubes"]}


def graph_from_schema():
    graph = {}
    for path in sorted(SCHEMA.glob("*.js")):
        source = path.read_text(encoding="utf-8-sig")
        cube = re.search(r'(?m)^\s*cube\(\s*[\x60"\x27](\w+)', source)
        if cube:
            graph[cube[1]] = set()
            joins = re.search(r"(?ms)^  joins:\s*\{(.*?)^  \}", source)
            if joins:
                graph[cube[1]].update(re.findall(r"(?m)^    (\w+):\s*\{", joins[1]))
    return graph


def cube_client(args):
    return create_cubejs_client({"host": args.cube_host, "port": args.cube_port})


def load_rows(client, query):
    result = client.load(query)
    if not result.success:
        raise ValueError(result.error or "Cube could not load the reference query")
    return result.data


def reference_plan(client, query):
    response = client.get_sql(query)
    sql = response.get("sql")
    if isinstance(sql, dict):
        sql = sql.get("sql")
    if not isinstance(sql, list) or not sql or not isinstance(sql[0], str):
        raise ValueError("Cube did not compile the reference query")
    return len(re.findall(r"\bJOIN\b", sql[0], re.IGNORECASE))


class QuestionBuilder:
    def __init__(self, catalog, graph, client, seed):
        self.random = Random(seed)
        self.graph = graph
        self.catalog = catalog
        self.members = {
            item["name"]: item
            for cube in catalog.values()
            for key in ("measures", "dimensions")
            for item in cube[key]
        }
        self.facts = [name for name in FACTS if name in catalog]
        self.views = [name for name, cube in catalog.items() if cube["type"] == "view" and cube["measures"]]
        self.filters = {}
        for member in ("BusinessLine.businessLineName", "Country.countryName", "Country.region", "Time.fiscalYear"):
            query = {"dimensions": [member], "order": {member: "asc"}}
            if member == "Time.fiscalYear":
                query["measures"] = ["Variance.recordCount"]
            self.filters[member] = [
                str(row[member]) for row in load_rows(client, query) if row.get(member) is not None
            ]
        self.dimensions = {
            name: self.pick_dimension(cube["dimensions"])
            for name, cube in catalog.items() if cube["type"] != "view"
        }

    def title(self, name):
        return self.members[name]["title"].lower()

    def pick_dimension(self, dimensions):
        visible = [
            member["name"] for member in dimensions
            if member["type"] in {"string", "number"}
            and not re.search(r"\b(id|key|description|notes)\b", member["title"], re.I)
        ]
        if not visible:
            return None
        cube = visible[0].split(".")[0]
        preferred = f"{cube}.{PREFERRED_DIMENSIONS.get(cube)}"
        if preferred in visible:
            return preferred
        return next((member for member in visible if member.endswith("Name")), visible[0])

    def measures(self, fact):
        return [m["name"] for m in self.catalog[fact]["measures"]]

    def joins(self, fact):
        return [
            self.dimensions[cube] for cube in sorted(self.graph.get(fact, ()))
            if self.dimensions.get(cube)
        ]

    def metric_phrase(self, measures, multi_fact=False):
        return phrase([
            f"{self.title(m)} from {FACTS[m.split('.')[0]]}" if multi_fact else self.title(m)
            for m in measures
        ])

    def period_clause(self, fact):
        years = self.filters["Time.fiscalYear"]
        if "Time" not in self.graph.get(fact, ()) or not years:
            return [], ""
        year = self.random.choice(years)
        return [{"member": "Time.fiscalYear", "operator": "equals", "values": [year]}], f" in fiscal year {year}"

    def make(self, family, index):
        rng = self.random
        fact = self.facts[index % len(self.facts)]
        measures = rng.sample(self.measures(fact), rng.choice([1, 1, 2, 3]))
        dimensions, filters, time_dimensions, order = [], [], [], {}
        limit = None
        suffix = ""
        scope = FACTS[fact]
        grouping = self.joins(fact)

        if family == "totals":
            if index % 3:
                filters, suffix = self.period_clause(fact)
        elif family == "time_series":
            year = int(rng.choice(self.filters["Time.fiscalYear"]))
            grain = ["month", "quarter", "day", "year"][index % 4]
            time_dimensions = [{
                "dimension": "Time.dateValue", "granularity": grain,
                "dateRange": [f"{year - 1}-10-01", f"{year}-09-30"],
            }]
            order["Time.dateValue"] = "asc"
            suffix = f" for fiscal year {year}, from October 1, {year - 1} through September 30, {year}"
            if index % 3:
                dimensions = rng.sample([d for d in grouping if not d.startswith("Time.")], 1)
        elif family == "multi_fact":
            options = [
                group for width in range(2, len(self.facts) + 1) for group in combinations(self.facts, width)
            ]
            facts = options[index % len(options)]
            measures = [rng.choice(self.measures(name)) for name in facts]
            shared = sorted(set.intersection(*(set(self.joins(name)) for name in facts)))
            if shared:
                dimensions = rng.sample(shared, rng.randint(1, min(3, len(shared))))
            filters, suffix = self.period_clause(facts[0])
        elif family == "semantic_view":
            fact = self.views[index % len(self.views)]
            scope = f"the {re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', fact)}"
            measures = rng.sample(self.measures(fact), min(len(measures), len(self.measures(fact))))
            candidates = [
                d["name"] for d in self.catalog[fact]["dimensions"]
                if d["type"] != "time" and d["name"].endswith(("Name", "Category", "region", "fiscalYear"))
            ]
            dimensions = rng.sample(candidates, min(len(candidates), 1 + index % 3))
        elif family == "deep_join":
            fact = ["Variance", "Budget", "Forecast"][index % 3]
            scope = FACTS[fact]
            grouping = self.joins(fact)
            measures = rng.sample(self.measures(fact), len(measures))
            width = 3 + index // 3 % (len(grouping) - 2)
            dimensions = rng.sample(grouping, width)
            filters, suffix = self.period_clause(fact)
            limit = rng.choice([8, 12, 20, 30])
            order = {measures[0]: "desc", **dict.fromkeys(dimensions, "asc")}
        else:
            size = min(len(grouping), 1 + index % 3)
            dimensions = rng.sample(grouping, size)
            if family in {"filtered", "ranking"}:
                filters, suffix = self.period_clause(fact)
                candidates = [
                    (member, values) for member, values in self.filters.items()
                    if member != "Time.fiscalYear" and member.split(".")[0] in self.graph.get(fact, ())
                    and values
                ]
                member, values = rng.choice(candidates)
                if index % 5 == 0 and len(candidates) > 1:
                    other, other_values = rng.choice([pair for pair in candidates if pair[0] != member])
                    first, second = rng.choice(values), rng.choice(other_values)
                    filters.append({"or": [
                        {"member": member, "operator": "equals", "values": [first]},
                        {"member": other, "operator": "equals", "values": [second]},
                    ]})
                    suffix += f" where either {self.title(member)} is {first} or {self.title(other)} is {second}"
                else:
                    selected = rng.sample(values, min(len(values), 2 if index % 3 == 0 else 1))
                    operator = "notEquals" if index % 4 == 0 else "equals"
                    filters.append({"member": member, "operator": operator, "values": selected})
                    verb = "excluding" if operator == "notEquals" else "limited to"
                    suffix += f" {verb} {self.title(member)} " + " or ".join(selected)
            if family == "ranking":
                direction = "asc" if index % 2 else "desc"
                limit = rng.choice([3, 5, 7, 10])
                order = {measures[0]: direction, **dict.fromkeys(dimensions, "asc")}

        # The default Cube row cap can hide omissions. Bound every wide table explicitly.
        if not limit and not time_dimensions and len(dimensions) >= 2:
            limit = 50
            order = dict.fromkeys(dimensions, "asc")
        if time_dimensions and dimensions:
            limit = 500
            order.update(dict.fromkeys(dimensions, "asc"))

        query = {"measures": measures}
        if dimensions:
            query["dimensions"] = dimensions
        if filters:
            query["filters"] = filters
        if time_dimensions:
            query["timeDimensions"] = time_dimensions
        if order:
            query["order"] = order
        if limit:
            query["limit"] = limit

        metrics = self.metric_phrase(measures, multi_fact=family == "multi_fact")
        groups = phrase([self.title(d) for d in dimensions]) if dimensions else ""
        if family == "time_series":
            question = f"Show {metrics} {grain} by {grain} for {scope}"
        elif family == "multi_fact":
            question = f"Compare {metrics}"
        elif family in {"ranking", "deep_join"}:
            direction_word = "highest" if order[measures[0]] == "desc" else "lowest"
            question = f"Which {limit} combinations have the {direction_word} {self.title(measures[0])} in {scope}? Report {metrics}"
        else:
            verb = ["Show", "Report", "Give me", "Break down"][index % 4]
            question = f"{verb} {metrics} for {scope}"
        if groups:
            question += f", grouped by {groups}"
        question += suffix
        if family in {"ranking", "deep_join"}:
            question += f". Break ties by {groups} in ascending order"
        elif limit and not time_dimensions:
            question += f". Sort by {groups} in ascending order and return the first {limit} rows"
        elif time_dimensions:
            question += ". Sort from earliest to latest"
            if groups:
                question += f", then by {groups} in ascending order. Return at most {limit} rows"
        return {"question": question + ".", "reference": query}


def filters_signature(filters):
    result = []
    for node in filters:
        if "and" in node:
            result.extend(filters_signature(node["and"]))
        elif "or" in node:
            result.append(("or", tuple(sorted(
                (filters_signature([child]) for child in node["or"]), key=repr,
            ))))
        else:
            result.append((
                node.get("member") or node.get("dimension"), node.get("operator"),
                tuple(sorted(str(value) for value in node.get("values") or [])),
            ))
    return tuple(sorted(result, key=repr))


def query_checks(expected, actual):
    def order(query):
        value = query.get("order") or {}
        return tuple(map(tuple, value.items() if isinstance(value, dict) else value))

    def grouping(query):
        return Counter(query.get("dimensions") or []), Counter(query.get("segments") or [])

    def time_scope(query):
        return Counter(canonical(item) for item in query.get("timeDimensions") or [])

    return {
        "measures": Counter(expected.get("measures") or []) == Counter(actual.get("measures") or []),
        "grouping": grouping(expected) == grouping(actual),
        "scope": (
            filters_signature(expected.get("filters") or []) == filters_signature(actual.get("filters") or [])
            and time_scope(expected) == time_scope(actual)
            and (expected.get("timezone") or "UTC") == (actual.get("timezone") or "UTC")
            and bool(expected.get("ungrouped")) == bool(actual.get("ungrouped"))
        ),
        "ordering": (
            order(expected) == order(actual)
            and expected.get("limit") == actual.get("limit")
            and (expected.get("offset") or 0) == (actual.get("offset") or 0)
        ),
    }


def reference_keys(query):
    times = [
        f"{item['dimension']}.{item['granularity']}" for item in query.get("timeDimensions", [])
        if item.get("granularity")
    ]
    return [*query.get("dimensions", []), *times], query["measures"]


def results_signature(rows, query):
    dims, measures = reference_keys(query)
    result = []
    for row in rows:
        dims_values = tuple(row[member] for member in dims)
        metrics = tuple(None if row[member] is None else Decimal(str(row[member])) for member in measures)
        if any(value is not None and not value.is_finite() for value in metrics):
            raise ValueError("Result contains a non-finite measure")
        result.append((dims_values, metrics, row.get("rank")))
    return result if query.get("order") else Counter(result)


def matches_query(expected, observed):
    return all(query_checks(expected, observed).values())


def authored_cases():
    actual = {"measures": ["Variance.actualPremium"]}
    premium_order = {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"}
    customer_dims = ["Customer.customerName", "Customer.customerCode"]
    group = "BusinessLine.businessLineName"
    return {
        "totals": [{
            "question": "Calculate the actual premium total.",
            "reference": actual,
        }],
        "breakdown": [{
            "question": "What is our forecast accuracy by business line?",
            "reference": {
                "measures": [f"Variance.{name}" for name in (
                    "forecastAccuracyPremium", "forecastAccuracyClaims", "forecastAccuracyProfit",
                    "actualPremium", "forecastPremium", "forecastVarPremium",
                )],
                "dimensions": [group],
                "filters": [{"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}],
                "order": {group: "asc"},
            },
        }],
        "ranking": [
            {"question": "top 3 clients paying heigest premium by any business line?",
             "reference": {**actual, "dimensions": customer_dims, "order": premium_order, "limit": 3}},
            {"question": "top 3 clients paying highest premium for each business line?",
             "partition": group,
             "reference": {**actual, "dimensions": [group, "Customer.customerCode", "Customer.customerName"],
                           "filters": [], "order": premium_order, "limit": 3}},
        ],
        "filtered": [{
            "question": "Show actual premium for Health in FY2025.",
            "reference": {**actual, "filters": [
                {"member": group, "operator": "equals", "values": ["Health"]},
                {"member": "Time.fiscalYear", "operator": "equals", "values": ["2025"]},
            ]},
        }],
    }


def split_key(query):
    """Keep variants of the same query shape together across tuning and holdout."""
    def filter_shape(node):
        for operator in ("and", "or"):
            if operator in node:
                return {operator: sorted(map(filter_shape, node[operator]), key=canonical)}
        return {"member": node.get("member"), "operator": node.get("operator")}

    return {
        "measures": sorted(query["measures"]), "dimensions": sorted(query.get("dimensions", [])),
        "filters": sorted(map(filter_shape, query.get("filters", [])), key=canonical),
        "time_grain": sorted(
            (item["dimension"], item.get("granularity", "")) for item in query.get("timeDimensions", [])
        ),
        "order": list((query.get("order") or {}).items()),
    }


def build(args):
    base = (
        [json.loads(line) for line in args.extend_from.read_bytes().splitlines() if line.strip()]
        if args.extend_from else []
    )
    family_sizes = Counter(case["family"] for case in base)
    original_size = sum(COUNTS.values())
    additional = args.size - len(base)
    if additional <= 0 or set(family_sizes) - COUNTS.keys():
        raise ValueError("Build size must exceed the base corpus size, and all base families must be supported")
    quotas = {family: additional * count // original_size for family, count in COUNTS.items()}
    remainders = sorted(COUNTS, key=lambda family: additional * COUNTS[family] % original_size, reverse=True)
    for family in remainders[:additional - sum(quotas.values())]:
        quotas[family] += 1
    client = cube_client(args)
    catalog = metadata(args.api)
    graph = graph_from_schema()
    generator = QuestionBuilder(catalog, graph, client, args.seed)
    seen_queries = {digest(case["reference"]) for case in base}
    seen_questions = {case["question"].casefold() for case in base}
    accepted = list(base)
    rejected = Counter()
    authored = authored_cases()

    def preflight(case):
        try:
            joins = reference_plan(cube_client(args), case["reference"])
            if args.verify_data:
                read_oracle(cube_client(args), case)
            return joins, None
        except (ValueError, requests.RequestException) as error:
            return None, str(error)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for family, quota in quotas.items():
            cases = []
            initial = list(authored.get(family, []))
            index = 0
            while len(cases) < quota:
                batch = []
                while len(batch) < min(16, quota - len(cases)):
                    if index > quota * 20:
                        raise ValueError(f"Only {len(cases)} compiler-approved cases found for {family}")
                    case = initial.pop(0) if initial else generator.make(family, index)
                    index += 1
                    fingerprint = digest(case["reference"])
                    normalized_question = case["question"].casefold()
                    if fingerprint in seen_queries or normalized_question in seen_questions:
                        continue
                    seen_queries.add(fingerprint)
                    seen_questions.add(normalized_question)
                    batch.append(case)
                for case, (joins, error) in zip(batch, pool.map(preflight, batch)):
                    if error:
                        rejected[family] += 1
                    else:
                        case["family"] = family
                        case["sql_joins"] = joins
                        case["split"] = "holdout" if int(digest(split_key(case["reference"]))[:8], 16) % 5 == 0 else "tuning"
                        case["id"] = f"{family}-{family_sizes[family] + len(cases) + 1:03d}"
                        cases.append(case)
            accepted.extend(cases)
            print(f"{family}: {len(cases)} accepted, {rejected[family]} rejected", flush=True)

    args.fixture.parent.mkdir(parents=True, exist_ok=True)
    with args.fixture.open("w", encoding="utf-8", newline="\n") as output:
        for case in accepted:
            output.write(json.dumps(case, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(json.dumps({
        "questions": len(accepted), "schema_cubes": len(catalog), "schema_sha256": digest(catalog),
        "fixture": str(args.fixture), "max_sql_joins": max(case["sql_joins"] for case in accepted),
        "preserved": len(base), "new_queries_compiled": additional, "new_reference_data_checked": args.verify_data,
    }, indent=2))


def read_oracle(client, case):
    query = case["reference"]
    group = case.get("partition")
    if not group:
        return load_rows(client, query), [query]
    discovery = {"measures": ["Variance.recordCount"], "dimensions": [group],
                 "filters": query.get("filters") or [], "order": {group: "asc"}}
    partitions = load_rows(client, discovery)
    queries, result = [discovery], []
    for item in partitions:
        value = item[group]
        clause = {"member": group, "operator": "notSet"} if value is None else {
            "member": group, "operator": "equals", "values": [str(value)],
        }
        scoped = {**query, "filters": [*(query.get("filters") or []), clause]}
        queries.append(scoped)
        result.extend({**row, "rank": rank} for rank, row in enumerate(load_rows(client, scoped), 1))
    return result, queries


def score(case, response, reference_rows, reference_queries):
    expected = case["reference"]
    actual = response.get("query") or {}
    rows = response.get("data") or []
    checks = query_checks(expected, actual)
    checks["answer"] = (
        response.get("success") is True and response.get("grounding_verified") is True
        and response.get("row_count") == len(rows)
    )
    try:
        checks["rows"] = results_signature(reference_rows, expected) == results_signature(rows, expected)
    except (ValueError, ArithmeticError, KeyError, TypeError):
        checks["rows"] = False
    trace = response.get("pipeline_trace") or {}
    executed = trace.get("executed_cube_queries") or []
    checks["five_pillar"] = (
        str(response.get("query_source") or "").startswith("Five-pillar agent")
        and len(executed) == len(reference_queries)
        and all(matches_query(target, observed) for target, observed in zip(reference_queries, executed))
        and (bool(case.get("partition")) or trace.get("sql_dry_run_passed") is True)
    )
    checks["clarification"] = response.get("needs_clarification") is not True
    return checks


def intent_slots_match(case, response):
    slots = response.get("intent_slots") or {}
    expected = case.get("expected_clarification")
    queries = (
        [item["query"] for item in expected.get("plausible_interpretations", [])]
        if expected else [case["reference"]]
    )
    expected_measures = {member for query in queries for member in query.get("measures", [])}
    expected_groups = {member for query in queries for member in query.get("dimensions", [])}
    def filter_members(nodes):
        members = set()
        for node in nodes or []:
            if not isinstance(node, dict):
                continue
            if node.get("member"):
                members.add(node["member"])
            for key in ("and", "or"):
                members.update(filter_members(node.get(key)))
        return members

    expected_filters = {member for query in queries for member in filter_members(query.get("filters"))}
    actual_measures = set(slots.get("measures") or slots.get("measure_candidates") or [])
    actual_groups = set(slots.get("grouping") or [])
    actual_filters = " ".join(map(str, slots.get("filters") or []))
    actual_period = str(slots.get("period") or "")
    years = {
        str(value) for query in queries for node in query.get("filters", [])
        if node.get("member") == "Time.fiscalYear" for value in node.get("values", [])
    }
    measure_ok = bool(expected_measures) and expected_measures.issubset(actual_measures)
    grouping_ok = expected_groups.issubset(actual_groups)
    filters_ok = all(member in actual_filters for member in expected_filters)
    period_ok = not years or all(year in actual_period for year in years)
    ranking_expected = any(
        query.get("limit") and set(query.get("order", {})).intersection(query.get("measures", []))
        for query in queries
    )
    ranking_ok = not ranking_expected or bool(slots.get("ranking"))
    return measure_ok and grouping_ok and filters_ok and period_ok and ranking_ok


def score_clarification(case, response):
    expected = case["expected_clarification"]
    question = response.get("clarification_question") or ""
    trace = response.get("pipeline_trace") or {}
    actual_options = set(response.get("clarification_options") or [])
    expected_options = set(expected["options"])
    return {
        "clarification": (
            response.get("needs_clarification") is True
            and response.get("question_intent") == "clarification_needed"
            and bool(question.strip())
            and all(option.split()[0] in question.casefold() for option in expected["options"])
            and expected_options.issubset(actual_options)
            and response.get("success") is False
            and response.get("query") == {}
            and response.get("data") == []
            and response.get("row_count") == 0
            and not (trace.get("executed_cube_queries") or [])
        ),
        "intent_slots": intent_slots_match(case, response),
    }


def evaluate(args, case):
    result = {
        "id": case["id"], "question": case["question"], "family": case["family"],
        "split": case["split"], "sql_joins": case["sql_joins"],
        "expected_query": case["reference"],
        "expected_clarification": case.get("expected_clarification"),
        "checks": {},
    }
    if not case.get("expected_clarification"):
        try:
            reference_rows, reference_queries = read_oracle(cube_client(args), case)
            result["reference_row_count"] = len(reference_rows)
        except (requests.RequestException, ValueError, TypeError, KeyError) as error:
            return {**result, "failure": "reference_error", "error": str(error)}

    started = perf_counter()
    try:
        response = requests.post(f"{args.api}/query/natural-language", json={
            "question": case["question"], "context": {"dashboard_agent": True},
        }, timeout=args.timeout)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as error:
        failed_response = getattr(error, "response", None)
        error_detail = str(error)
        if failed_response is not None and failed_response.text:
            error_detail += f"; response_body={failed_response.text[:1000]}"
        return {
            **result, "latency_ms": round((perf_counter() - started) * 1000, 2),
            "failure": "request_timeout" if isinstance(error, requests.Timeout) else "request_error",
            "error": error_detail,
        }
    latency_ms = round((perf_counter() - started) * 1000, 2)
    try:
        checks = (
            score_clarification(case, payload)
            if case.get("expected_clarification")
            else score(case, payload, reference_rows, reference_queries)
        )
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        return {**result, "latency_ms": latency_ms, "failure": "malformed_response", "error": str(error)}
    trace = payload.get("pipeline_trace") or {}
    payload_error = str(payload.get("error") or "")
    inference_timeout = "local llm inference failed or timed out" in payload_error.casefold()
    failure = None if all(checks.values()) else (
        "inference_timeout" if inference_timeout else
        "clarification_mismatch" if case.get("expected_clarification") else
        "engine_error" if not payload.get("success") else "accuracy_mismatch"
    )
    return {
        **result, "latency_ms": latency_ms, "checks": checks, "failure": failure,
        "query_source": payload.get("query_source"), "attempts": trace.get("attempts"),
            "error": payload_error or None, "actual_query": payload.get("query"),
        "actual_row_count": payload.get("row_count"),
    }


def summarize(results, slo_ms):
    latencies = sorted(row["latency_ms"] for row in results if "latency_ms" in row)
    passed = sum(bool(row["checks"]) and all(row["checks"].values()) for row in results)
    total = len(results)
    percentiles = quantiles(latencies, n=100, method="inclusive") if len(latencies) > 1 else latencies * 99
    return {
        "total": total, "passed": passed, "accuracy_pct": round(100 * passed / total, 4) if total else None,
        "checks": {
            name: {
                "passed": sum(row["checks"][name] for row in results if name in row["checks"]),
                "total": sum(name in row["checks"] for row in results),
            }
            for name in RUBRIC
        },
        "failures": dict(Counter(row["failure"] for row in results if row.get("failure"))),
        "empty_references": sum(row.get("reference_row_count") == 0 for row in results),
        "latency_ms": {
            "p50": round(percentiles[49], 2), "p95": round(percentiles[94], 2),
            "p99": round(percentiles[98], 2),
        } if percentiles else {},
        "latency_slo_ms": slo_ms,
        "within_slo": sum(row.get("latency_ms", float("inf")) <= slo_ms for row in results),
    }


def selection_split(args):
    return args.split or ("all" if args.full or args.case else "tuning")


def selected_cases(args, cases):
    split = selection_split(args)
    selected = [case for case in cases if split == "all" or case["split"] == split]
    if args.case:
        selected = [case for case in selected if case["id"] in args.case]
        if {case["id"] for case in selected} != set(args.case):
            raise ValueError("A requested case ID is missing from the selected split")
        return selected
    if not args.full:
        count = PILOT_SIZE if args.sample is None else args.sample
        if not 1 <= count <= len(selected):
            raise ValueError(f"Sample size must be between 1 and {len(selected)} for the {split} split")
        authored_counts = {family: len(items) for family, items in authored_cases().items()}
        family_names = list(dict.fromkeys([*COUNTS, *(case["family"] for case in selected)]))
        families = {
            family: sorted(
                [case for case in selected if case["family"] == family],
                key=lambda case: (
                    int(case["id"].rsplit("-", 1)[1]) > authored_counts.get(family, 0),
                    case["sql_joins"], case["id"],
                ),
            ) for family in family_names
        }
        selected = []
        while len(selected) < count and any(families.values()):
            for family in families.values():
                if family and len(selected) < count:
                    selected.append(family.pop(0))
    return selected


def run(args):
    ready_deadline = perf_counter() + 120
    while True:
        try:
            ready = requests.get(f"{args.api}/readyz", timeout=2)
            if ready.ok:
                break
        except requests.RequestException:
            pass
        if perf_counter() >= ready_deadline:
            raise RuntimeError(f"Agent API did not become ready at {args.api}/readyz within 120 seconds")
        sleep(1)

    raw = args.fixture.read_bytes()
    cases = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("The benchmark fixture must contain unique case IDs")
    selected = selected_cases(args, cases)
    if not selected:
        raise ValueError("No benchmark cases selected")
    split = selection_split(args)
    scope = f"{split}_{len(selected)}"
    if args.case:
        scope = f"cases_{digest([case['id'] for case in selected])[:10]}"
    default_stem = ROOT / "logs" / f"five_pillar_benchmark_{scope}"
    checkpoint_path = args.checkpoint or default_stem.with_suffix(".checkpoint.jsonl")
    report_path = args.report or default_stem.with_suffix(".json")
    run_key = digest({
        "fixture_sha256": sha256(raw).hexdigest(), "api": args.api, "cube": [args.cube_host, args.cube_port],
        "ids": [case["id"] for case in selected], "timeout": args.timeout,
    })
    records = {}
    if checkpoint_path.exists():
        lines = checkpoint_path.read_text(encoding="utf-8").splitlines()
        if not lines or json.loads(lines[0]) != {"run_key": run_key}:
            raise ValueError("Checkpoint belongs to a different run. Choose a new checkpoint path.")
        for line in lines[1:]:
            row = json.loads(line)
            records[row["id"]] = row
    else:
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_path.write_text(json.dumps({"run_key": run_key}) + "\n", encoding="utf-8")

    pending = [case for case in selected if case["id"] not in records]
    with (
        checkpoint_path.open("a", encoding="utf-8", newline="\n") as checkpoint,
        ThreadPoolExecutor(max_workers=args.workers) as pool,
    ):
        for start in range(0, len(pending), args.workers):
            batch = pending[start:start + args.workers]
            for future in as_completed(pool.submit(evaluate, args, case) for case in batch):
                row = future.result()
                records[row["id"]] = row
                checkpoint.write(json.dumps(row, ensure_ascii=False) + "\n")
                checkpoint.flush()
                print(f"{len(records)}/{len(selected)} {row['id']}: {row.get('failure') or 'pass'}", flush=True)

    results = [records[case["id"]] for case in selected]
    overall = summarize(results, args.slo_ms)
    report = {
        "corpus_size": len(cases), "fixture_sha256": sha256(raw).hexdigest(), "split": split,
        "stage_size": len(selected), "stage_gate_passed": overall["passed"] == len(selected),
        "request_timeout_seconds": args.timeout, "concurrency": args.workers,
        "complete_corpus": len(results) == len(cases), "rubric": RUBRIC, "overall": overall,
        "release_gate_passed": len(results) == len(cases) and overall["passed"] == len(cases),
        "coverage": {
            "min_compiled_sql_joins": min(case["sql_joins"] for case in cases),
            "max_compiled_sql_joins": max(case["sql_joins"] for case in cases),
            "corpus_by_family": dict(Counter(case["family"] for case in cases)),
            "clarification_cases": sum(bool(case.get("expected_clarification")) for case in cases),
        },
        "by_family": {
            family: summarize([row for row in results if row["family"] == family], args.slo_ms)
            for family in sorted({row["family"] for row in results})
        },
        "by_split": {
            split: summarize([row for row in results if row["split"] == split], args.slo_ms)
            for split in ("tuning", "holdout")
        },
        "by_join_band": {
            f"{low}–{high}": summarize(
                [row for row in results if low <= row["sql_joins"] <= high], args.slo_ms,
            ) for low, high in ((0, 0), (1, 2), (3, 5), (6, 10), (11, 20), (21, 10000))
        },
        "cases": results,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(overall, indent=2))
    print(f"Report: {report_path}")
    return 0 if overall["passed"] == overall["total"] else 1


def export_tuning(args):
    raw = args.fixture.read_bytes()
    cases = {case["id"]: case for case in map(json.loads, raw.splitlines())}
    report = json.loads(args.report.read_text(encoding="utf-8"))
    if report.get("fixture_sha256") != sha256(raw).hexdigest():
        raise ValueError("The score report was generated from a different question fixture")
    candidates = []
    for result in report["cases"]:
        case = cases[result["id"]]
        if (
            case["split"] != "tuning" or case.get("partition") or case.get("expected_clarification")
            or result.get("failure") not in {"accuracy_mismatch", "engine_error", "request_timeout"}
            or result.get("reference_row_count", 0) == 0
        ):
            continue
        query = dict(case["reference"])
        if "order" in query:
            query["order"] = [
                {"member": member, "direction": direction} for member, direction in query["order"].items()
            ]
        expected = {"status": "COMPLETE", "clarification_needed": "", "query": query}
        candidates.append({"messages": [
            {"role": "user", "content": case["question"]},
            {"role": "assistant", "content": json.dumps(expected, ensure_ascii=False)},
        ]})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in candidates), encoding="utf-8")
    print(f"Exported {len(candidates)} tuning examples. Holdout questions and expected result rows were excluded.")
    return 0


def main():
    parser = ArgumentParser(description=__doc__)
    # Benchmark the FastAPI service directly; routing load through Vite can
    # retain stale container DNS after agent-api restarts and create proxy 500s.
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--cube-host", default="localhost")
    parser.add_argument("--cube-port", type=int, default=4000)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--workers", type=int, default=4)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="Generate and compile metadata-grounded questions")
    build_parser.add_argument("--size", type=int, default=sum(COUNTS.values()), help="Total output corpus size")
    build_parser.add_argument("--extend-from", type=Path, help="Preserve cases from an existing fixture")
    build_parser.add_argument("--seed", type=int, default=20261205)
    build_parser.add_argument("--verify-data", action="store_true", help="Also load every independent reference")
    run_parser = commands.add_parser("run", help="Benchmark the dashboard's five-pillar route against Cube")
    run_parser.add_argument("--split", choices=("all", "tuning", "holdout"), help="Select the corpus split")
    selection = run_parser.add_mutually_exclusive_group()
    selection.add_argument("--sample", type=int, help=f"Size of the stratified stage, default {PILOT_SIZE}")
    selection.add_argument("--full", action="store_true", help="Run every case in the selected split")
    selection.add_argument("--case", action="append", help="Run a specific case ID. Repeat to select more.")
    run_parser.add_argument("--timeout", type=float, default=125)
    run_parser.add_argument("--slo-ms", type=int, default=15000)
    run_parser.add_argument("--checkpoint", type=Path, help="Override the stage checkpoint path")
    run_parser.add_argument("--report", type=Path, help="Override the stage report path")
    export_parser = commands.add_parser("export-tuning", help="Export failed tuning examples with verified Cube targets")
    export_parser.add_argument("--report", type=Path, required=True)
    export_parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.workers < 1 or getattr(args, "timeout", 1) <= 0 or getattr(args, "slo_ms", 1) <= 0:
        parser.error("Workers, timeout and latency SLO must be positive")
    args.api = args.api.rstrip("/")
    load_dotenv(ROOT / ".env")
    try:
        if args.command == "build":
            build(args)
            return 0
        if args.command == "export-tuning":
            return export_tuning(args)
        return run(args)
    except (OSError, ValueError, requests.RequestException) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())


