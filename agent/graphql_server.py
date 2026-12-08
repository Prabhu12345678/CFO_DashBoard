#!/usr/bin/env python3
"""
Pillar 2: GraphQL Semantic Context Layer (Strawberry).

Exposes:
- `searchRelevantCubes(prompt, limit)`: top-K relevant cubes + 1-2 hop join neighbors.
- `getCubeByName(name)`: single pruned cube with allowed measures, dimensions, and values.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

import strawberry
from strawberry.types import Info

from agent.services.redis_metadata_store import RedisMetadataStore


@strawberry.type
class MeasureType:
    name: str
    title: str
    description: str
    type: str
    short_title: Optional[str] = None


@strawberry.type
class DimensionType:
    name: str
    title: str
    description: str
    type: str
    short_title: Optional[str] = None
    allowed_values: Optional[List[str]] = None
    granularities: Optional[List[str]] = None


@strawberry.type
class JoinType:
    target: str
    relationship: str


@strawberry.type
class CubeContext:
    name: str
    title: str
    description: str
    measures: List[MeasureType]
    dimensions: List[DimensionType]
    time_dimensions: List[DimensionType]
    joins: List[JoinType]


def _to_cube_context(doc: Dict[str, Any]) -> CubeContext:
    return CubeContext(
        name=str(doc.get("name", "")),
        title=str(doc.get("title", "")),
        description=str(doc.get("description", "")),
        measures=[
            MeasureType(
                name=str(m.get("name", "")),
                short_title=m.get("shortTitle"),
                title=str(m.get("title", "")),
                description=str(m.get("description", "")),
                type=str(m.get("type", "")),
            )
            for m in (doc.get("measures") or [])
        ],
        dimensions=[
            DimensionType(
                name=str(d.get("name", "")),
                short_title=d.get("shortTitle"),
                title=str(d.get("title", "")),
                description=str(d.get("description", "")),
                type=str(d.get("type", "")),
                allowed_values=d.get("allowedValues"),
                granularities=d.get("granularities"),
            )
            for d in (doc.get("dimensions") or [])
        ],
        time_dimensions=[
            DimensionType(
                name=str(td.get("name", "")),
                short_title=td.get("shortTitle"),
                title=str(td.get("title", "")),
                description=str(td.get("description", "")),
                type=str(td.get("type", "time")),
                allowed_values=None,
                granularities=td.get("granularities"),
            )
            for td in (doc.get("timeDimensions") or [])
        ],
        joins=[
            JoinType(
                target=str(j.get("target", "")),
                relationship=str(j.get("relationship", "belongsTo")),
            )
            for j in (doc.get("joins") or [])
        ],
    )


def create_graphql_schema(store: Optional[RedisMetadataStore] = None, client_provider: Optional[Callable] = None) -> strawberry.Schema:
    """Build a Strawberry GraphQL schema backed by `RedisMetadataStore`."""
    metadata_store = store or RedisMetadataStore()

    def ensure_current(info: Info) -> None:
        if client_provider is None:
            return
        context = info.context
        if isinstance(context, dict) and context.get("cube_metadata_checked"):
            return
        metadata_store.ensure_current(client_provider())
        if isinstance(context, dict):
            context["cube_metadata_checked"] = True

    @strawberry.type
    class Query:
        @strawberry.field
        def search_relevant_cubes(self, info: Info, prompt: str, limit: int = 5, hops: int = 2) -> List[CubeContext]:
            ensure_current(info)
            top_cubes = metadata_store.hybrid_search(prompt, limit=limit)
            seed_names = [c["name"] for c in top_cubes if c.get("name")]
            with_neighbors = metadata_store.get_neighbors(seed_names, hops=hops)
            return [_to_cube_context(c) for c in with_neighbors]

        @strawberry.field
        def get_cube_by_name(self, info: Info, name: str) -> Optional[CubeContext]:
            ensure_current(info)
            doc = metadata_store.get_cube(name)
            return _to_cube_context(doc) if doc else None

        @strawberry.field
        def cube_catalog(self, info: Info) -> List[CubeContext]:
            ensure_current(info)
            return [_to_cube_context(doc) for doc in metadata_store.list_all_cubes()]

        @strawberry.field
        def cube_neighbors(self, info: Info, names: List[str], hops: int) -> List[CubeContext]:
            ensure_current(info)
            return [_to_cube_context(doc) for doc in metadata_store.get_neighbors(names, hops)]

    return strawberry.Schema(query=Query)


class GraphQLMetadataReader:
    """Execute agent lookups against the same schema used by the HTTP router."""

    fields = """
        name title description
        measures { name title shortTitle description type }
        dimensions { name title shortTitle description type allowedValues granularities }
        timeDimensions { name title shortTitle description type granularities }
        joins { target relationship }
    """

    def __init__(self, schema):
        self.schema = schema

    def _read(self, parameters, field, variables):
        result = self.schema.execute_sync(
            f"query {parameters} {{ cubes: {field} {{ {self.fields} }} }}",
            variable_values=variables, context_value={},
        )
        if result.errors:
            raise RuntimeError(result.errors[0].message)
        return result.data["cubes"]

    def list_all_cubes(self):
        return self._read("", "cubeCatalog", {})

    def hybrid_search(self, prompt, limit):
        return self._read("($prompt: String!, $limit: Int!)",
                          "searchRelevantCubes(prompt: $prompt, limit: $limit, hops: 0)",
                          {"prompt": prompt, "limit": limit})

    def get_neighbors(self, names, hops):
        return self._read("($names: [String!]!, $hops: Int!)",
                          "cubeNeighbors(names: $names, hops: $hops)", {"names": names, "hops": hops})
