"""RAG Store for Rubric & Ask AI Questions backed by Redis Stack + Ollama Embeddings.

Persists all rubric questions (with semantic chunking, Cube metadata tags, and
768-dim `nomic-embed-text` embeddings) in Redis Stack (`idx:rubric_questions`)
and provides fast hybrid BM25 + vector retrieval (with optional Llama 3.2
re-ranking) for Ask AI plain-English question suggestions.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import struct
from typing import Any, Dict, List, Optional, Sequence, Tuple

import requests

from agent.tools.llm_client import post_ollama_chat

logger = logging.getLogger(__name__)

try:
    import redis  # type: ignore
except ImportError:  # pragma: no cover
    redis = None  # type: ignore

DEFAULT_REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
DEFAULT_OLLAMA_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434").rstrip("/")
DEFAULT_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
DEFAULT_CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", os.getenv("LLM_MODEL", "llama3.2")) or "llama3.2"
DEFAULT_LLM_TIMEOUT_SECONDS = max(float(os.getenv("LLM_TIMEOUT_SECONDS", "600") or 600), 1.0)

RAG_INDEX_NAME = "idx:rubric_questions"
RAG_KEY_PREFIX = "rubric_q:"
EMBEDDING_DIM = 768


def _float_list_to_bytes(vec: Sequence[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


def _split_token_windows(text: str, window_words: int = 28, overlap_words: int = 8) -> List[str]:
    """Split long text into overlapping word-window chunks for dense retrieval."""
    words = text.split()
    if len(words) <= window_words:
        return [text]
    chunks: List[str] = []
    step = max(1, window_words - overlap_words)
    for start in range(0, len(words), step):
        window = " ".join(words[start : start + window_words])
        if window:
            chunks.append(window)
        if start + window_words >= len(words):
            break
    return chunks


def build_rubric_chunks(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Create semantic chunks for a rubric question with Cube metadata enrichment."""
    question = " ".join(str(item.get("question") or "").split())
    if not question:
        return []
    ref = item.get("reference") or item.get("query") or {}
    measures = [str(m) for m in (ref.get("measures") or [])]
    dimensions = [str(d) for d in (ref.get("dimensions") or [])]
    cubes = sorted({
        m.split(".", 1)[0]
        for m in [*measures, *dimensions]
        if "." in m
    })
    family = str(item.get("family") or "general")
    sql_joins = int(item.get("sql_joins") or 0)
    qid = str(item.get("id") or hashlib.sha256(question.casefold().encode()).hexdigest()[:16])

    windows = _split_token_windows(question)
    meta_suffix = (
        f" | family: {family}"
        + (f" | cubes: {', '.join(cubes)}" if cubes else "")
        + (f" | measures: {', '.join(m.split('.', 1)[-1] for m in measures[:4])}" if measures else "")
        + (f" | dimensions: {', '.join(d.split('.', 1)[-1] for d in dimensions[:4])}" if dimensions else "")
    )
    chunks: List[Dict[str, Any]] = []
    for idx, win in enumerate(windows):
        chunks.append({
            "chunk_id": f"{qid}#{idx}",
            "question_id": qid,
            "question": question,
            "chunk_text": f"{win}{meta_suffix}",
            "family": family,
            "cubes": ",".join(cubes),
            "measures": ",".join(measures),
            "dimensions": ",".join(dimensions),
            "sql_joins": sql_joins,
            "reference_json": json.dumps(ref, ensure_ascii=False, separators=(",", ":")),
        })
    return chunks


