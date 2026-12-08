"""Resolve country-scoped customer rankings to executable, catalog-backed choices."""

import json
import re
from decimal import Decimal

import requests

from agent.services.locked_schema_builder import (
    DEFAULT_LLM_TIMEOUT_SECONDS,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
)
from agent.tools.llm_client import post_ollama_chat


def _infer_choice(instruction, content, choices):
    """Constrain Llama to decisions the application can validate and execute."""
    try:
        data = post_ollama_chat(
            f"{DEFAULT_OLLAMA_BASE_URL}/api/chat",
            {
                "model": DEFAULT_OLLAMA_MODEL,
                "stream": True,
                "messages": [
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": content},
                ],
                "format": {
                    "type": "object",
                    "properties": {"choice": {"enum": choices, "type": "string"}},
                    "required": ["choice"],
                    "additionalProperties": False,
                },
                "options": {"temperature": 0, "num_predict": 96},
            },
            timeout=(min(5.0, DEFAULT_LLM_TIMEOUT_SECONDS), DEFAULT_LLM_TIMEOUT_SECONDS),
        )
        choice = json.loads(data["message"]["content"])["choice"]
        return choice if choice in choices else None
    except (requests.RequestException, KeyError, ValueError, TypeError):
        return None


def country_ranking(question, catalog, selection=None):
    words = question.casefold()
    if not re.search(r"\b(customers?|clients?|policyholders?)\b", words):
        return None
    direction = re.findall(r"\b(top|highest|largest|most|bottom|lowest|least|smallest)\b", words)
    if not direction:
        return None
    ascending = {"bottom", "lowest", "least", "smallest"}
    if len({word in ascending for word in direction}) != 1:
        return None
    sort = "asc" if direction[0] in ascending else "desc"
    members = {item["name"]: item for cube in catalog for field in ("measures", "dimensions")
               for item in cube.get(field, [])}
    groups = ["Customer.customerName", "Customer.customerCode"]
    if not all(group in members for group in groups):
        return None
    countries = [country for country in members.get("Country.countryName", {}).get("allowedValues") or []
                 if re.search(r"(?<!\w)" + re.escape(country) + r"(?!\w)", question, re.I)]
    if len(countries) != 1:
        return None
    country = countries[0]
    words = re.sub(re.escape(country.casefold()), " ", words)
    year_match = re.search(r"\b(?:fy\s*|fiscal year\s+)(20\d{2})\b", words)
    filters = [{"member": "Country.countryName", "operator": "equals", "values": [country]}]
    if year_match:
        filters.append({"member": "Time.fiscalYear", "operator": "equals", "values": [year_match[1]]})
        words = words[:year_match.start()] + words[year_match.end():]
    small_numbers = "one two three four five six seven eight nine ten".split()
    tokens = re.findall(r"\w+", words)
    counts = [int(token) if token.isdecimal() else small_numbers.index(token) + 1
              for token in tokens if token.isdecimal() or token in small_numbers]
    if len(counts) != 1 or not 1 <= counts[0] <= 10000:
        return None
    count = counts[0]
    scope = country + (f" for FY{year_match[1]}" if year_match else "")
    metrics = {"actual premium": "Variance.actualPremium", "actual claims": "Variance.actualClaims"}
    choices = {}
    for label, member in metrics.items():
        if member in members:
            title = f"Show the {'bottom' if sort == 'asc' else 'top'} {count} customers in {scope} by {label}"
            choices[title] = {"measures": [member], "dimensions": groups, "filters": filters,
                              "order": {member: sort, groups[1]: "asc"}, "limit": count}
    if not choices:
        return None
    if selection in choices:
        return choices[selection], [selection], "user_confirmed"
    # Compare meanings instead of matching a whole sentence. An unaccounted-for
    # qualifier requires confirmation even when the model endorses a candidate.
    neutral = set(("who which what are were was is the te in from of for by me show list identify rank "
                   "ranked had have has with paid paying pay total actual amount amounts customer customers "
                   "client clients policyholder policyholders premium premiums claim claims did please").split())
    remaining = set(tokens) - neutral - set(direction) - set(small_numbers) - {str(count)}
    terms = set(tokens)
    mentioned = [title for title in choices if
                 ({"premium", "premiums"} if title.endswith("premium") else {"claim", "claims"}) & terms]
    if remaining and not mentioned:
        return None
    inferred = _infer_choice(
        "Select the question with exactly the same meaning, including metric, filters, period and grouping. "
        "Ignore tense, word order and spelling mistakes. Select clarify if the metric is missing or scope differs.",
        json.dumps({"request": question, "questions": list(choices)}), [*choices, "clarify"])
    if len(mentioned) == 1 and not remaining and inferred in (None, "clarify", mentioned[0]):
        return choices[mentioned[0]], mentioned, "llama" if inferred == mentioned[0] else "schema_slots"
    if remaining and inferred not in choices:
        # Let the general compiler resolve other measures, dimensions and filters.
        return None
    options = mentioned or list(choices)
    if inferred in options:
        options = [inferred, *(title for title in options if title != inferred)]
    return None, options, "confirm"


def format_country_ranking(rows, query):
    if not rows:
        return None, False
    metric = query["measures"][0]
    label = "actual premium" if metric == "Variance.actualPremium" else "actual claims"
    scope = query["filters"][0]["values"][0]
    if len(query["filters"]) > 1:
        scope += " for FY" + query["filters"][1]["values"][0]
    if any(row.get(metric) is None or not row.get("Customer.customerName") for row in rows):
        return None, False
    order = "highest" if query["order"][metric] == "desc" else "lowest"
    # Let Llama choose the presentation. Insert names and amounts from the
    # ordered Cube rows afterwards so the model cannot swap or invent facts.
    style = _infer_choice("Choose a plain-English presentation for these ranked Cube results. "
                          "Prefer a sentence for short answers and a list for longer ones.",
                          json.dumps({"measure": label, "scope": scope, "rows": len(rows)}),
                          ["sentence", "numbered list"])
    pairs = [f"{row['Customer.customerName']} (${Decimal(str(row[metric])):,.2f})" for row in rows]
    intro = f"Customers in {scope} with the {order} {label}"
    if style == "sentence" and len(rows) <= 3:
        return f"{intro}, in order, are " + ", ".join(pairs) + ".", True
    return intro + ":\n" + "\n".join(f"{i}. {pair}" for i, pair in enumerate(pairs, 1)), bool(style)
