"""Create metadata-grounded Ask AI challenge cohorts for ambiguity, filters and joins."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.five_pillar_benchmark import (  # noqa: E402
    QuestionBuilder, cube_client, digest, graph_from_schema, metadata, reference_plan,
)

BASE = ROOT / "tests/fixtures/five_pillar_questions_1600.jsonl"
OUT = ROOT / "tests/fixtures/five_pillar_edge_cases_6000.jsonl"
COHORTS = ("ambiguous_wording", "unusual_filter_logic", "complex_joins")


def load_base():
    return [json.loads(line) for line in BASE.read_text(encoding="utf-8").splitlines() if line.strip()]


def make_ambiguous_case(generator, index):
    facts = ("Variance", "Budget", "Forecast")
    shared = set.intersection(*(set(generator.joins(fact)) for fact in facts))
    dimensions = sorted(d for d in shared if not d.startswith("Time."))
    if not dimensions:
        raise RuntimeError("No grouping dimension is shared by actual, budget and forecast cubes")
    dim = dimensions[index % len(dimensions)]
    years = generator.filters["Time.fiscalYear"]
    year = years[(index // len(dimensions)) % len(years)]
    openers = ("Show", "Report", "Give me", "What is", "How much is", "Can you show", "I need",
               "Please pull", "Could you get", "I'd like", "Find", "Calculate")
    descriptions = ("premium", "total premium", "the premium", "premium amount", "premium figures",
                    "premium numbers", "premium performance", "premium results", "premium totals",
                    "premium volume", "premium levels", "premium values")
    group_phrases = ("by", "grouped by", "for each", "across")
    year_index = (index // len(dimensions)) % len(years)
    variant_index = index // (len(dimensions) * len(years))
    question = (
        f"{openers[variant_index % len(openers)]} "
        f"{descriptions[(variant_index // len(openers)) % len(descriptions)]} "
        f"{group_phrases[(variant_index // (len(openers) * len(descriptions))) % len(group_phrases)]} "
        f"{generator.title(dim)} for fiscal year {year}."
    )
    alternatives = []
    for fact, member in (("Variance", "actualPremium"), ("Budget", "budgetPremium"),
                         ("Forecast", "forecastPremium")):
        query = {
            "measures": [f"{fact}.{member}"], "dimensions": [dim],
            "filters": [{"member": "Time.fiscalYear", "operator": "equals", "values": [year]}],
            "order": {dim: "asc"},
        }
        label = "actual premium" if fact == "Variance" else f"{fact.lower()} premium"
        alternatives.append({"label": label, "query": query})
    expected = {
        "question": "Which premium do you mean: actual, budget, or forecast?",
        "options": ["actual premium", "budget premium", "forecast premium"],
        "plausible_interpretations": alternatives,
    }
    return {
        "question": question,
        "reference": alternatives[0]["query"],
        "expected_clarification": expected,
    }


def make_unusual_filter(generator, case, index):
    query = case["reference"]
    fact = query["measures"][0].split(".", 1)[0]
    candidates = [
        (name, values) for name, values in generator.filters.items()
        if name.split(".", 1)[0] in generator.graph.get(fact, ()) and values
    ]
    if len(candidates) < 2:
        return None
    first = candidates[index % len(candidates)]
    remaining = [pair for pair in candidates if pair[0] != first[0]]
    second = remaining[(index // len(candidates)) % len(remaining)]
    a, av = first
    b, bv = second
    avalue, bvalue = av[index % len(av)], bv[(index // 3) % len(bv)]
    operator = ("notEquals", "equals", "equals", "equals")[index % 4]
    left = {"member": a, "operator": operator, "values": [avalue]}
    right = {"member": b, "operator": "equals", "values": [bvalue]}
    mode = index % 3
    if mode == 0:
        node = {"and": [left, {"or": [right, {"member": a, "operator": "equals", "values": [av[(index + 1) % len(av)]]}]}]}
        description = f"{generator.title(a)} {('is not' if operator == 'notEquals' else 'is')} {avalue}, and either {generator.title(b)} is {bvalue} or {generator.title(a)} is {av[(index + 1) % len(av)]}"
    elif mode == 1:
        node = {"or": [left, right]}
        description = f"either {generator.title(a)} {('is not' if operator == 'notEquals' else 'is')} {avalue} or {generator.title(b)} is {bvalue}"
    else:
        node = {"and": [left, right]}
        description = f"{generator.title(a)} {('is not' if operator == 'notEquals' else 'is')} {avalue} and {generator.title(b)} is {bvalue}"
    query["filters"] = [*query.get("filters", []), node]
    case["question"] = case["question"].rstrip(".") + f", with {description}."
    case["filter_logic"] = {"pattern": ("and_or" if mode == 0 else "or" if mode == 1 else "and"), "intent": description}
    return case


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=OUT)
    parser.add_argument("--api", default="http://localhost:3000/api")
    parser.add_argument("--cube-host", default="localhost")
    parser.add_argument("--cube-port", type=int, default=4000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20261205)
    args = parser.parse_args()
    args.api = args.api.rstrip("/")
    client = cube_client(args)
    catalog = metadata(args.api)
    generator = QuestionBuilder(catalog, graph_from_schema(), client, args.seed)
    base = load_base()
    accepted = list(base)
    seen_questions = {item["question"].casefold() for item in accepted}
    seen_queries = {digest(item["reference"]) for item in accepted}
    sequence = Counter()
    rejects = Counter()

    def preflight(case):
        try:
            if case.get("expected_clarification"):
                joins = [reference_plan(cube_client(args), item["query"])
                         for item in case["expected_clarification"]["plausible_interpretations"]]
                return max(joins), None
            return reference_plan(cube_client(args), case["reference"]), None
        except (ValueError, requests.RequestException) as error:
            return None, str(error)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for cohort in COHORTS:
            cohort_cases = []
            index = 0
            while len(cohort_cases) < 2000:
                batch = []
                while len(batch) < min(24, 2000 - len(cohort_cases)):
                    if index > 2000 * 30:
                        raise RuntimeError(f"Could not generate 2,000 unique cases for {cohort}")
                    family = ("ranking", "filtered", "breakdown", "multi_fact", "time_series")[index % 5]
                    case = generator.make(family, index + 20000 + COHORTS.index(cohort) * 40000)
                    if cohort == "ambiguous_wording":
                        case = make_ambiguous_case(generator, index)
                    elif cohort == "unusual_filter_logic":
                        case = make_unusual_filter(generator, case, index)
                        if case is None:
                            index += 1
                            continue
                    else:
                        case = generator.make("deep_join", index + 80000)
                        if len(case["reference"].get("dimensions", [])) < 4:
                            index += 1
                            continue
                        dims = case["reference"]["dimensions"]
                        case["question"] = case["question"].replace("Which ", "For an end-to-end view, which ", 1)
                        case["join_dimensions"] = dims
                    case["cohort"] = cohort
                    fingerprint = digest(case["reference"])
                    question_key = case["question"].casefold()
                    if (fingerprint in seen_queries and not case.get("expected_clarification")) or question_key in seen_questions:
                        index += 1
                        continue
                    if not case.get("expected_clarification"):
                        seen_queries.add(fingerprint)
                    seen_questions.add(question_key)
                    batch.append(case)
                    index += 1
                for case, (joins, error) in zip(batch, pool.map(preflight, batch)):
                    if not error and cohort == "complex_joins" and joins < 6:
                        error = f"Complex-join cohort requires at least 6 compiled joins; got {joins}"
                    if error:
                        rejects[cohort] += 1
                        if not case.get("expected_clarification"):
                            seen_queries.discard(digest(case["reference"]))
                        seen_questions.discard(case["question"].casefold())
                        continue
                    sequence[cohort] += 1
                    case.update({
                        "family": cohort,
                        "id": f"{cohort}-{sequence[cohort]:04d}",
                        "sql_joins": joins,
                        "split": "holdout" if int(digest(case["reference"])[:8], 16) % 5 == 0 else "tuning",
                    })
                    cohort_cases.append(case)
                print(f"{cohort}: {len(cohort_cases)}/2000 accepted; {rejects[cohort]} SQL preflight rejects", flush=True)
            accepted.extend(cohort_cases)

    args.fixture.parent.mkdir(parents=True, exist_ok=True)
    raw = "".join(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n" for item in accepted).encode("utf-8")
    args.fixture.write_bytes(raw)
    print(json.dumps({
        "fixture": str(args.fixture), "total_questions": len(accepted),
        "preserved_original_questions": len(base),
        "added_by_cohort": {name: 2000 for name in COHORTS},
        "cohort_sql_joins": {
            name: {"min": min(x["sql_joins"] for x in accepted if x.get("cohort") == name),
                  "max": max(x["sql_joins"] for x in accepted if x.get("cohort") == name)}
            for name in COHORTS
        },
        "unique_questions": len({x["question"].casefold() for x in accepted}),
        "unique_references": len({digest(x["reference"]) for x in accepted}),
        "fixture_sha256": sha256(raw).hexdigest(),
    }, indent=2))


if __name__ == "__main__":
    main()