class RubricRAGStore:
    """Redis Stack vector + BM25 store for rubric & Ask AI questions."""

    def __init__(
        self,
        redis_url: Optional[str] = None,
        ollama_base_url: Optional[str] = None,
        embed_model: Optional[str] = None,
        chat_model: Optional[str] = None,
    ) -> None:
        self.redis_url = redis_url or DEFAULT_REDIS_URL
        self.ollama_base_url = (ollama_base_url or DEFAULT_OLLAMA_BASE_URL).rstrip("/")
        self.embed_model = embed_model or DEFAULT_EMBED_MODEL
        self.chat_model = chat_model or DEFAULT_CHAT_MODEL
        self._redis = None
        self._search_words_cache: Optional[List[Dict[str, Any]]] = None
        if redis is not None:
            try:
                client = redis.Redis.from_url(self.redis_url, decode_responses=False)
                client.ping()
                self._redis = client
            except Exception as exc:
                logger.warning("Redis Stack unavailable for RubricRAGStore: %s", exc)
                self._redis = None

    def is_ready(self) -> bool:
        return self._redis is not None

    def ensure_index(self) -> bool:
        """Create RediSearch Hash index `idx:rubric_questions` if missing."""
        if self._redis is None:
            return False
        try:
            self._redis.execute_command("FT.INFO", RAG_INDEX_NAME)
            return True
        except Exception:
            pass
        try:
            self._redis.execute_command(
                "FT.CREATE", RAG_INDEX_NAME,
                "ON", "HASH",
                "PREFIX", "1", RAG_KEY_PREFIX,
                "SCHEMA",
                "question", "TEXT", "WEIGHT", "3.0",
                "chunk_text", "TEXT", "WEIGHT", "1.5",
                "family", "TAG",
                "cubes", "TEXT", "WEIGHT", "1.2",
                "measures", "TEXT", "WEIGHT", "1.0",
                "dimensions", "TEXT", "WEIGHT", "1.0",
                "sql_joins", "NUMERIC", "SORTABLE",
                "embedding", "VECTOR", "HNSW", "6",
                "TYPE", "FLOAT32",
                "DIM", str(EMBEDDING_DIM),
                "DISTANCE_METRIC", "COSINE",
            )
            return True
        except Exception as exc:
            logger.warning("Failed to create %s: %s", RAG_INDEX_NAME, exc)
            return False

    def count_chunks(self) -> int:
        if self._redis is None:
            return 0
        try:
            info = self._redis.execute_command("FT.INFO", RAG_INDEX_NAME)
            if isinstance(info, dict):
                val = info.get(b"num_docs") if b"num_docs" in info else info.get("num_docs")
                return int(val or 0)
            if isinstance(info, list):
                for i in range(0, len(info) - 1, 2):
                    key = info[i].decode() if isinstance(info[i], bytes) else str(info[i])
                    if key == "num_docs":
                        return int(info[i + 1])
        except Exception:
            pass
        return 0

    def embed_batch(self, texts: Sequence[str], timeout_seconds: int = 30) -> List[List[float]]:
        """Batch-embed texts via Ollama `/api/embed` (`nomic-embed-text`)."""
        if not texts:
            return []
        try:
            resp = requests.post(
                f"{self.ollama_base_url}/api/embed",
                json={"model": self.embed_model, "input": list(texts)},
                timeout=timeout_seconds,
            )
            resp.raise_for_status()
            embs = resp.json().get("embeddings") or []
            if len(embs) == len(texts):
                return [[float(x) for x in vec] for vec in embs]
        except Exception as exc:
            logger.warning("Ollama /api/embed failed: %s", exc)
        return []

    def upsert_items(self, items: Sequence[Dict[str, Any]], batch_size: int = 64) -> int:
        """Chunk, embed, and persist rubric items into Redis Stack."""
        if self._redis is None or not self.ensure_index():
            return 0
        all_chunks: List[Dict[str, Any]] = []
        for item in items:
            all_chunks.extend(build_rubric_chunks(item))
        if not all_chunks:
            return 0

        stored = 0
        for i in range(0, len(all_chunks), batch_size):
            batch = all_chunks[i : i + batch_size]
            embeddings = self.embed_batch([c["chunk_text"] for c in batch])
            pipe = self._redis.pipeline(transaction=False)
            for idx, chunk in enumerate(batch):
                key = f"{RAG_KEY_PREFIX}{chunk['chunk_id']}"
                mapping: Dict[str, Any] = {
                    "question_id": chunk["question_id"],
                    "question": chunk["question"],
                    "chunk_text": chunk["chunk_text"],
                    "family": chunk["family"],
                    "cubes": chunk["cubes"],
                    "measures": chunk["measures"],
                    "dimensions": chunk["dimensions"],
                    "sql_joins": str(chunk["sql_joins"]),
                    "reference_json": chunk["reference_json"],
                }
                if idx < len(embeddings) and len(embeddings[idx]) == EMBEDDING_DIM:
                    mapping["embedding"] = _float_list_to_bytes(embeddings[idx])
                pipe.hset(key, mapping=mapping)
                stored += 1
            pipe.execute()
        return stored

    def upsert_question(self, question: str, query: Dict[str, Any], family: str = "ask_ai") -> int:
        """Persist a single Ask AI question and its grounded Cube query into RAG."""
        return self.upsert_items([{"question": question, "reference": query, "family": family}])

    def _parse_search_result(self, raw: Any, score_key: Optional[str] = None) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        if isinstance(raw, dict):
            rows = raw.get(b"results") if b"results" in raw else raw.get("results") or []
            for item in rows:
                if not isinstance(item, dict):
                    continue
                doc_id = item.get(b"id") if b"id" in item else item.get("id", "")
                doc: Dict[str, Any] = {
                    "_key": doc_id.decode("utf-8", errors="replace") if isinstance(doc_id, bytes) else str(doc_id)
                }
                attrs = item.get(b"extra_attributes") if b"extra_attributes" in item else item.get("extra_attributes") or {}
                if isinstance(attrs, dict):
                    for k, v in attrs.items():
                        fk = k.decode("utf-8", errors="replace") if isinstance(k, bytes) else str(k)
                        if fk == "embedding":
                            continue
                        doc[fk] = v.decode("utf-8", errors="replace") if isinstance(v, bytes) else v
                if score_key and score_key in doc:
                    try:
                        doc["_distance"] = float(doc[score_key])
                    except (TypeError, ValueError):
                        doc["_distance"] = 1.0
                results.append(doc)
            return results

        if not isinstance(raw, list) or len(raw) < 2:
            return []
        i = 1
        while i + 1 < len(raw):
            doc_id = raw[i].decode() if isinstance(raw[i], bytes) else str(raw[i])
            fields_raw = raw[i + 1]
            i += 2
            doc = {"_key": doc_id}
            if isinstance(fields_raw, list):
                for j in range(0, len(fields_raw) - 1, 2):
                    fk = fields_raw[j].decode() if isinstance(fields_raw[j], bytes) else str(fields_raw[j])
                    fv = fields_raw[j + 1]
                    if fk == "embedding":
                        continue
                    doc[fk] = fv.decode("utf-8", errors="replace") if isinstance(fv, bytes) else fv
            if score_key and score_key in doc:
                try:
                    doc["_distance"] = float(doc[score_key])
                except (TypeError, ValueError):
                    doc["_distance"] = 1.0
            results.append(doc)
        return results

    def search_questions(
        self,
        query: str,
        top_k: int = 8,
        use_vector: bool = True,
        use_llm_rerank: bool = False,
    ) -> Tuple[List[Dict[str, Any]], bool]:
        """
        Hybrid BM25 + Vector search over persisted rubric questions.
        Returns `(suggestions, llm_refined)`.
        """
        q_clean = " ".join(str(query or "").split())
        if not q_clean or self._redis is None:
            return [], False

        candidates: Dict[str, Dict[str, Any]] = {}
        _bm25_stop = {"a", "an", "the", "of", "for", "in", "on", "at", "to", "by", "is", "are", "was", "were", "and", "or"}
        all_tokens = [t for t in re.findall(r"[a-zA-Z0-9]+", q_clean.lower()) if len(t) >= 1]
        tokens = [t for t in all_tokens if t not in _bm25_stop] or all_tokens

        # 1. BM25 full-text search across ALL content words (fast <10ms)
        if tokens:
            bm25_terms = [
                f"{t}*" if idx == len(tokens) - 1 and len(t) >= 2 else t
                for idx, t in enumerate(tokens[:40])
                if len(t) >= 2 or len(tokens) == 1
            ]
            if bm25_terms:
                bm25_query = " | ".join(bm25_terms)
                try:
                    raw_bm25 = self._redis.execute_command(
                        "FT.SEARCH", RAG_INDEX_NAME,
                        f"({bm25_query})",
                        "RETURN", "6", "question_id", "question", "family", "cubes", "measures", "dimensions",
                        "LIMIT", "0", str(max(top_k * 4, 30)),
                    )
                    for rank, doc in enumerate(self._parse_search_result(raw_bm25)):
                        q_text = doc.get("question", "")
                        if not q_text:
                            continue
                        entry = candidates.setdefault(q_text, {
                            "id": doc.get("question_id", ""),
                            "question": q_text,
                            "family": doc.get("family", "general"),
                            "cubes": [c for c in str(doc.get("cubes", "")).split(",") if c],
                            "measures": [m for m in str(doc.get("measures", "")).split(",") if m],
                            "dimensions": [d for d in str(doc.get("dimensions", "")).split(",") if d],
                            "score": 0.0,
                            "match_type": "bm25",
                        })
                        entry["score"] += 1.0 / (10.0 + rank)
                except Exception as exc:
                    logger.debug("BM25 search failed: %s", exc)

        # 2. Dense vector KNN search via nomic-embed-text (run when BM25 has few hits or Llama rerank is requested)
        if use_vector and len(q_clean) >= 1 and (len(candidates) < top_k or use_llm_rerank):
            embs = self.embed_batch([q_clean], timeout_seconds=5)
            if embs and len(embs[0]) == EMBEDDING_DIM:
                vec_bytes = _float_list_to_bytes(embs[0])
                k = max(top_k * 4, 30)
                try:
                    raw_vec = self._redis.execute_command(
                        "FT.SEARCH", RAG_INDEX_NAME,
                        f"*=>[KNN {k} @embedding $vec AS vec_dist]",
                        "PARAMS", "2", "vec", vec_bytes,
                        "SORTBY", "vec_dist", "ASC",
                        "RETURN", "7", "question_id", "question", "family", "cubes", "measures", "dimensions", "vec_dist",
                        "DIALECT", "2",
                        "LIMIT", "0", str(k),
                    )
                    for rank, doc in enumerate(self._parse_search_result(raw_vec, score_key="vec_dist")):
                        q_text = doc.get("question", "")
                        if not q_text:
                            continue
                        sim = max(0.0, 1.0 - float(doc.get("_distance", 1.0)))
                        entry = candidates.setdefault(q_text, {
                            "id": doc.get("question_id", ""),
                            "question": q_text,
                            "family": doc.get("family", "general"),
                            "cubes": [c for c in str(doc.get("cubes", "")).split(",") if c],
                            "measures": [m for m in str(doc.get("measures", "")).split(",") if m],
                            "dimensions": [d for d in str(doc.get("dimensions", "")).split(",") if d],
                            "score": 0.0,
                            "match_type": "vector",
                        })
                        entry["score"] += sim + (1.0 / (15.0 + rank))
                        if entry["match_type"] == "bm25":
                            entry["match_type"] = "hybrid"
                except Exception as exc:
                    logger.debug("Vector KNN search failed: %s", exc)

        # 3. Boost candidates that match the maximum number of words in the user's input
        query_words = [t for t in tokens if len(t) >= 2] or tokens
        if query_words:
            for entry in candidates.values():
                haystack = " ".join([
                    entry["question"],
                    " ".join(entry.get("cubes") or []),
                    " ".join(entry.get("measures") or []),
                    " ".join(entry.get("dimensions") or []),
                ]).lower()
                hay_tokens = set(re.findall(r"[a-z0-9]+", haystack))
                matched = sum(
                    1 for w in query_words
                    if w in hay_tokens or any(ht.startswith(w) for ht in hay_tokens)
                )
                entry["score"] += (matched / len(query_words)) * 1.5
                entry.pop("dimensions", None)
        else:
            for entry in candidates.values():
                entry.pop("dimensions", None)

        ranked = sorted(candidates.values(), key=lambda x: x["score"], reverse=True)[: max(top_k * 2, 12)]
        for item in ranked:
            item["score"] = round(float(item["score"]), 4)

        llm_refined = False
        if use_llm_rerank and ranked:
            reranked = self._llama_rerank(q_clean, ranked, top_k=top_k)
            if reranked:
                return reranked, True

        return ranked[:top_k], llm_refined

    def _llama_rerank(
        self,
        user_text: str,
        candidates: List[Dict[str, Any]],
        top_k: int = 8,
    ) -> Optional[List[Dict[str, Any]]]:
        """Use local Llama 3.2 to pick and order the best matching RAG questions."""
        numbered = "\n".join(f"{idx + 1}. {c['question']}" for idx, c in enumerate(candidates[:12]))
        payload = {
            "model": self.chat_model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You select the best matching financial analytics questions for a user's search text. "
                        'Return ONLY JSON: {"indices": [1, 3, ...]}. Order from most relevant to least relevant.'
                    ),
                },
                {
                    "role": "user",
                    "content": f"User input: {user_text}\n\nCandidate questions:\n{numbered}",
                },
            ],
            "stream": True,
            "keep_alive": "15m",
            "format": "json",
            "options": {"temperature": 0.0, "num_predict": 96, "num_ctx": 2048},
        }
        try:
            data = post_ollama_chat(
                f"{self.ollama_base_url}/api/chat",
                payload,
                timeout=(min(5.0, DEFAULT_LLM_TIMEOUT_SECONDS), DEFAULT_LLM_TIMEOUT_SECONDS),
            )
            parsed = json.loads((data.get("message") or {}).get("content") or "{}")
            indices = parsed.get("indices") or []
            picked: List[Dict[str, Any]] = []
            seen: set[int] = set()
            for raw_idx in indices:
                try:
                    idx = int(raw_idx) - 1
                except (TypeError, ValueError):
                    continue
                if 0 <= idx < len(candidates) and idx not in seen:
                    seen.add(idx)
                    item = dict(candidates[idx])
                    item["match_type"] = "llama+rag"
                    picked.append(item)
            for idx, item in enumerate(candidates):
                if idx not in seen and len(picked) < top_k:
                    picked.append(item)
            return picked[:top_k] if picked else None
        except Exception as exc:
            logger.debug("Llama RAG rerank skipped: %s", exc)
            return None

    def get_search_word_combinations(self, limit: int = 120) -> List[Dict[str, Any]]:
        """Return unique search-word combinations derived from the indexed 7600+ RAG questions."""
        if self._search_words_cache is not None:
            return self._search_words_cache[:limit]
        if self._redis is None:
            return []
        try:
            raw = self._redis.execute_command(
                "FT.SEARCH", RAG_INDEX_NAME, "*",
                "RETURN", "4", "family", "cubes", "measures", "dimensions",
                "LIMIT", "0", "8000",
            )
        except Exception as exc:
            logger.debug("Failed to scan RAG search-word combinations: %s", exc)
            return []

        docs = self._parse_search_result(raw)
        buckets: Dict[str, Dict[str, Any]] = {}
        for doc in docs:
            cubes = [c for c in str(doc.get("cubes") or "").split(",") if c]
            measures = [m.split(".", 1)[-1] for m in str(doc.get("measures") or "").split(",") if m]
            dims = [d.split(".", 1)[-1] for d in str(doc.get("dimensions") or "").split(",") if d]
            family = str(doc.get("family") or "general")
            words: List[str] = []
            for token_src in [*measures[:2], *dims[:2], *cubes[:2]]:
                for w in re.findall(r"[a-z0-9]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", token_src).lower()):
                    if w not in words and len(w) > 1:
                        words.append(w)
                if len(words) >= 5:
                    break
            keywords = " ".join(words[:5])
            if not keywords:
                continue
            entry = buckets.setdefault(keywords, {
                "keywords": keywords,
                "family": family,
                "cubes": cubes[:3],
                "question_count": 0,
            })
            entry["question_count"] += 1

        ranked = sorted(buckets.values(), key=lambda x: x["question_count"], reverse=True)
        self._search_words_cache = ranked
        return ranked[:limit]
