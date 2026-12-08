#!/usr/bin/env python3
"""
Pillar 1: Metadata Ingestion, Categorical Value Grounding & Redis Stack Indexing.

- Fetches live semantic metadata from Cube.js (`GET /cubejs-api/v1/meta`).
- Queries DISTINCT values for low-cardinality categorical dimensions and stores them as `allowedValues`.
- Generates local embeddings via Ollama (`nomic-embed-text`) and indexes cube metadata
  in Redis Stack (RedisJSON + RediSearch) for hybrid vector + BM25 retrieval.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import struct
from threading import RLock
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import requests

logger = logging.getLogger(__name__)

try:
    import redis  # type: ignore
except ImportError:  # pragma: no cover
    redis = None  # type: ignore


DEFAULT_REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
DEFAULT_OLLAMA_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434").rstrip("/")
DEFAULT_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
INDEX_NAME = "idx:cubes"
KEY_PREFIX = "cube:"
EMBEDDING_DIM = 768
MAX_ALLOWED_VALUES = 50


def _strip_internal_flags(member: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only clean semantic fields, stripping noisy Cube.js internal flags."""
    cleaned: Dict[str, Any] = {
        "name": str(member.get("name", "")),
        "title": str(member.get("title", "")),
        "description": str(member.get("description", "")),
        "type": str(member.get("type", "")),
    }
    if member.get("shortTitle"):
        cleaned["shortTitle"] = str(member["shortTitle"])
    if "granularities" in member and member["granularities"]:
        cleaned["granularities"] = list(member["granularities"])
    if "allowedValues" in member and member["allowedValues"] is not None:
        cleaned["allowedValues"] = list(member["allowedValues"])
    return cleaned


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _float_list_to_bytes(vec: Sequence[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


class OllamaEmbeddingClient:
    """Local embedding client using Ollama `/api/embeddings` (default: nomic-embed-text)."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: int = 15,
    ) -> None:
        self.base_url = (base_url or DEFAULT_OLLAMA_BASE_URL).rstrip("/")
        self.model = model or DEFAULT_EMBED_MODEL
        self.timeout_seconds = timeout_seconds

    def embed(self, text: str) -> List[float]:
        """Generate a dense embedding vector for `text` using local Ollama."""
        try:
            resp = requests.post(
                f"{self.base_url}/api/embeddings",
                json={"model": self.model, "prompt": text},
                timeout=self.timeout_seconds,
            )
            resp.raise_for_status()
            data = resp.json()
            emb = data.get("embedding")
            if isinstance(emb, list) and emb:
                return [float(x) for x in emb]
        except Exception as exc:
            logger.debug("Ollama embedding unavailable (%s); falling back to empty vector.", exc)
        return []


class RedisMetadataStore:
    """
    Stores Cube.js semantic metadata in RedisJSON + RediSearch (with an in-memory
    fallback when Redis Stack is not reachable).
    """

    def __init__(
        self,
        redis_url: Optional[str] = None,
        embedding_client: Optional[OllamaEmbeddingClient] = None,
    ) -> None:
        self._sync_lock = RLock()
        self.redis_url = redis_url or DEFAULT_REDIS_URL
        self.embedding_client = embedding_client or OllamaEmbeddingClient()
        self._client: Any = None
        self._memory_store: Dict[str, Dict[str, Any]] = {}

        if redis is not None:
            try:
                client = redis.Redis.from_url(self.redis_url, decode_responses=True)
                client.ping()
                self._client = client
            except Exception as exc:
                logger.debug("Redis Stack not reachable at %s (%s); using in-memory store.", self.redis_url, exc)
                self._client = None

    @property
    def is_redis_connected(self) -> bool:
        return self._client is not None

    def ensure_index(self, embedding_dim: int = EMBEDDING_DIM) -> None:
        """Create RediSearch index over RedisJSON cube documents if it does not exist."""
        if self._client is None:
            return
        try:
            self._client.execute_command("FT.INFO", INDEX_NAME)
            return
        except Exception:
            pass

        try:
            self._client.execute_command(
                "FT.CREATE",
                INDEX_NAME,
                "ON",
                "JSON",
                "PREFIX",
                "1",
                KEY_PREFIX,
                "SCHEMA",
                "$.name",
                "AS",
                "name",
                "TEXT",
                "WEIGHT",
                "2.0",
                "$.description",
                "AS",
                "description",
                "TEXT",
                "$.searchText",
                "AS",
                "searchText",
                "TEXT",
                "$.embedding",
                "AS",
                "embedding",
                "VECTOR",
                "FLAT",
                "6",
                "TYPE",
                "FLOAT32",
                "DIM",
                str(embedding_dim),
                "DISTANCE_METRIC",
                "COSINE",
            )
        except Exception as exc:
            logger.warning("Could not create RediSearch index %s: %s", INDEX_NAME, exc)

    def _fetch_allowed_values(
        self,
        cubejs_client: Any,
        dim_name: str,
        limit: int = MAX_ALLOWED_VALUES,
    ) -> Optional[List[str]]:
        """Query Cube.js for DISTINCT values of a categorical string dimension."""
        try:
            exec_fn = getattr(cubejs_client, "execute_query", None) or getattr(cubejs_client, "query")
            res = exec_fn(
                {
                    "dimensions": [dim_name],
                    "limit": limit + 1,
                }
            )
            rows = getattr(res, "data", None) or []
            values: List[str] = []
            seen: Set[str] = set()
            for row in rows:
                val = row.get(dim_name)
                if val is None:
                    continue
                sval = str(val).strip()
                if sval and sval not in seen:
                    seen.add(sval)
                    values.append(sval)
            if 0 < len(values) <= limit:
                return sorted(values)
        except Exception as exc:
            logger.debug("Distinct value probe failed for %s: %s", dim_name, exc)
        return None

    def sync_from_cubejs(
        self,
        cubejs_client: Any,
        ground_categorical_values: bool = True,
    ) -> List[Dict[str, Any]]:
        return self._refresh_catalog(cubejs_client, ground_categorical_values, force=True)

    def ensure_current(self, cubejs_client: Any) -> List[Dict[str, Any]]:
        with self._sync_lock:
            if self._client is None:
                if redis is None:
                    raise RuntimeError("Redis client is required for GraphQL metadata")
                self._client = redis.Redis.from_url(self.redis_url, decode_responses=True)
            return self._refresh_catalog(cubejs_client, True, force=False)

    def _refresh_catalog(self, client, ground_values, force):
        with self._sync_lock:
            if self._client is None:
                return self._refresh_snapshot(client, ground_values, force, None)
            while True:
                with self._client.pipeline(transaction=True) as batch:
                    batch.watch("cube-metadata:revision")
                    try:
                        return self._refresh_snapshot(client, ground_values, force, batch)
                    except redis.WatchError:
                        continue

    def _refresh_snapshot(self, client, ground_values, force, batch):
        meta = client.get_meta()
        if not isinstance(meta, dict) or not isinstance(meta.get("cubes"), list):
            raise ValueError("Cube metadata response is missing its cube catalog")
        if self._client is None:
            existing = dict(self._memory_store)
        else:
            existing = {}
            for key in self._client.scan_iter(match=f"{KEY_PREFIX}*"):
                raw = self._client.execute_command("JSON.GET", key)
                if raw:
                    existing[key[len(KEY_PREFIX):]] = json.loads(raw)
        current = {}
        changed = []
        for cube in meta["cubes"]:
            name = cube["name"]
            digest = hashlib.sha256(json.dumps([ground_values, cube], sort_keys=True).encode()).hexdigest()
            doc = existing.get(name) or {}
            if force or doc.get("sourceDigest") != digest or doc.get("name") != name:
                doc = self._build_document(client, cube, ground_values)
                doc["sourceDigest"] = digest
                changed.append(doc)
            current[name] = doc
        removed = existing.keys() - current.keys()
        if self._client is not None and (changed or removed):
            batch.multi()
            for doc in changed:
                batch.execute_command("JSON.SET", KEY_PREFIX + doc["name"], "$", json.dumps(doc))
            if removed:
                batch.delete(*(KEY_PREFIX + name for name in removed))
            batch.incr("cube-metadata:revision")
            batch.execute()
        self._memory_store = current
        if changed:
            self.ensure_index(len(changed[0]["embedding"]) or EMBEDDING_DIM)
        return list(current.values())

    def _build_document(self, cubejs_client, raw_cube, ground_categorical_values):
        name = raw_cube["name"]
        measures = [
            _strip_internal_flags(m)
            for m in (raw_cube.get("measures") or [])
            if m.get("isVisible", True)
        ]
        dimensions: List[Dict[str, Any]] = []
        time_dimensions: List[Dict[str, Any]] = []

        for d in raw_cube.get("dimensions") or []:
            if not d.get("isVisible", True):
                continue
            dtype = str(d.get("type", "")).lower()
            cleaned = _strip_internal_flags(d)
            if dtype == "time":
                time_dimensions.append(cleaned)
            else:
                if ground_categorical_values and dtype == "string" and "allowedValues" not in cleaned:
                    allowed = self._fetch_allowed_values(cubejs_client, cleaned["name"])
                    if allowed:
                        cleaned["allowedValues"] = allowed
                dimensions.append(cleaned)

        raw_joins = raw_cube.get("joins") or []
        joins: List[Dict[str, str]] = []
        if isinstance(raw_joins, dict):
            for target, jmeta in raw_joins.items():
                joins.append(
                    {
                        "target": str(target),
                        "relationship": str((jmeta or {}).get("relationship", "belongsTo")),
                    }
                )
        elif isinstance(raw_joins, list):
            for jmeta in raw_joins:
                if isinstance(jmeta, dict) and jmeta.get("name"):
                    joins.append(
                        {
                            "target": str(jmeta["name"]),
                            "relationship": str(jmeta.get("relationship", "belongsTo")),
                        }
                    )

        if not joins:
            from agent.services.cube_metadata_service import _FACT_TO_DIMENSION_DEPS
            for target in _FACT_TO_DIMENSION_DEPS.get(name, []):
                joins.append({"target": target, "relationship": "manyToOne"})

        search_text = " ".join(
            filter(
                None,
                [
                    name,
                    str(raw_cube.get("title", "")),
                    str(raw_cube.get("description", "")),
                    " ".join(m["name"] for m in measures),
                    " ".join(d["name"] for d in dimensions),
                    " ".join(td["name"] for td in time_dimensions),
                ],
            )
        )
        embedding = self.embedding_client.embed(search_text)

        doc: Dict[str, Any] = {
            "name": name,
            "title": str(raw_cube.get("title", name)),
            "description": str(raw_cube.get("description", "")),
            "connectedComponent": raw_cube.get("connectedComponent"),
            "measures": measures,
            "dimensions": dimensions,
            "timeDimensions": time_dimensions,
            "joins": joins,
            "searchText": search_text,
            "embedding": embedding,
        }
        return doc

    def upsert_cube(self, cube_doc: Dict[str, Any]) -> None:
        """Store a single pruned cube document in RedisJSON (and in-memory cache)."""
        name = cube_doc["name"]
        self._memory_store[name] = cube_doc
        if self._client is not None:
            try:
                self._client.execute_command("JSON.SET", f"{KEY_PREFIX}{name}", "$", json.dumps(cube_doc))
            except Exception as exc:
                logger.warning("Redis JSON.SET failed for %s: %s", name, exc)

    def get_cube(self, name: str) -> Optional[Dict[str, Any]]:
        """Retrieve a cube document by exact name."""
        if self._client is not None:
            try:
                raw = self._client.execute_command("JSON.GET", f"{KEY_PREFIX}{name}")
                if raw:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list) and parsed:
                        return parsed[0]
                    if isinstance(parsed, dict):
                        return parsed
            except Exception as exc:
                logger.debug("Redis JSON.GET failed for %s: %s", name, exc)
        return self._memory_store.get(name)

    def list_all_cubes(self) -> List[Dict[str, Any]]:
        """Return all indexed cube documents."""
        if self._client is not None:
            try:
                keys = self._client.keys(f"{KEY_PREFIX}*")
                docs: List[Dict[str, Any]] = []
                for k in keys:
                    raw = self._client.execute_command("JSON.GET", k)
                    if raw:
                        parsed = json.loads(raw)
                        if isinstance(parsed, dict):
                            docs.append(parsed)
                if docs:
                    return docs
            except Exception as exc:
                logger.debug("Redis list_all_cubes failed: %s", exc)
        return list(self._memory_store.values())

    def hybrid_search(self, prompt: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Hybrid BM25 + Vector search over indexed cubes.
        Uses RediSearch FT.SEARCH when available, and falls back to local
        BM25-style token overlap + cosine similarity over cached embeddings.
        """
        query_emb = self.embedding_client.embed(prompt)
        if self._client is not None and query_emb:
            try:
                tokens = [t for t in re.findall(r"[a-zA-Z0-9_]+", prompt) if len(t) > 1]
                bm25_expr = " | ".join(tokens) if tokens else "*"
                vec_bytes = _float_list_to_bytes(query_emb)
                res = self._client.execute_command(
                    "FT.SEARCH",
                    INDEX_NAME,
                    f"({bm25_expr})=>[KNN {limit} @embedding $vec AS score]",
                    "PARAMS",
                    "2",
                    "vec",
                    vec_bytes,
                    "SORTBY",
                    "score",
                    "DIALECT",
                    "2",
                )
                docs: List[Dict[str, Any]] = []
                if isinstance(res, list) and len(res) > 1:
                    for i in range(1, len(res), 2):
                        fields = res[i + 1] if i + 1 < len(res) else []
                        if isinstance(fields, list):
                            for j in range(0, len(fields), 2):
                                if fields[j] == "$":
                                    docs.append(json.loads(fields[j + 1]))
                if docs:
                    return docs[:limit]
            except Exception as exc:
                logger.debug("RediSearch hybrid query failed (%s); using local scorer.", exc)

        # Local hybrid scorer (token overlap + cosine similarity)
        prompt_tokens = set(re.findall(r"[a-z0-9_]+", prompt.lower()))
        scored: List[Tuple[float, Dict[str, Any]]] = []
        for doc in self.list_all_cubes():
            text_tokens = set(re.findall(r"[a-z0-9_]+", str(doc.get("searchText", "")).lower()))
            bm25_score = len(prompt_tokens & text_tokens) / max(1, len(prompt_tokens))
            vec_score = _cosine_similarity(query_emb, doc.get("embedding") or []) if query_emb else 0.0
            total = 0.6 * bm25_score + 0.4 * vec_score
            scored.append((total, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [doc for _, doc in scored[:limit]]

    def get_neighbors(self, seed_names: Sequence[str], hops: int = 2) -> List[Dict[str, Any]]:
        """Traverse 1..`hops` neighbors in the `joins` graph from `seed_names`."""
        visited: Set[str] = set(seed_names)
        frontier: Set[str] = set(seed_names)
        result_names: List[str] = list(seed_names)

        for _ in range(max(0, hops)):
            next_frontier: Set[str] = set()
            for cname in frontier:
                cube = self.get_cube(cname)
                if not cube:
                    continue
                for j in cube.get("joins") or []:
                    target = j.get("target")
                    if target and target not in visited:
                        visited.add(target)
                        next_frontier.add(target)
                        result_names.append(target)
            frontier = next_frontier
            if not frontier:
                break

        cubes: List[Dict[str, Any]] = []
        for cname in result_names:
            c = self.get_cube(cname)
            if c is not None:
                cubes.append(c)
        return cubes
