"""Compare normalized source ledger and dashboard snapshots at the same grain."""

import argparse
import csv
import json
import re
import sys
from decimal import Decimal, localcontext
from pathlib import Path


KEY_FIELDS = ("period", "entity", "currency", "scenario", "metric")
FIELDS = (*KEY_FIELDS, "amount")
DECIMAL_AMOUNT = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")


def parse_amount(value: str) -> Decimal:
    if not DECIMAL_AMOUNT.fullmatch(value):
        raise ValueError("Expected a plain decimal amount")
    return Decimal(value)


def load_snapshot(path: Path) -> dict[tuple[str, ...], Decimal]:
    snapshot = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        fields = rows.fieldnames or []
        if len(fields) != len(FIELDS) or set(fields) != set(FIELDS):
            raise ValueError(f"{path}: expected columns {', '.join(FIELDS)}")
        for row in rows:
            key = tuple((row.get(field) or "").strip() for field in KEY_FIELDS)
            if None in row or not all(key):
                raise ValueError(f"{path}:{rows.line_num}: malformed row or empty comparison key")
            if key in snapshot:
                raise ValueError(f"{path}:{rows.line_num}: duplicate comparison key")
            try:
                snapshot[key] = parse_amount((row.get("amount") or "").strip())
            except ValueError as exc:
                raise ValueError(f"{path}:{rows.line_num}: {exc}") from exc
    if not snapshot:
        raise ValueError(f"{path}: snapshot contains no data")
    return snapshot


def reconcile(ledger: dict, dashboard: dict, tolerance: Decimal) -> dict:
    counts = dict(matched=0, mismatch=0, missing_dashboard=0, missing_ledger=0)
    exceptions = []
    with localcontext() as context:
        # Plain decimals let the input widths bound the precision of each subtraction.
        width = max(len(format(amount, "f")) for source in (ledger, dashboard) for amount in source.values())
        context.prec = 2 * width + 2
        for key in sorted(ledger.keys() | dashboard.keys()):
            source = ledger.get(key)
            result = dashboard.get(key)
            difference = None
            if source is None:
                status = "missing_ledger"
            elif result is None:
                status = "missing_dashboard"
            else:
                difference = result - source
                status = "matched" if difference.copy_abs() <= tolerance else "mismatch"
            counts[status] += 1
            if status != "matched":
                exceptions.append(dict(
                    zip(KEY_FIELDS, key),
                    status=status,
                    ledger_amount=None if source is None else format(source, "f"),
                    dashboard_amount=None if result is None else format(result, "f"),
                    difference=None if difference is None else format(difference, "f"),
                ))
    return {"tolerance": format(tolerance, "f"), "counts": counts, "exceptions": exceptions}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--dashboard", type=Path, required=True)
    parser.add_argument("--tolerance", default="0", help="Absolute tolerance in the input units")
    args = parser.parse_args()
    try:
        tolerance = parse_amount(args.tolerance)
        if tolerance < 0:
            raise ValueError("Tolerance must be nonnegative")
        if args.ledger.samefile(args.dashboard):
            raise ValueError("Supply separate ledger and dashboard snapshots")
        report = reconcile(load_snapshot(args.ledger), load_snapshot(args.dashboard), tolerance)
    except (OSError, ValueError, csv.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return int(bool(report["exceptions"]))


if __name__ == "__main__":
    sys.exit(main())
