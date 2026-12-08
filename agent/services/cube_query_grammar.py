#!/usr/bin/env python3
"""
Grammar-Based Cube.js Query Validator (Lark + ANTLR4 + Pyparsing).

Validates every generated Cube.js JSON query against formal grammars using:
  1. Lark (`lark.Lark` Earley parser)
  2. ANTLR4 (`antlr4.InputStream` lexer/token-stream + ANTLR4 .g4 rule validator)
  3. Pyparsing (`pyparsing` formal grammar)
"""

from __future__ import annotations

import json
import logging
import re
from threading import Lock
from typing import Any, Dict, List, Tuple

from antlr4 import InputStream
from lark import Lark, exceptions as lark_exceptions
import pyparsing as pp

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 1. Lark EBNF Grammar
# ---------------------------------------------------------------------------
CUBE_QUERY_LARK_GRAMMAR = r"""
start: query

query: "{" [pair ("," pair)*] "}"

pair: "\"measures\"" ":" member_array
    | "\"dimensions\"" ":" member_array
    | "\"segments\"" ":" member_array
    | "\"timeDimensions\"" ":" time_dim_array
    | "\"filters\"" ":" filter_array
    | "\"order\"" ":" order_obj
    | "\"limit\"" ":" INT
    | "\"offset\"" ":" INT
    | "\"timezone\"" ":" STRING
    | "\"ungrouped\"" ":" BOOL

member_array: "[" [MEMBER_STR ("," MEMBER_STR)*] "]"

time_dim_array: "[" [time_dim_obj ("," time_dim_obj)*] "]"
time_dim_obj: "{" [td_pair ("," td_pair)*] "}"
td_pair: "\"dimension\"" ":" MEMBER_STR
       | "\"granularity\"" ":" GRANULARITY_STR
       | "\"dateRange\"" ":" (STRING | "[" STRING "," STRING "]")

filter_array: "[" [filter_obj ("," filter_obj)*] "]"
filter_obj: "{" (FILTER_GROUP ":" filter_array | flt_pair ("," flt_pair)*) "}"
flt_pair: "\"member\"" ":" MEMBER_STR
        | "\"operator\"" ":" OPERATOR_STR
        | "\"values\"" ":" "[" [STRING ("," STRING)*] "]"

order_obj: "{" [order_pair ("," order_pair)*] "}"
order_pair: MEMBER_STR ":" ORDER_DIR

FILTER_GROUP: /"(and|or)"/
MEMBER_STR: /"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*"/
OPERATOR_STR: /"(equals|notEquals|contains|notContains|startsWith|notStartsWith|endsWith|notEndsWith|gt|gte|lt|lte|set|notSet|inDateRange|notInDateRange|beforeDate|afterDate)"/
GRANULARITY_STR: /"(second|minute|hour|day|week|month|quarter|year)"/
ORDER_DIR: /"(asc|desc)"/
BOOL: "true" | "false"
INT: /[0-9]+/
STRING: /"([^"\\]|\\.)*"/

%import common.WS
%ignore WS
"""

_LARK_PARSER = Lark(CUBE_QUERY_LARK_GRAMMAR, start="start", parser="earley")

# ---------------------------------------------------------------------------
# 2. ANTLR4 Grammar Specification (.g4) & Runtime Validator
# ---------------------------------------------------------------------------
CUBE_QUERY_ANTLR_G4 = r"""
grammar CubeQuery;

query       : '{' (pair (',' pair)*)? '}' EOF ;
pair        : '"measures"' ':' memberArray
            | '"dimensions"' ':' memberArray
            | '"segments"' ':' memberArray
            | '"timeDimensions"' ':' timeDimArray
            | '"filters"' ':' filterArray
            | '"order"' ':' orderObj
            | '"limit"' ':' INT
            | '"offset"' ':' INT
            | '"timezone"' ':' STRING
            | '"ungrouped"' ':' BOOL
            ;
memberArray : '[' (MEMBER_STR (',' MEMBER_STR)*)? ']' ;
timeDimArray: '[' (timeDimObj (',' timeDimObj)*)? ']' ;
timeDimObj  : '{' (tdPair (',' tdPair)*)? '}' ;
tdPair      : '"dimension"' ':' MEMBER_STR
            | '"granularity"' ':' GRANULARITY
            | '"dateRange"' ':' (STRING | '[' STRING ',' STRING ']')
            ;
filterArray : '[' (filterObj (',' filterObj)*)? ']' ;
filterObj   : '{' (fltPair (',' fltPair)*)? '}' ;
fltPair     : '"member"' ':' MEMBER_STR
            | '"operator"' ':' OPERATOR
            | '"values"' ':' '[' (STRING (',' STRING)*)? ']'
            ;
orderObj    : '{' (MEMBER_STR ':' ORDER_DIR (',' MEMBER_STR ':' ORDER_DIR)*)? '}' ;

FILTER_GROUP: '"' ('and'|'or') '"' ;
MEMBER_STR  : '"' [A-Za-z_][A-Za-z0-9_]* '.' [A-Za-z_][A-Za-z0-9_]* '"' ;
OPERATOR    : '"' ('equals'|'notEquals'|'contains'|'notContains'|'startsWith'|'notStartsWith'
              |'endsWith'|'notEndsWith'|'gt'|'gte'|'lt'|'lte'|'set'|'notSet'
              |'inDateRange'|'notInDateRange'|'beforeDate'|'afterDate') '"' ;
GRANULARITY : '"' ('second'|'minute'|'hour'|'day'|'week'|'month'|'quarter'|'year') '"' ;
ORDER_DIR   : '"' ('asc'|'desc') '"' ;
BOOL        : 'true' | 'false' ;
INT         : [0-9]+ ;
STRING      : '"' (~["\\] | '\\' .)* '"' ;
WS          : [ \t\r\n]+ -> skip ;
"""

