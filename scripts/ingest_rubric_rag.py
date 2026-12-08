"""Ingest all rubric & regression questions into the Redis Stack RAG database."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from time import perf_counter

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent.services.rubric_rag_store import RubricRAGStore


def load_rubric_items() -> list[dict]:
    fixtures = ROOT / "tests/fixtures"
    seen: dict[str, dict] = {}
    for name in (
        "five_pillar_questions.jsonl",
        "five_pillar_questions_1600.jsonl",
        "five_pillar_edge_cases_6000.jsonl",
    ):
        path = fixtures / name
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                item = json.loads(line)
                q = " ".join(str(item.get("question") or "").split())
                if q and q not in seen:
                    seen[q] = item

    reg_path = fixtures / "ask_ai_regression.json"
    if reg_path.exists():
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        cases = reg.get("cases") if isinstance(reg, dict) else reg
        for case in cases or []:
            q = " ".join(str(case.get("question") or "").split())
            if q and q not in seen and "reference" in case:
                seen[q] = {
                    "id": case.get("case") or case.get("id"),
                    "question": q,
                    "reference": case["reference"],
                    "family": "regression",
                    "sql_joins": 0,
                }
    return list(seen.values())


def main() -> int:
    load_dotenv(ROOT / ".env")
    store = RubricRAGStore(
        redis_url="redis://localhost:6379/0",
        ollama_base_url="http://localhost:11434",
    )
    if not store.is_ready():
        print("Redis Stack is not reachable at redis://localhost:6379/0")
        return 1
    items = load_rubric_items()
    print(f"Loaded {len(items)} unique rubric questions. Ingesting into Redis Stack...")
    started = perf_counter()
    stored = store.upsert_items(items, batch_size=64)
    elapsed = round(perf_counter() - started, 2)
    print(f"Ingested {stored} chunks in {elapsed}s (index docs: {store.count_chunks()}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