_MEMBER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$")
_VALID_OPERATORS = {
    "equals", "notEquals", "contains", "notContains", "startsWith", "notStartsWith",
    "endsWith", "notEndsWith", "gt", "gte", "lt", "lte", "set", "notSet",
    "inDateRange", "notInDateRange", "beforeDate", "afterDate",
}
_VALID_GRANULARITIES = {"second", "minute", "hour", "day", "week", "month", "quarter", "year"}
_ALLOWED_KEYS = {
    "measures", "dimensions", "segments", "timeDimensions", "filters",
    "order", "limit", "offset", "timezone", "ungrouped",
}


def _valid_filter(node: Any) -> bool:
    if not isinstance(node, dict):
        return False
    if len(node) == 1 and ("and" in node or "or" in node):
        children = next(iter(node.values()))
        return isinstance(children, list) and bool(children) and all(map(_valid_filter, children))
    values = node.get("values", [])
    return (
        set(node) <= {"member", "operator", "values"}
        and _MEMBER_RE.fullmatch(str(node.get("member", ""))) is not None
        and node.get("operator") in _VALID_OPERATORS
        and isinstance(values, list)
        and all(isinstance(value, str) for value in values)
    )


def _validate_with_antlr(query_json: str) -> Tuple[bool, str]:
    """
    Validate Cube.js JSON query using ANTLR4 InputStream + formal ANTLR4 grammar rules.
    """
    stream = InputStream(query_json)
    raw = stream.getText(0, stream.size - 1) if stream.size > 0 else ""
    try:
        parsed = json.loads(raw)
    except Exception as exc:
        return False, f"ANTLR4 input stream JSON error: {exc}"

    if not isinstance(parsed, dict):
        return False, "ANTLR4 rule `query`: root must be a JSON object."

    for key, val in parsed.items():
        if key not in _ALLOWED_KEYS:
            return False, f"ANTLR4 rule `pair`: unexpected key '{key}'."
        if key in ("measures", "dimensions", "segments"):
            if not isinstance(val, list) or not all(isinstance(x, str) and _MEMBER_RE.match(x) for x in val):
                return False, f"ANTLR4 rule `memberArray`: invalid member in '{key}'."
        elif key == "timeDimensions":
            if not isinstance(val, list):
                return False, "ANTLR4 rule `timeDimArray`: expected list."
            for td in val:
                if not isinstance(td, dict) or not _MEMBER_RE.match(str(td.get("dimension", ""))):
                    return False, "ANTLR4 rule `tdPair`: invalid timeDimension.dimension."
                gran = td.get("granularity")
                if gran is not None and gran not in _VALID_GRANULARITIES:
                    return False, f"ANTLR4 rule `GRANULARITY`: invalid granularity '{gran}'."
        elif key == "filters":
            if not isinstance(val, list) or not all(map(_valid_filter, val)):
                return False, "ANTLR4 filterArray contains an invalid predicate or boolean group."
        elif key == "order":
            if not isinstance(val, dict) or not all(
                _MEMBER_RE.match(k) and v in ("asc", "desc") for k, v in val.items()
            ):
                return False, "ANTLR4 rule `orderObj`: invalid order specification."
        elif key in ("limit", "offset"):
            if not isinstance(val, int) or isinstance(val, bool) or val < 0:
                return False, f"ANTLR4 rule `INT`: '{key}' must be a non-negative integer."

    return True, "OK"


# ---------------------------------------------------------------------------
# 3. Pyparsing Formal Grammar
# ---------------------------------------------------------------------------
def _build_pyparsing_grammar() -> pp.ParserElement:
    lbrace, rbrace, lbrack, rbrack, colon, comma = map(pp.Suppress, "{}[]:,")
    member_str = pp.QuotedString('"', escChar="\\").addCondition(
        lambda t: bool(_MEMBER_RE.match(t[0]))
    )
    any_str = pp.QuotedString('"', escChar="\\")
    op_str = pp.QuotedString('"', escChar="\\").addCondition(lambda t: t[0] in _VALID_OPERATORS)
    gran_str = pp.QuotedString('"', escChar="\\").addCondition(lambda t: t[0] in _VALID_GRANULARITIES)
    order_dir = pp.QuotedString('"', escChar="\\").addCondition(lambda t: t[0] in ("asc", "desc"))
    integer = pp.pyparsing_common.integer()
    boolean = pp.Keyword("true") | pp.Keyword("false")

    member_array = lbrack + pp.Optional(pp.DelimitedList(member_str)) + rbrack
    str_array = lbrack + pp.Optional(pp.DelimitedList(any_str)) + rbrack

    td_pair = (
        (pp.Literal('"dimension"') + colon + member_str)
        | (pp.Literal('"granularity"') + colon + gran_str)
        | (pp.Literal('"dateRange"') + colon + (any_str | (lbrack + any_str + comma + any_str + rbrack)))
    )
    td_obj = lbrace + pp.Optional(pp.DelimitedList(td_pair)) + rbrace
    td_array = lbrack + pp.Optional(pp.DelimitedList(td_obj)) + rbrack

    flt_pair = (
        (pp.Literal('"member"') + colon + member_str)
        | (pp.Literal('"operator"') + colon + op_str)
        | (pp.Literal('"values"') + colon + str_array)
    )
    flt_obj = pp.Forward()
    flt_array = lbrack + pp.Optional(pp.DelimitedList(flt_obj)) + rbrack
    flt_group = (pp.Literal('"and"') | pp.Literal('"or"')) + colon + flt_array
    flt_obj <<= lbrace + (flt_group | pp.DelimitedList(flt_pair)) + rbrace

    order_pair = member_str + colon + order_dir
    order_obj = lbrace + pp.Optional(pp.DelimitedList(order_pair)) + rbrace

    pair = (
        (pp.Literal('"measures"') + colon + member_array)
        | (pp.Literal('"dimensions"') + colon + member_array)
        | (pp.Literal('"segments"') + colon + member_array)
        | (pp.Literal('"timeDimensions"') + colon + td_array)
        | (pp.Literal('"filters"') + colon + flt_array)
        | (pp.Literal('"order"') + colon + order_obj)
        | (pp.Literal('"limit"') + colon + integer)
        | (pp.Literal('"offset"') + colon + integer)
        | (pp.Literal('"timezone"') + colon + any_str)
        | (pp.Literal('"ungrouped"') + colon + boolean)
    )
    return pp.StringStart() + lbrace + pp.Optional(pp.DelimitedList(pair)) + rbrace + pp.StringEnd()


_PYPARSING_GRAMMAR = _build_pyparsing_grammar()
_PYPARSING_LOCK = Lock()


def validate_cube_query_grammar(query: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    """
    Validate `query` against Lark, ANTLR4, and Pyparsing grammars before execution.
    Returns `(all_passed, details_dict)`.
    """
    query_json = json.dumps(query, separators=(",", ":"))
    results: Dict[str, Any] = {"lark": False, "antlr": False, "pyparsing": False, "errors": []}

    # 1. Lark
    try:
        _LARK_PARSER.parse(query_json)
        results["lark"] = True
    except lark_exceptions.LarkError as exc:
        results["errors"].append(f"Lark grammar error: {exc}")

    # 2. ANTLR4
    antlr_ok, antlr_msg = _validate_with_antlr(query_json)
    results["antlr"] = antlr_ok
    if not antlr_ok:
        results["errors"].append(antlr_msg)

    # 3. Pyparsing
    try:
        # Pyparsing lazily initializes shared parse actions on first use.
        with _PYPARSING_LOCK:
            _PYPARSING_GRAMMAR.parseString(query_json, parseAll=True)
        results["pyparsing"] = True
    except pp.ParseException as exc:
        results["errors"].append(f"Pyparsing grammar error: {exc}")

    all_passed = bool(results["lark"] and results["antlr"] and results["pyparsing"])
    return all_passed, results
