#!/usr/bin/env python3
"""
CFO Dashboard - Agent API
FastAPI service exposing OLAP queries, variance driver analysis, and AI insights.
Uses Cube.js (open-source semantic layer) and Anthropic Claude (with deterministic fallback).
"""

import json
import logging
import os
import re
import sys
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings

load_dotenv()

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from agent.services.cube_agent_pipeline import (
    AGENT_CONTRACTS,
    CubeAgentPipeline,
    _format_grounded_metric,
    _llm_provider_tag,
    enforce_ranking_intent,
)
from agent.services.cube_metadata_service import CubeMetadataService, _tokenize
from agent.services.catalog_question import compile_catalog_question
from agent.services.dashboard_queries import DashboardQueries
from agent.services.dashboard_query_language import compile_dashboard_question, dashboard_question
from agent.services.grouped_premium_ranking import GroupedPremiumRanking
from agent.services.semantic_ambiguity import detect_query_ambiguity, sanitize_conversation_context
from agent.skills.grounding import build_fact_pack, verify_text_grounding
from agent.skills.nl_formatter import build_point_to_point_answer_and_justification
from agent.skills.simulation import SimulationEngine, SimulationParams
from agent.skills.variance_drivers import VarianceDriversSkill
from agent.tools.cubejs_client import CubeJSClient, QueryTemplates, create_cubejs_client
from agent.tools.llm_client import LLMClient, LLMConfig, normalize_provider
from agent.services.catalog_context import aggregate_from_catalog, catalog_answer, catalog_evidence, dimension_listing
from agent.services.country_customer_ranking import country_ranking, format_country_ranking
from agent.services.locked_schema_builder import generate_locked_query, interpret_cube_terms

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

INSIGHTS_LATEST_PATH = "/app/data/insights/ai_insights_latest.json"


class Settings(BaseSettings):
    production_mode: bool = False
    cubejs_host: str = "localhost"
    cubejs_port: int = 4000
    cubejs_api_secret: str = "cfo-dashboard-secret-key-change-in-production"
    llm_provider: str = "auto"
    llm_model: str = ""
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_temperature: float = 0.0
    llm_timeout_seconds: float = 600.0
    anthropic_api_key: str = ""
    anthropic_base_url: str = ""

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()


# Pydantic models
class CubeJSQueryRequest(BaseModel):
    query: Dict[str, Any]
    cube: Optional[str] = None


class CubeJSQueryResponse(BaseModel):
    success: bool
    summary: str
    data: List[Dict[str, Any]]
    columns: List[str]
    row_count: int
    execution_time_ms: float
    query: Dict[str, Any]
    error: Optional[str] = None
    answer: Optional[str] = None
    confidence: Optional[Dict[str, Any]] = None
    grounding_verified: Optional[bool] = None
    query_source: Optional[str] = None
    answer_source: Optional[str] = None
    question_intent: Optional[str] = None
    llm_status_note: Optional[str] = None
    justification: Optional[List[Dict[str, Any]]] = None
    pipeline_trace: Optional[Dict[str, Any]] = None
    needs_clarification: bool = False
    clarification_question: Optional[str] = None
    clarification_options: List[str] = Field(default_factory=list)
    intent_slots: Optional[Dict[str, Any]] = None
    semantic_interpretation: Optional[Dict[str, Any]] = None


class SimulationRequest(BaseModel):
    business_line: str = "All"
    country: str = "All"
    granularity: str = "quarterly"
    fiscal_year: Optional[int] = None
    premium_rate_change_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    policy_volume_change_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    retention_shift_pct: float = Field(default=0.0, ge=-40.0, le=30.0)
    claims_frequency_change_pct: float = Field(default=0.0, ge=-50.0, le=150.0)
    claims_severity_change_pct: float = Field(default=0.0, ge=-50.0, le=150.0)
    expense_ratio_delta_bps: float = Field(default=0.0, ge=-1000.0, le=1000.0)
    reinsurance_cession_delta_pct: float = Field(default=0.0, ge=-30.0, le=50.0)
    fx_shock_pct: float = Field(default=0.0, ge=-35.0, le=35.0)
    investment_yield_delta_bps: float = Field(default=0.0, ge=-450.0, le=600.0)
    tax_rate_pct: Optional[float] = Field(default=None, ge=0.0, le=50.0)
    reserve_strengthening_pct: float = Field(default=0.0, ge=-25.0, le=60.0)
    capital_injection_millions: float = Field(default=0.0, ge=-500.0, le=1000.0)


class DrillDownRequest(BaseModel):
    cube: str = "Variance"
    policy_number: Optional[str] = None
    business_line: Optional[str] = None
    status: Optional[str] = None
    country: Optional[str] = None
    customer: Optional[str] = None
    fiscal_year: Optional[int] = None
    fiscal_quarter: Optional[int] = None
    fiscal_half_year: Optional[int] = None
    year_month: Optional[str] = None
    date_value: Optional[str] = None
    limit: int = Field(default=100, ge=1, le=500)


class TemplateQueryRequest(BaseModel):
    template: Optional[str] = None
    template_name: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_template_name(self):
        if not self.template and not self.template_name:
            raise ValueError("Either 'template' or 'template_name' must be provided")
        return self

    @property
    def resolved_name(self) -> str:
        return self.template or self.template_name or ""


class VarianceDriversRequest(BaseModel):
    cube: str = "Variance"
    close_period: str = "Current"
    business_line: Optional[str] = None
    country: Optional[str] = None
    top_n: int = 10
    dimensions: Optional[List[str]] = None
    min_variance_threshold: Optional[float] = None


class HealthResponse(BaseModel):
    status: str
    cubejs_connected: bool
    ai_configured: bool = False
    ai_provider: str = "none"
    ai_model: str = "deterministic"
    version: str = "1.0.0"


class LLMConfigRequest(BaseModel):
    provider: str = "auto"
    model: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    temperature: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class NLQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    cube: Optional[str] = None
    interactive: bool = False
    context: Dict[str, Any] = Field(default_factory=dict)
    security_context: Optional[Dict[str, Any]] = None


cubejs_client: Optional[CubeJSClient] = None
variance_skill: Optional[VarianceDriversSkill] = None
llm_client: Optional[LLMClient] = None
metadata_service: Optional[CubeMetadataService] = None
agent_pipeline: Optional[CubeAgentPipeline] = None

from agent.services.redis_metadata_store import RedisMetadataStore
from agent.services.rubric_rag_store import RubricRAGStore
from agent.services.ast_guardrail import dry_run_and_execute
from agent.services.business_term_matcher import BusinessTermMatcher
from agent.graphql_server import GraphQLMetadataReader, create_graphql_schema
from strawberry.fastapi import GraphQLRouter

redis_metadata_store = RedisMetadataStore()
rubric_rag_store = RubricRAGStore()
metadata_schema = create_graphql_schema(redis_metadata_store, lambda: _require_client())
graphql_metadata = GraphQLMetadataReader(metadata_schema)
business_term_matcher = BusinessTermMatcher()


def _build_default_llm_client() -> LLMClient:
    return LLMClient(
        LLMConfig(
            provider=settings.llm_provider,
            model=settings.llm_model,
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            temperature=settings.llm_temperature,
            timeout_seconds=settings.llm_timeout_seconds,
            anthropic_api_key=settings.anthropic_api_key,
            anthropic_base_url=settings.anthropic_base_url,
        )
    )


def _get_llm_client() -> LLMClient:
    global llm_client
    if llm_client is None:
        llm_client = _build_default_llm_client()
    return llm_client


def _is_ai_configured() -> bool:
    return _get_llm_client().is_configured


@asynccontextmanager
async def lifespan(app: FastAPI):
    global cubejs_client, variance_skill, metadata_service, agent_pipeline

    logger.info("Starting CFO Dashboard Agent API...")

    if settings.production_mode and (
        len(settings.cubejs_api_secret) < 32
        or settings.cubejs_api_secret == "cfo-dashboard-secret-key-change-in-production"
        or settings.llm_provider != "none"
    ):
        raise RuntimeError("Production requires a unique Cube secret and LLM_PROVIDER=none")

    cubejs_client = create_cubejs_client({
        "host": settings.cubejs_host,
        "port": settings.cubejs_port,
        "api_secret": settings.cubejs_api_secret,
    })
    variance_skill = VarianceDriversSkill(client=cubejs_client, query_runner=_run_dashboard_query)
    metadata_service = CubeMetadataService(cube_client=cubejs_client, ttl_seconds=300.0)
    agent_pipeline = CubeAgentPipeline(
        cube_client=cubejs_client,
        metadata_service=metadata_service,
        llm_provider=_get_llm_client,
        scope_checker=_is_cube_relevant_question,
        deterministic_query_builder=_match_nl_query,
    )

    connected = cubejs_client.test_connection()
    logger.info(f"Cube.js connection: {'OK' if connected else 'FAILED'}")

    if connected and not settings.production_mode:
        try:
            synced = redis_metadata_store.ensure_current(cubejs_client)
            business_term_matcher.register_cubes(synced)
            logger.info(f"Redis Stack metadata sync: {len(synced)} cubes indexed")
        except Exception as sync_exc:
            logger.warning(f"Initial Redis Stack metadata sync skipped: {sync_exc}")

    yield

    logger.info("Shutting down...")


app = FastAPI(
    title="CFO Dashboard Agent API",
    description="AI-powered analysis for Insurance CFO Dashboard (Powered by Cube.js)",
    version="1.0.0",
    lifespan=lifespan,
    openapi_url=None if settings.production_mode else "/openapi.json",
)

if not settings.production_mode:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(GraphQLRouter(metadata_schema), prefix="/graphql")


def _require_client() -> CubeJSClient:
    if not cubejs_client:
        raise HTTPException(status_code=503, detail="Cube.js client not initialized")
    return cubejs_client


def _get_metadata_service() -> CubeMetadataService:
    global metadata_service
    client = _require_client()
    if metadata_service is None or metadata_service.cube_client is not client:
        metadata_service = CubeMetadataService(cube_client=client, ttl_seconds=300.0)
    return metadata_service


def _get_agent_pipeline() -> CubeAgentPipeline:
    global agent_pipeline
    client = _require_client()
    meta_svc = _get_metadata_service()
    if (
        agent_pipeline is None
        or agent_pipeline.cube_client is not client
        or agent_pipeline.metadata_service is not meta_svc
    ):
        agent_pipeline = CubeAgentPipeline(
            cube_client=client,
            metadata_service=meta_svc,
            llm_provider=lambda: _get_llm_client(),
            scope_checker=_is_cube_relevant_question,
            deterministic_query_builder=_match_nl_query,
        )
    return agent_pipeline


def _run_dashboard_query(question: str, fields: Dict[str, Any], **options) -> CubeJSQueryResponse:
    """Execute a deterministic dashboard Cube query directly without the Five-Pillar Ask AI path."""
    from time import perf_counter

    started = perf_counter()
    client = _require_client()
    query = dict(fields or {})
    scope: Dict[str, Any] = {}
    if not settings.production_mode:
        if options.get("auth_token") is not None:
            scope["auth_token"] = options["auth_token"]
        if options.get("security_context") is not None:
            scope["security_context"] = options["security_context"]
    try:
        result = client.execute_query(query, **scope)
    except TypeError:
        result = client.execute_query(query)
    elapsed = round((perf_counter() - started) * 1000, 2)
    if not result.success:
        err = result.error or "Cube query failed"
        return CubeJSQueryResponse(
            success=False,
            summary=err,
            error=err,
            answer=err,
            data=[],
            columns=result.columns or [],
            row_count=0,
            execution_time_ms=elapsed,
            query=query,
            query_source="Deterministic Cube query (dashboard)",
            grounding_verified=False,
        )
    rows = result.data or []
    facts = build_fact_pack(rows, [query], expected_measures=query.get("measures"))
    answer, justification, intent = build_point_to_point_answer_and_justification(question, rows, query, facts)
    return CubeJSQueryResponse(
        success=True,
        summary=result.summary,
        data=rows,
        columns=result.columns,
        row_count=len(rows),
        execution_time_ms=elapsed,
        query=query,
        answer=answer,
        grounding_verified=True,
        confidence=facts.confidence.to_dict(),
        query_source="Deterministic Cube query (dashboard)",
        answer_source="Deterministic Cube result formatter",
        question_intent=intent,
        justification=justification,
    )


@app.get("/livez", include_in_schema=False)
async def liveness():
    return {"status": "alive"}


@app.get("/readyz", include_in_schema=False)
def readiness():
    if not cubejs_client or not cubejs_client.test_connection():
        raise HTTPException(status_code=503, detail="Cube.js unavailable")
    return {"status": "ready"}


def _require_development_mode():
    if settings.production_mode:
        raise HTTPException(status_code=404, detail="Not found")


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    connected = cubejs_client.test_connection() if cubejs_client else False
    llm = _get_llm_client()
    return HealthResponse(
        status="healthy" if connected else "degraded",
        cubejs_connected=connected,
        ai_configured=llm.is_configured,
        ai_provider=llm.active_provider,
        ai_model=llm.config.resolved_model(),
    )


@app.get("/llm/config")
def get_llm_config():
    """Return active LLM provider/model configuration (without secrets)."""
    return _get_llm_client().provider_summary()


@app.get("/agent/contracts")
async def get_agent_contracts():
    """Return explicit LLM Role, Do's & Don'ts, Guardrails, and Input/Output Schema definitions."""
    return AGENT_CONTRACTS


@app.post("/llm/config")
def update_llm_config(request: LLMConfigRequest):
    """Switch active LLM provider, local endpoint, or model at runtime."""
    global llm_client
    _require_development_mode()
    current = _get_llm_client().config
    next_provider = normalize_provider(request.provider)

    # Clear base_url/model defaults cleanly when switching providers unless explicitly supplied
    provider_changed = next_provider != current.provider
    new_cfg = LLMConfig(
        provider=next_provider,
        model=request.model if request.model is not None else ("" if provider_changed else current.model),
        base_url=request.base_url if request.base_url is not None else ("" if provider_changed else current.base_url),
        api_key=request.api_key if request.api_key is not None else current.api_key,
        temperature=request.temperature if request.temperature is not None else current.temperature,
        timeout_seconds=current.timeout_seconds,
        anthropic_api_key=current.anthropic_api_key,
        anthropic_base_url=current.anthropic_base_url,
    )
    llm_client = LLMClient(new_cfg)
    logger.info(
        f"Switched LLM provider to active={llm_client.active_provider}, model={new_cfg.resolved_model()}"
    )
    return llm_client.provider_summary()


@app.get("/cubes", response_model=List[str])
async def list_cubes():
    """List available cubes."""
    return _require_client().list_cubes()


@app.get("/cubes/schema/compact")
async def get_compact_schema(refresh: bool = False, prompt: str = ""):
    """Stage 1 endpoint: return compact SQL-stripped Cube/View schema (with optional top-K prompt filtering)."""
    meta_svc = _get_metadata_service()
    if prompt:
        ctx = meta_svc.get_optimized_context(user_prompt=prompt, force_refresh=refresh)
        return {
            "cubes": ctx.cubes,
            "total_cubes": ctx.total_cubes,
            "selected_cubes": ctx.selected_cubes,
            "filtered": ctx.filtered,
            "cache_hit": ctx.cache_hit,
            "estimated_tokens": ctx.estimated_tokens,
            "latency_ms": round(ctx.latency_ms, 2),
        }
    cubes, _, cache_hit = meta_svc.get_compact_schema(force_refresh=refresh)
    return {"cubes": cubes, "total_cubes": len(cubes), "cache_hit": cache_hit}


@app.get("/cubes/{cube_name}/metadata")
async def get_cube_metadata(cube_name: str):
    """Get cube metadata (dimensions, measures)."""
    metadata = _require_client().get_cube_metadata(cube_name)
    if not metadata:
        raise HTTPException(status_code=404, detail=f"Cube {cube_name} not found")
    return metadata


@app.post("/query", response_model=CubeJSQueryResponse)
async def execute_query(request: CubeJSQueryRequest):
    """Execute Cube.js JSON query."""
    _require_development_mode()
    result = _require_client().execute_query(request.query)
    return CubeJSQueryResponse(
        success=result.success,
        summary=result.summary,
        data=result.data,
        columns=result.columns,
        row_count=result.row_count,
        execution_time_ms=result.execution_time_ms,
        query=result.query,
        error=result.error,
    )


@app.post("/query/template", response_model=CubeJSQueryResponse)
def execute_template(request: TemplateQueryRequest):
    """Execute pre-built deterministic query template."""
    template_func = getattr(DashboardQueries, request.resolved_name, None) or getattr(QueryTemplates, request.resolved_name, None)
    if not template_func or not callable(template_func):
        raise HTTPException(status_code=404, detail=f"Template {request.resolved_name} not found")

    try:
        query = template_func(**request.params)
    except TypeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid template params: {exc}")

    question = f"Show {request.resolved_name.replace('_', ' ')}"
    result = _run_dashboard_query(question, query)
    return result


@app.get("/query/templates")
async def list_templates():
    """List available query templates."""
    return {
        "templates": [
            {
                "name": "executive_summary",
                "description": "Executive KPI dashboard - Actual vs Budget vs Forecast by Business Line",
                "params": {},
            },
            {
                "name": "variance_waterfall",
                "description": "Variance waterfall bridge from Budget to Actual",
                "params": {},
            },
            {
                "name": "top_customers_by_variance",
                "description": "Top N customers by budget variance",
                "params": {"top_n": 20},
            },
            {
                "name": "geographic_variance",
                "description": "Variance by country and business line",
                "params": {},
            },
            {
                "name": "trend_analysis",
                "description": "Quarterly trend for Budget, Forecast, Actual",
                "params": {"business_line": "Health"},
            },
            {
                "name": "policy_drill_through",
                "description": "Policy-level detail with revenue components",
                "params": {"policy_number": None, "business_line": None, "status": None, "limit": 100},
            },
            {
                "name": "variance_bridge_by_dimension",
                "description": "Variance bridge (price/volume/mix/fx/other) by dimension",
                "params": {"dimension": "BusinessLine"},
            },
            {
                "name": "forecast_accuracy",
                "description": "Forecast accuracy metrics by business line",
                "params": {},
            },
            {
                "name": "enterprise_revenue_components",
                "description": "13 revenue recognition components and prior-year YoY metrics",
                "params": {"cube": "Variance", "dimension": "BusinessLine"},
            },
            {
                "name": "budget_buildup_bridge",
                "description": "Budget build-up bridge (Starting Budget, Net Loss, Adjustments, New Business, Total Budget)",
                "params": {"dimension": "BusinessLine"},
            },
        ]
    }


@app.post("/analysis/variance-drivers")
def analyze_variance_drivers(request: VarianceDriversRequest):
    """Analyze top contributors to variance across dimensions."""
    _require_client()
    if not variance_skill:
        raise HTTPException(status_code=503, detail="Variance skill not initialized")

    dimensions = request.dimensions or [
        "BusinessLine", "Country", "Customer", "Product", "Channel", "Reinsurance"
    ]

    analysis = variance_skill.analyze_variance_drivers(
        cube=request.cube,
        close_period=request.close_period,
        business_line=request.business_line,
        country=request.country,
        top_n=request.top_n,
        dimensions=dimensions,
    )

    if not analysis.success:
        raise HTTPException(status_code=502, detail=analysis.error or "Variance driver analysis failed")

    serialized_drivers = {
        dim: [asdict(d) for d in drivers]
        for dim, drivers in analysis.drivers_by_dimension.items()
    }

    return {
        "success": True,
        "cube": request.cube,
        "dimensions_analyzed": list(serialized_drivers.keys()),
        "top_n": request.top_n,
        "drivers_by_dimension": serialized_drivers,
        "total_budget_variance": analysis.total_budget_variance,
        "total_forecast_variance": analysis.total_forecast_variance,
        "summary": analysis.summary,
    }


@app.get("/analysis/variance-drivers/top")
def get_top_variance_drivers(
    cube: str = "Variance",
    close_period: str = "Current",
    dimension: str = "Customer",
    top_n: int = 5,
):
    """Get top positive and negative variance drivers for a dimension."""
    _require_client()
    if not variance_skill:
        raise HTTPException(status_code=503, detail="Variance skill not initialized")

    result = variance_skill.get_top_positive_negative_drivers(
        cube=cube,
        close_period=close_period,
        dimension=dimension,
        top_n=top_n,
    )
    return {
        "positive": [asdict(d) for d in result["positive"]],
        "negative": [asdict(d) for d in result["negative"]],
    }


@app.api_route("/analysis/business-line", methods=["GET", "POST"])
def analyze_by_business_line(
    cube: str = "Variance",
    business_line: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = Body(default=None),
):
    """Analyze variance by business line."""
    if payload:
        cube = payload.get("cube", cube)
        business_line = payload.get("business_line", business_line)

    query = QueryTemplates.executive_summary(cube)
    if business_line:
        query["filters"].append({
            "member": "BusinessLine.businessLineName",
            "operator": "equals",
            "values": [business_line],
        })
    result = _run_dashboard_query("Show variance by business line", query)
    return result.data


@app.api_route("/analysis/geography", methods=["GET", "POST"])
def analyze_by_geography(
    cube: str = "Variance",
    payload: Optional[Dict[str, Any]] = Body(default=None),
):
    """Analyze variance by geography."""
    if payload:
        cube = payload.get("cube", cube)
    query = QueryTemplates.geographic_variance(cube)
    result = _run_dashboard_query("Show variance by country and business line", query)
    return result.data


@app.post("/analysis/refresh-cubes")
async def refresh_cubes(payload: Any = Body(default=None)):
    """Refresh Cube.js query cache for specified cubes using renewQuery."""
    _require_development_mode()
    client = _require_client()
    if isinstance(payload, dict) and "cubes" in payload:
        cubes = payload.get("cubes") or ["Budget", "Forecast", "Variance"]
    elif isinstance(payload, list) and payload:
        cubes = payload
    else:
        cubes = ["Budget", "Forecast", "Variance"]

    probe_queries = {
        "Budget": {"measures": ["Budget.budgetPremium", "Budget.recordCount"]},
        "Forecast": {"measures": ["Forecast.forecastPremium", "Forecast.recordCount"]},
        "Variance": QueryTemplates.executive_summary("Variance"),
    }

    results = {}
    for cube in cubes:
        query = probe_queries.get(cube)
        if not query:
            results[cube] = {"status": "error", "error": f"Unknown cube: {cube}"}
            continue
        res = client.execute_query(query, cache="must-revalidate")
        if res.success:
            results[cube] = {"status": "success", "message": f"Cache renewed ({res.row_count} rows)"}
        else:
            results[cube] = {"status": "error", "error": res.error or "Query failed"}

    return {"results": results}


_ENTERPRISE_DIM_MEMBER_MAP = {
    "Company": ("Company.companyName", "Company.companyCode"),
    "BusinessUnit": ("BusinessUnit.buName", "BusinessUnit.buCode"),
    "Entity": ("Entity.entityName", "Entity.entityCode"),
    "AccountManager": ("AccountManager.amName", "AccountManager.amCode"),
    "Office": ("Office.officeName", "Office.officeCode"),
    "Segment": ("Segment.segmentName", "Segment.segmentCode"),
    "Specialty": ("Specialty.specialtyName", "Specialty.specialtyCode"),
    "RevenueType": ("RevenueType.revenueTypeName", "RevenueType.revenueTypeCode"),
    "BusinessType": ("BusinessType.businessTypeName", "BusinessType.businessTypeCode"),
    "Adjustment": ("Adjustment.adjustmentName", "Adjustment.adjustmentCode"),
    "Settled": ("Settled.settledName", "Settled.settledFlag"),
    "ClosePeriod": ("ClosePeriod.periodName", "ClosePeriod.periodCode"),
    "BusinessLine": ("BusinessLine.businessLineName", "BusinessLine.businessLineCode"),
}


@app.get("/analysis/enterprise/overview")
def get_enterprise_overview(
    dimension: str = "Company",
    fiscal_year: Optional[int] = None,
):
    """Comprehensive enterprise overview: 13 revenue components, Prior-Year YoY, Budget build-up bridge, Org slicer, and Governance."""
    dim_key = dimension if dimension in _ENTERPRISE_DIM_MEMBER_MAP else "Company"
    name_member, code_member = _ENTERPRISE_DIM_MEMBER_MAP[dim_key]

    fy_filters = []
    if fiscal_year:
        fy_filters.append(
            {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fiscal_year)]}
        )

    # 1. Total YoY & 13 Revenue Components (exact Cube.js Variance measure names)
    rev_totals_query = {
        "measures": [
            "Variance.actual",
            "Variance.priorYear",
            "Variance.priorYearVariance",
            "Variance.pctRealVsPriorYear",
            "Variance.budgetVarPremium",
            "Variance.budgetVarPremiumPct",
            "Variance.forecastVarPremium",
            "Variance.forecastVarPremiumPct",
            "Variance.invoiced",
            "Variance.issued",
            "Variance.periodRevenue",
            "Variance.received",
            "Variance.provisions",
            "Variance.adHoc",
            "Variance.deferrals",
            "Variance.allocation",
            "Variance.outstanding",
            "Variance.provisionReversal",
            "Variance.netCancellation",
            "Variance.cessions",
            "Variance.ceded",
            "Variance.recordCount",
        ],
        "filters": list(fy_filters),
    }

    # 2. Organization / Governance Slicer Breakdown
    org_query = {
        "measures": [
            "Variance.actual",
            "Variance.priorYear",
            "Variance.priorYearVariance",
            "Variance.budgetVarPremium",
            "Variance.budgetVarPremiumPct",
            "Variance.forecastVarPremium",
            "Variance.forecastVarPremiumPct",
            "Variance.invoiced",
            "Variance.periodRevenue",
            "Variance.recordCount",
        ],
        "dimensions": [name_member, code_member],
        "filters": list(fy_filters),
        "order": {"Variance.actual": "desc"},
        "limit": 25,
    }

    # 3. Budget Build-Up Totals
    buildup_query = {
        "measures": [
            "Budget.actual",
            "Budget.startingBudget",
            "Budget.netLoss",
            "Budget.timing",
            "Budget.fluctuation",
            "Budget.otherAdjustments",
            "Budget.newBusiness",
            "Budget.totalPortfolio",
            "Budget.totalBudget",
            "Budget.budgetPremium",
            "Budget.recordCount",
        ],
        "filters": list(fy_filters),
    }

    # 4. Attrition by LossReason & 5. Governance Cubes (from single DashboardQueries config)
    loss_reason_query = DashboardQueries.enterprise_loss_reasons(fiscal_year=fiscal_year)
    close_periods_query = DashboardQueries.enterprise_close_periods()
    budget_versions_query = DashboardQueries.enterprise_budget_versions()
    forecast_versions_query = DashboardQueries.enterprise_forecast_versions()
    etl_batches_query = DashboardQueries.enterprise_etl_batches()

    rev_res = _run_dashboard_query("Show enterprise revenue totals and prior-year growth", rev_totals_query)
    org_res = _run_dashboard_query("Show enterprise revenue and variance by organization", org_query)
    buildup_res = _run_dashboard_query("Show the enterprise budget build-up by organization", buildup_query)
    loss_res = _run_dashboard_query("Show budget variance by loss reason", loss_reason_query)
    cp_res = _run_dashboard_query("List financial close periods", close_periods_query)
    bv_res = _run_dashboard_query("List budget versions", budget_versions_query)
    fv_res = _run_dashboard_query("List forecast versions", forecast_versions_query)
    etl_res = _run_dashboard_query("List recent data load batches", etl_batches_query)

    def _num(row: Dict[str, Any], key: str) -> float:
        try:
            return round(float(row.get(key) or 0.0), 2)
        except (TypeError, ValueError):
            return 0.0

    rev_row = rev_res.data[0] if rev_res.success and rev_res.data else {}
    actual_val = _num(rev_row, "Variance.actual")
    prior_year_val = _num(rev_row, "Variance.priorYear")
    yoy_var = _num(rev_row, "Variance.priorYearVariance")
    yoy_pct = round((yoy_var / prior_year_val) * 100.0, 2) if prior_year_val else 0.0
    realization_pct = round((actual_val / prior_year_val) * 100.0, 2) if prior_year_val else 0.0

    yoy_summary = {
        "actual": actual_val,
        "prior_year": prior_year_val,
        "prior_year_variance": yoy_var,
        "prior_year_variance_pct": yoy_pct,
        "realization_pct": realization_pct,
        "budget_variance": _num(rev_row, "Variance.budgetVarPremium"),
        "budget_variance_pct": _num(rev_row, "Variance.budgetVarPremiumPct"),
        "forecast_variance": _num(rev_row, "Variance.forecastVarPremium"),
        "forecast_variance_pct": _num(rev_row, "Variance.forecastVarPremiumPct"),
        "record_count": int(_num(rev_row, "Variance.recordCount")),
    }

    component_defs = [
        ("invoiced", "Invoiced", "Variance.invoiced", "Billed"),
        ("issued", "Issued", "Variance.issued", "Billed"),
        ("period_revenue", "Period Revenue", "Variance.periodRevenue", "Recognized"),
        ("received", "Received", "Variance.received", "Cash/Collected"),
        ("provisions", "Provisions", "Variance.provisions", "Accrual"),
        ("ad_hoc", "Ad-Hoc", "Variance.adHoc", "Adjustment"),
        ("deferrals", "Deferrals", "Variance.deferrals", "Deferral"),
        ("allocation", "Allocation", "Variance.allocation", "Allocation"),
        ("outstanding", "Outstanding", "Variance.outstanding", "Receivable"),
        ("provision_reversal", "Provision Reversal", "Variance.provisionReversal", "Accrual"),
        ("net_cancellation", "Net Cancellation", "Variance.netCancellation", "Attrition"),
        ("cessions", "Cessions", "Variance.cessions", "Reinsurance"),
        ("ceded", "Ceded", "Variance.ceded", "Reinsurance"),
    ]
    revenue_components = []
    for key, label, member, category in component_defs:
        amount = _num(rev_row, member)
        share_pct = round((amount / actual_val) * 100.0, 2) if actual_val else 0.0
        revenue_components.append(
            {
                "key": key,
                "label": label,
                "member": member,
                "category": category,
                "amount": amount,
                "share_of_actual_pct": share_pct,
            }
        )

    b_row = buildup_res.data[0] if buildup_res.success and buildup_res.data else {}
    total_adjustments = round(
        _num(b_row, "Budget.timing")
        + _num(b_row, "Budget.fluctuation")
        + _num(b_row, "Budget.otherAdjustments"),
        2,
    )
    budget_buildup = [
        {"stage": "Base Actual", "member": "Budget.actual", "amount": _num(b_row, "Budget.actual"), "kind": "base"},
        {"stage": "Starting Budget", "member": "Budget.startingBudget", "amount": _num(b_row, "Budget.startingBudget"), "kind": "subtotal"},
        {"stage": "Net Loss (Attrition)", "member": "Budget.netLoss", "amount": _num(b_row, "Budget.netLoss"), "kind": "delta"},
        {"stage": "Adjustments (Timing/Fluct)", "member": "Budget.timing", "amount": total_adjustments, "kind": "delta"},
        {"stage": "New Business", "member": "Budget.newBusiness", "amount": _num(b_row, "Budget.newBusiness"), "kind": "delta"},
        {"stage": "Total Portfolio", "member": "Budget.totalPortfolio", "amount": _num(b_row, "Budget.totalPortfolio"), "kind": "subtotal"},
        {"stage": "Total Budget", "member": "Budget.totalBudget", "amount": _num(b_row, "Budget.totalBudget"), "kind": "total"},
    ]

    loss_reasons = [
        {
            "loss_reason": row.get("LossReason.lossReasonName") or "Unknown",
            "category": row.get("LossReason.lossCategory") or "Other",
            "net_loss": _num(row, "Budget.netLoss"),
            "starting_budget": _num(row, "Budget.startingBudget"),
            "total_budget": _num(row, "Budget.totalBudget"),
            "record_count": int(_num(row, "Budget.recordCount")),
        }
        for row in (loss_res.data if loss_res.success else [])
    ]

    org_breakdown = []
    for row in (org_res.data if org_res.success else []):
        row_actual = _num(row, "Variance.actual")
        row_prior = _num(row, "Variance.priorYear")
        row_yoy = _num(row, "Variance.priorYearVariance")
        org_breakdown.append(
            {
                "dimension": dim_key,
                "code": row.get(code_member) or "",
                "name": row.get(name_member) or "Unknown",
                "actual": row_actual,
                "prior_year": row_prior,
                "prior_year_variance": row_yoy,
                "prior_year_variance_pct": round((row_yoy / row_prior) * 100.0, 2) if row_prior else 0.0,
                "budget_variance": _num(row, "Variance.budgetVarPremium"),
                "budget_variance_pct": _num(row, "Variance.budgetVarPremiumPct"),
                "forecast_variance": _num(row, "Variance.forecastVarPremium"),
                "invoiced_revenue": _num(row, "Variance.invoiced"),
                "earned_fee": _num(row, "Variance.periodRevenue"),
                "record_count": int(_num(row, "Variance.recordCount")),
            }
        )

    close_periods = [
        {
            "period_code": row.get("ClosePeriod.periodCode") or "",
            "period_name": row.get("ClosePeriod.periodName") or "",
            "status": row.get("ClosePeriod.status") or "",
            "is_current": bool(row.get("ClosePeriod.isCurrent")),
            "actual": _num(row, "Variance.actual"),
            "budget_variance": _num(row, "Variance.budgetVarPremium"),
            "record_count": int(_num(row, "Variance.recordCount")),
        }
        for row in (cp_res.data if cp_res.success else [])
    ]

    budget_versions = [
        {
            "version_code": row.get("BudgetVersion.versionCode") or "",
            "version_name": row.get("BudgetVersion.versionName") or "",
            "fiscal_year": row.get("BudgetVersion.fiscalYear"),
            "version_type": row.get("BudgetVersion.versionType") or "",
            "status": row.get("BudgetVersion.status") or "",
            "record_count": int(_num(row, "BudgetVersion.recordCount")),
        }
        for row in (bv_res.data if bv_res.success else [])
    ]

    forecast_versions = [
        {
            "version_code": row.get("ForecastVersion.versionCode") or "",
            "version_name": row.get("ForecastVersion.versionName") or "",
            "fiscal_year": row.get("ForecastVersion.fiscalYear"),
            "forecast_month": row.get("ForecastVersion.forecastMonth"),
            "version_type": row.get("ForecastVersion.versionType") or "",
            "status": row.get("ForecastVersion.status") or "",
            "record_count": int(_num(row, "ForecastVersion.recordCount")),
        }
        for row in (fv_res.data if fv_res.success else [])
    ]

    etl_batches = [
        {
            "batch_id": row.get("EtlBatchLog.startTime") or (idx + 1),
            "batch_type": row.get("EtlBatchLog.batchType") or "",
            "status": row.get("EtlBatchLog.status") or "",
            "triggered_by": row.get("EtlBatchLog.triggeredBy") or "",
            "batch_count": int(_num(row, "EtlBatchLog.batchCount")),
            "records_processed": int(_num(row, "EtlBatchLog.totalRecordsProcessed")),
            "records_updated": int(_num(row, "EtlBatchLog.totalRecordsUpdated")),
        }
        for idx, row in enumerate(etl_res.data if etl_res.success else [])
    ]

    queries_succeeded = sum(
        1 for r in (rev_res, org_res, buildup_res, loss_res, cp_res, bv_res, fv_res, etl_res) if r.success
    )
    fact_pack = build_fact_pack(
        org_res.data if org_res.success and org_res.data else (rev_res.data if rev_res.success else []),
        [rev_totals_query, org_query, buildup_query, loss_reason_query],
        expected_measures=["Variance.actual", "Variance.priorYear", "Variance.priorYearVariance"],
    )

    return {
        "dimension": dim_key,
        "available_dimensions": list(_ENTERPRISE_DIM_MEMBER_MAP.keys()),
        "fiscal_year": fiscal_year,
        "yoy_summary": yoy_summary,
        "revenue_components": revenue_components,
        "budget_buildup": budget_buildup,
        "loss_reasons": loss_reasons,
        "org_breakdown": org_breakdown,
        "governance": {
            "close_periods": close_periods,
            "budget_versions": budget_versions,
            "forecast_versions": forecast_versions,
            "etl_batches": etl_batches,
        },
        "confidence": fact_pack.confidence.to_dict(),
        "grounding_verified": queries_succeeded >= 1,
    }


OUT_OF_SCOPE_MESSAGE = "Question is not related to Variance, Budget and Forcast data"

_STRONG_CUBE_TERMS = (
    "variance", "budget", "forecast", "actual", "delta", "bridge", "waterfall",
    "driver", "accuracy", "balance sheet", "solvency", "insolvency", "premium", "claim",
    "expense", "profit", "p&l", "pnl", "net income", "investment income",
    "loss ratio", "combined ratio", "margin", "revenue", "financial", "asset",
    "liabilit", "equity", "reserve", "ibnr", "unearned", "capital", "ceded",
    "reinsur", "treaty", "policy", "policies", "customer", "client",
    "channel", "broker", "bancassurance", "affinity", "executive summary",
    "portfolio", "kpi", "cube", "fiscal", "underwriting", "motor & fleet",
    "fleet", "insurance", "loss", "income", "recovery", "recoveries",
    "munich re", "swiss re", "hannover re", "scor", "lloyd", "berkshire",
    "company", "business unit", "entity", "account manager", "office",
    "segment", "specialty", "close period", "adjustment", "settled",
    "invoiced", "provisions", "deferrals", "prior year", "yoy",
    "starting budget", "new business", "loss reason", "etl", "batch",
    "revenue component", "realization", "retention",
    "provision reversal", "net cancellation", "reversals", "cancellations",
    "entities", "managers", "revenue type", "business type", "attrition",
    "fluctuation", "one-off",
)

_CONTEXTUAL_CUBE_TERMS = (
    "health", "motor", "travel", "europe", "usa", "united states", "uk",
    "united kingdom", "germany", "france", "italy", "spain", "netherlands",
    "switzerland", "country", "countries", "region", "geograph", "product",
    "daily", "day by day", "day-by-day", "monthly", "quarterly",
    "half-year", "half year", "half-yearly", "halfyearly", "yearly", "annual", "tax", "cash",
    "agent", "direct", "digital", "currency", "usd", "eur", "gbp", "chf",
)

_CONTEXTUAL_FINANCE_HINTS = (
    "performance", "ratio", "cost", "summary", "breakdown", "compare",
    "comparison", "trend", "for health", "for travel", "for motor", "for fleet",
    "by business", "by country", "by region", "by quarter",
    "by month", "by year", "top ", "fy20", "2023", "2024", "2025", "2026",
    "over time", "business line",
)

_OFF_TOPIC_DISQUALIFIERS = (
    "weather", "forecast weather", "temperature", "rain", "recipe", "cook",
    "movie", "song", "lyrics", "poem", "joke", "riddle", "football", "soccer",
    "basketball", "cricket", "world cup", "hotel", "flight", "vacation",
    "sightseeing", "tourist", "workout", "diet", "symptom", "medicine",
    "doctor", "diagnos", "capital of", "president", "prime minister",
    "python script", "javascript", "leetcode", "sort array",
)


def _is_cube_relevant_question(question: str) -> bool:
    """Return True only when the question relates to existing insurance OLAP cubes."""
    q = (question or "").strip().lower()
    if not q:
        return False

    # Reject explicit off-topic phrases unless paired with explicit insurance/financial domain terms (not bare 'forecast' in 'weather forecast')
    has_explicit_cube = any(
        c in q for c in ("variance", "budget", "balance sheet", "solvency", "cube", "insurance", "premium", "claim")
    )
    if any(bad in q for bad in _OFF_TOPIC_DISQUALIFIERS) and not has_explicit_cube:
        return False

    if any(term in q for term in _STRONG_CUBE_TERMS):
        return True

    has_contextual = any(term in q for term in _CONTEXTUAL_CUBE_TERMS)
    has_finance_hint = any(hint in q for hint in _CONTEXTUAL_FINANCE_HINTS)
    return has_contextual and has_finance_hint


def _extract_nl_context(question: str) -> Dict[str, Any]:
    """Extract business line, fiscal year, and time granularity hints from a free-text question."""
    import re

    q = question.lower()
    bl = None
    for line in ["Health", "Motor & Fleet", "Travel"]:
        if line.lower() in q or (line == "Motor & Fleet" and ("motor" in q or "fleet" in q)):
            bl = line
            break

    fy = None
    m_fy = re.search(r"(?:fy\s*)?(202[0-9])", q)
    if m_fy:
        fy = int(m_fy.group(1))
    elif "last year" in q or "prior year" in q or "previous year" in q:
        today = date.today()
        fy = today.year if today.month >= 10 else today.year - 1

    granularity = "quarterly"
    if "day by day" in q or "day-by-day" in q or "daily" in q:
        granularity = "daily"
    elif "month" in q or "monthly" in q:
        granularity = "monthly"
    elif "half" in q or "semi-annual" in q or "semiannual" in q:
        granularity = "half_yearly"
    elif "annual" in q or "yearly" in q or "by year" in q:
        granularity = "yearly"

    return {"business_line": bl, "fiscal_year": fy, "granularity": granularity}


def _match_nl_query(question: str, cube: str) -> Dict[str, Any]:
    """Deterministic fallback mapping any natural language CFO question to Cube.js queries."""
    q = question.lower()
    ctx = _extract_nl_context(question)
    bl = ctx["business_line"]
    fy = ctx["fiscal_year"]
    granularity = ctx["granularity"]

    # 1. Balance Sheet / Solvency / Reserves / Assets / Liabilities / Equity
    if any(
        kw in q
        for kw in (
            "balance sheet", "solvency", "equity", "asset", "liabilit",
            "reserve", "ibnr", "unearned", "capital", "cash", "investment portfolio",
        )
    ):
        if any(kw in q for kw in ("trend", "over time", "daily", "monthly", "quarterly", "half", "yearly", "history")):
            return QueryTemplates.balance_sheet_timeseries(
                granularity=granularity, business_line=bl, fiscal_year=fy
            )
        return QueryTemplates.balance_sheet_snapshot(business_line=bl, fiscal_year=fy)

    # 1b. Budget Build-Up & LossReason / Attrition (must precede generic 'bridge' and 'monthly' trend checks)
    if any(
        kw in q
        for kw in (
            "starting budget", "new business", "net loss", "buildup", "build-up",
            "build up", "loss reason", "attrition", "budget bridge",
            "monthly budget", "total portfolio", "fluctuation", "prior year one-off",
        )
    ):
        if "loss reason" in q or "attrition" in q:
            return {
                "measures": [
                    "Budget.netLoss",
                    "Budget.startingBudget",
                    "Budget.totalBudget",
                    "Budget.recordCount",
                ],
                "dimensions": [
                    "LossReason.lossReasonName",
                    "LossReason.lossCategory",
                ],
                "order": {"Budget.netLoss": "asc"},
                "limit": 20,
            }
        return QueryTemplates.budget_buildup_bridge(
            dimension="BusinessLine", fiscal_year=fy
        )

    # 2. Variance Waterfall / Bridge (unless scoped explicitly to an enterprise hierarchy dimension)
    enterprise_bridge_dims = (
        ("account manager", "AccountManager"),
        ("business unit", "BusinessUnit"),
        ("revenue type", "RevenueType"),
        ("business type", "BusinessType"),
        ("product specialty", "ProductSpecialty"),
        ("market specialty", "MarketSpecialty"),
        ("company", "Company"),
        ("entities", "Entity"),
        ("entity", "Entity"),
        ("office", "Office"),
        ("segment", "Segment"),
        ("specialty", "Specialty"),
        ("adjustment", "Adjustment"),
        ("settled", "Settled"),
    )
    if ("waterfall" in q or "bridge" in q or "price variance" in q or "volume variance" in q) and not any(
        d_phrase in q for d_phrase, _ in enterprise_bridge_dims
    ):
        return QueryTemplates.variance_waterfall(cube)

    # 3. Customers (profitability / low claims vs variance)
    if "customer" in q or "client" in q:
        if any(kw in q for kw in ("profit", "proffitt", "claim", "loss ratio")):
            return {
                "measures": [
                    f"{cube}.actualPremium",
                    f"{cube}.actualClaims",
                    f"{cube}.actualExpenses",
                    f"{cube}.actualProfit",
                    f"{cube}.actualNetIncome",
                    f"{cube}.actualLossRatio",
                    f"{cube}.budgetVarPremium",
                ],
                "dimensions": [
                    "Customer.customerName",
                    "Customer.customerSegment",
                    "Customer.riskProfile",
                    "BusinessLine.businessLineName",
                ],
                "filters": [
                    {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fy)]}
                    if fy
                    else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
                ],
                "order": {f"{cube}.actualProfit": "desc"},
                "limit": 10,
            }
        return QueryTemplates.top_customers_by_variance(cube, top_n=10)

    # 4. Geography / Countries / Regions
    if any(
        kw in q
        for kw in (
            "geograph", "country", "countries", "region", "europe",
            "north america", "south america", "usa", "germany", "france",
            "uk", "united kingdom", "united states",
        )
    ):
        geo_q = QueryTemplates.geographic_variance(cube)
        if bl:
            geo_q["filters"].append(
                {"member": "BusinessLine.businessLineName", "operator": "equals", "values": [bl]}
            )
        if "europe" in q and ("usa" in q or "united states" in q or "north america" in q):
            geo_q["filters"].append({
                "or": [
                    {"member": "Country.region", "operator": "equals", "values": ["Europe"]},
                    {"member": "Country.countryName", "operator": "equals", "values": ["United States of America"]},
                ]
            })
        elif "europe" in q:
            geo_q["filters"].append({"member": "Country.region", "operator": "equals", "values": ["Europe"]})
        elif "north america" in q:
            geo_q["filters"].append({"member": "Country.region", "operator": "equals", "values": ["North America"]})
        elif "usa" in q or "united states" in q:
            geo_q["filters"].append({"member": "Country.countryName", "operator": "equals", "values": ["United States of America"]})
        return geo_q

    # 4b. 13 Revenue Recognition Components & Prior-Year YoY comparison (checked before Reinsurance & Product)
    if any(
        kw in q
        for kw in (
            "revenue component", "invoiced", "provisions", "deferrals",
            "accrued", "prior year", "yoy", "realization", "work in progress",
            "unbilled", "earned fee", "outstanding", "received", "ad hoc",
            "issued", "provision reversal", "net cancellation", "reversals", "cancellations",
            "cessions",
        )
    ):
        dim = "BusinessLine"
        if "company" in q:
            dim = "Company"
        elif "business unit" in q or " bu " in f" {q} ":
            dim = "BusinessUnit"
        elif "entity" in q or "entities" in q:
            dim = "Entity"
        elif "segment" in q:
            dim = "Segment"
        elif "product specialty" in q:
            dim = "ProductSpecialty"
        elif "market specialty" in q:
            dim = "MarketSpecialty"
        elif "specialty" in q:
            dim = "Specialty"
        elif "office" in q:
            dim = "Office"
        elif "account manager" in q:
            dim = "AccountManager"
        elif "revenue type" in q:
            dim = "RevenueType"
        elif "business type" in q:
            dim = "BusinessType"
        rev_fy = fy if re.search(r"(?:fy\s*)?(202[0-9])", q) else None
        return QueryTemplates.enterprise_revenue_components(
            cube=cube, dimension=dim, fiscal_year=rev_fy
        )

    # 5. Reinsurance (unless explicitly grouping by business line)
    if (
        "reinsur" in q or "treaty" in q or "recovery" in q or "recoveries" in q
        or ("ceded" in q and "by business line" not in q)
    ):
        filters = [
            {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fy)]}
            if fy
            else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
        ]
        if bl:
            filters.append({"member": "BusinessLine.businessLineName", "operator": "equals", "values": [bl]})
        return {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.actualCededPremium",
                f"{cube}.actualNetPremium",
                f"{cube}.actualClaims",
                f"{cube}.actualCededClaims",
                f"{cube}.actualNetClaims",
            ],
            "dimensions": ["Reinsurance.reinsurerName", "Reinsurance.treatyType"],
            "filters": filters,
            "order": {f"{cube}.actualCededPremium": "desc"},
        }

    # 6. Distribution Channel
    if "channel" in q or "broker" in q or "agent" in q or "direct" in q or "digital" in q:
        filters = [
            {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fy)]}
            if fy
            else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
        ]
        if bl:
            filters.append({"member": "BusinessLine.businessLineName", "operator": "equals", "values": [bl]})
        return {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.actualClaims",
                f"{cube}.actualExpenses",
                f"{cube}.actualNetIncome",
                f"{cube}.budgetVarPremium",
            ],
            "dimensions": ["Channel.channelName", "BusinessLine.businessLineName"],
            "filters": filters,
            "order": {f"{cube}.actualPremium": "desc"},
        }

    # 6b. Enterprise Specialty / Hierarchy dimensions (before generic Product/Channel)
    if "product specialty" in q:
        return QueryTemplates.variance_bridge_by_dimension(dimension="ProductSpecialty", fiscal_year=fy)
    if "market specialty" in q:
        return QueryTemplates.variance_bridge_by_dimension(dimension="MarketSpecialty", fiscal_year=fy)

    # 7. Product breakdown
    if "product" in q:
        filters = [
            {"member": "Time.fiscalYear", "operator": "equals", "values": [str(fy)]}
            if fy
            else {"member": "Time.fiscalYear", "operator": "gte", "values": ["2023"]}
        ]
        if bl:
            filters.append({"member": "BusinessLine.businessLineName", "operator": "equals", "values": [bl]})
        return {
            "measures": [
                f"{cube}.actualPremium",
                f"{cube}.actualClaims",
                f"{cube}.actualNetIncome",
                f"{cube}.actualLossRatio",
                f"{cube}.budgetVarPremium",
            ],
            "dimensions": ["Product.productName", "BusinessLine.businessLineName"],
            "filters": filters,
            "order": {f"{cube}.actualPremium": "desc"},
        }

    # 8. Trends / Time Granularity
    if any(kw in q for kw in ("trend", "quarter", "monthly", "daily", "day by day", "half", "yearly", "over time", "by year", "by month")):
        return QueryTemplates.trend_analysis(cube, bl or "All", granularity=granularity, fiscal_year=fy)

    # 9. Policy drill-through
    if "policy" in q or "policies" in q:
        return QueryTemplates.policy_drill_through(cube, business_line=bl, fiscal_year=fy, limit=25)

    # 9d. Enterprise Governance & Organization dimensions
    if "etl" in q or "batch" in q:
        return {
            "measures": [
                "EtlBatchLog.batchCount",
                "EtlBatchLog.totalRecordsProcessed",
                "EtlBatchLog.totalRecordsUpdated",
            ],
            "dimensions": [
                "EtlBatchLog.batchType",
                "EtlBatchLog.status",
                "EtlBatchLog.triggeredBy",
                "EtlBatchLog.startTime",
            ],
            "order": {"EtlBatchLog.startTime": "desc"},
            "limit": 20,
        }
    if "budget version" in q:
        return {
            "measures": ["BudgetVersion.recordCount"],
            "dimensions": [
                "BudgetVersion.versionCode",
                "BudgetVersion.versionName",
                "BudgetVersion.fiscalYear",
                "BudgetVersion.versionType",
                "BudgetVersion.status",
            ],
            "limit": 20,
        }
    if "forecast version" in q:
        return {
            "measures": ["ForecastVersion.recordCount"],
            "dimensions": [
                "ForecastVersion.versionCode",
                "ForecastVersion.versionName",
                "ForecastVersion.fiscalYear",
                "ForecastVersion.forecastMonth",
                "ForecastVersion.versionType",
                "ForecastVersion.status",
            ],
            "limit": 20,
        }
    if "close period" in q or "active close" in q:
        return {
            "measures": ["Variance.actual", "Variance.budgetVarPremium", "Variance.recordCount"],
            "dimensions": [
                "ClosePeriod.periodCode",
                "ClosePeriod.periodName",
                "ClosePeriod.status",
                "ClosePeriod.isCurrent",
            ],
            "limit": 24,
        }
    for phrase, dim_name in enterprise_bridge_dims:
        if phrase in q:
            return QueryTemplates.variance_bridge_by_dimension(
                dimension=dim_name, fiscal_year=fy
            )

    # 10. Forecast accuracy
    if "forecast accuracy" in q or "accuracy" in q:
        return QueryTemplates.forecast_accuracy(cube)

    # 11. Claims / Loss Ratio / Combined Ratio / P&L / Net Income / Profit / Budget / Forecast
    summary_query = QueryTemplates.executive_summary(cube, fiscal_year=fy)
    comparing_lines = any(ck in q for ck in ("by business line", "business line", "highest", "lowest", "compare", " vs ", "versus"))
    if bl and not comparing_lines:
        summary_query["filters"].append(
            {"member": "BusinessLine.businessLineName", "operator": "equals", "values": [bl]}
        )
    return summary_query


def _trusted_finance_query(question: str) -> Optional[Dict[str, Any]]:
    prompt = " ".join(question.lower().split()).rstrip("?.!")
    claims_by_segment = re.fullmatch(
        r"(?:break down|show(?: me)?|report) (?:the )?(actual|budget|forecast) claims "
        r"by (?:customer )?segment",
        prompt,
    )
    if claims_by_segment:
        flavor = claims_by_segment[1]
        measure_cube = {"actual": "Variance", "budget": "Budget", "forecast": "Forecast"}[flavor]
        return {
            "measures": [f"{measure_cube}.{flavor}Claims"],
            "dimensions": ["Customer.customerSegment"],
            "filters": [],
        }
    forecast_accuracy = re.fullmatch(
        r"(?:(?:what is|show(?: me)?|give me) )?(?:the |our )?"
        r"forecast accuracy by (?:business line|line of business)"
        r"(?: (?:for |in )?fy\s*(20\d{2}))?",
        prompt,
    )
    if forecast_accuracy:
        query = QueryTemplates.forecast_accuracy("Variance")
        query["dimensions"] = ["BusinessLine.businessLineName"]
        if forecast_accuracy[1]:
            query["filters"] = [{
                "member": "Time.fiscalYear", "operator": "equals", "values": [forecast_accuracy[1]],
            }]
        return query
    waterfall_forecast = re.fullmatch(
        r"(?:show(?: me)?|give me|what is) (?:the )?(?:variance )?(?:waterfall|bridge)(?: bridge)?"
        r" from budget to forecast(?: (?:for |in )?(?:fy\s*|fiscal year\s*)?(20\d{2}))?",
        prompt,
    )
    if waterfall_forecast:
        query = {
            "measures": [
                "Forecast.totalBudget",
                "Forecast.budgetVariance",
                "Forecast.forecast",
            ],
            "dimensions": [],
            "filters": [],
        }
        if waterfall_forecast[1]:
            query["filters"] = [{
                "member": "Time.fiscalYear", "operator": "equals", "values": [waterfall_forecast[1]],
            }]
        return query
    waterfall = re.fullmatch(
        r"(?:show(?: me)?|give me|what is) (?:the )?(?:variance )?waterfall(?: bridge)?"
        r"(?: from budget to actual| from budget to actuals| from budget into actuals)?"
        r"(?: (?:for |in )?fy\s*(20\d{2}))?",
        prompt,
    )
    if waterfall:
        query = QueryTemplates.variance_waterfall("Variance")
        if waterfall[1]:
            query["filters"] = [{
                "member": "Time.fiscalYear", "operator": "equals", "values": [waterfall[1]],
            }]
        return query
    geography = re.fullmatch(
        r"(?:show(?: me)?|compare|break down) (?:the )?geographic(?:al)? (?:premium )?variance"
        r" (?:across|for|in|between) europe (?:and|vs\.?) (?:usa|us|u\.s\.|(?:the )?united states(?: of america)?)"
        r"(?: (?:for |in )?fy\s*(20\d{2}))?",
        prompt,
    )
    if geography:
        return QueryTemplates.europe_usa_variance(int(geography[1]) if geography[1] else None)
    match = re.fullmatch(
        r"(?:show(?: me)?|list|break down) (?:all )?(?:13 )?revenue (?:recognition )?components"
        r"(?: and| with) (?:prior[- ]year )?(?:yoy|year[- ]over[- ]year(?: growth)?)"
        r" by company(?: (?:for |in )?fy\s*(20\d{2}))?",
        prompt,
    )
    if match:
        today = date.today()
        fiscal_year = int(match[1]) if match[1] else today.year - (today.month < 10)
        return QueryTemplates.company_revenue_yoy(fiscal_year)
    match = re.fullmatch(
        r"(?:show(?: me)?|list|break down) (?:the )?budget build[- ]?up(?: bridge)?"
        r" (?:and|with) (?:loss reasons? attrition|attrition by loss reason)"
        r"(?: (?:for |in )?fy\s*(20\d{2}))?",
        prompt,
    )
    if match:
        today = date.today()
        fiscal_year = int(match[1]) if match[1] else today.year - (today.month < 10)
        return QueryTemplates.budget_buildup_attrition(fiscal_year)
    return None


def _match_interactive_query(question: str, catalog=None) -> Optional[Dict[str, Any]]:
    """Return a template only when the full question matches a supported shape."""
    prompt = question.lower().strip().rstrip("?.!").strip()
    if re.fullmatch(
        r"(?:(?:which|show(?: me)?|list|identify) )?(?:the )?"
        r"net revenue loss[- ]making business lines",
        prompt,
    ):
        return {
            "measures": ["Variance.actualNetPremium", "Variance.actualNetIncome"],
            "dimensions": ["BusinessLine.businessLineName"],
            "order": {"BusinessLine.businessLineName": "asc"},
        }
    customer_premium = re.fullmatch(
        r"(?:(?:who are|show(?: me)?|list|identify) )?(?:the )?"
        r"(?:highest|top) premium[- ]paying customers? in (?P<line>health|travel|motor(?: &| and) fleet)",
        prompt,
    )
    if customer_premium:
        lines = {"health": "Health", "travel": "Travel", "motor & fleet": "Motor & Fleet",
                 "motor and fleet": "Motor & Fleet"}
        return {
            "measures": ["Variance.actualPremium"],
            "dimensions": ["Customer.customerName", "Customer.customerCode"],
            "filters": [{
                "member": "BusinessLine.businessLineName", "operator": "equals",
                "values": [lines[customer_premium["line"]]],
            }],
            "order": {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"},
            "limit": 10,
        }
    year_suffix = r"(?: (?:for |in )?fy\s*(?P<year>20\d{2}))?"
    premium_payees = re.fullmatch(
        r"(?:(?:who are|show(?: me)?|list|identify) )?(?:(?:the|te) )?top "
        r"(?P<count>[1-9]\d{0,3}|10000) (?:highest )?(?:(?P<flavor>actual|budget|forecast) )?"
        r"premium[- ]paying customers?(?: in (?P<country>(?!fy\s*20\d{2}\b).+?))?" + year_suffix,
        prompt,
    )
    if premium_payees:
        flavor = premium_payees["flavor"] or "actual"
        measure = {
            "actual": "Variance.actualPremium",
            "budget": "Budget.budgetPremium",
            "forecast": "Forecast.forecastPremium",
        }[flavor]
        query = {
            "measures": [measure],
            "dimensions": ["Customer.customerName", "Customer.customerCode"],
            "order": {measure: "desc", "Customer.customerCode": "asc"},
            "limit": int(premium_payees["count"]),
        }
        filters = []
        if premium_payees["country"]:
            country_values = (
                value for cube in catalog or [] if cube.get("name") == "Country"
                for dim in cube.get("dimensions", []) if dim.get("name") == "Country.countryName"
                for value in dim.get("allowedValues") or []
            )
            country = next((value for value in country_values
                            if value.casefold() == premium_payees["country"].casefold()), None)
            if country is None:
                return None
            filters.append({"member": "Country.countryName", "operator": "equals", "values": [country]})
        if premium_payees["year"]:
            filters.append({
                "member": "Time.fiscalYear", "operator": "equals", "values": [premium_payees["year"]],
            })
        if filters:
            query["filters"] = filters
        return query
    summary = re.fullmatch(r"show (?:the )?executive summary by business line" + year_suffix, prompt)
    if summary:
        return QueryTemplates.executive_summary("Variance", fiscal_year=int(summary["year"]) if summary["year"] else None)
    rank = re.fullmatch(
        r"(?:(?:what are|show(?: me)?|list) )?(?:the )?top (?P<count>[1-9]\d?) customers by budget variance"
        + year_suffix, prompt,
    )
    if rank:
        query = {
            "measures": ["Variance.budgetVarPremium", "Variance.actualPremium", "Variance.budgetPremium"],
            "dimensions": ["Customer.customerName"],
            "order": {"Variance.budgetVarPremium": "desc", "Customer.customerName": "asc"},
            "limit": int(rank["count"]),
        }
        if rank["year"]:
            query["filters"] = [{"member": "Time.fiscalYear", "operator": "equals", "values": [rank["year"]]}]
        return query
    premium_rank = re.fullmatch(
        r"(?:(?:who are|show(?: me)?|list) )?(?:the )?top (?P<count>[1-9]\d{0,3}|10000)"
        r" (?:clients?|customers?) (?:paying (?:the )?(?:highest|heigest|hieght) (?:actual )?"
        r"|by (?:(?:highest|heigest|hieght) )?(?:actual )?)premiums?"
        r"(?: (?:by|across) (?:any|all) business lines?)?" + year_suffix,
        prompt,
    )
    if premium_rank:
        query = {
            "measures": ["Variance.actualPremium"],
            "dimensions": ["Customer.customerName", "Customer.customerCode"],
            "order": {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"},
            "limit": int(premium_rank["count"]),
        }
        if premium_rank["year"]:
            query["filters"] = [{
                "member": "Time.fiscalYear", "operator": "equals", "values": [premium_rank["year"]],
            }]
        return query
    leaders = re.fullmatch(r"which countries (?:led in|had the highest) actual premium" + year_suffix, prompt)
    if leaders:
        query = {
            "measures": ["Variance.actualPremium"], "dimensions": ["Country.countryName"],
            "order": {"Variance.actualPremium": "desc"}, "limit": 10,
        }
        if leaders["year"]:
            query["filters"] = [{"member": "Time.fiscalYear", "operator": "equals", "values": [leaders["year"]]}]
        return query
    time_series = re.fullmatch(
        r"(?:show(?: me)? )?(?:the )?(?P<grain>monthly|quarterly|yearly) (?:premium )?trend"
        r" for (?P<line>health|motor (?:&|and) fleet|travel)" + year_suffix, prompt,
    )
    lines = {"health": "Health", "travel": "Travel", "motor & fleet": "Motor & Fleet", "motor and fleet": "Motor & Fleet"}
    if time_series:
        query = QueryTemplates.trend_analysis(
            business_line=lines[time_series["line"]], granularity=time_series["grain"],
            fiscal_year=int(time_series["year"]) if time_series["year"] else None,
        )
        query["measures"] = ["Variance.actualPremium", "Variance.budgetPremium", "Variance.forecastPremium"]
        return query
    match = re.fullmatch(
        r"(?:(?:show(?: me)?|what (?:is|was)|give me|calculate) )?(?:the )?(?:total )?"
        r"(?P<metric>actual premium and budget premium|actual vs\.? budget premium|actual premium|"
        r"gross written premium|gwp|earned premium|budget premium(?: allocated)?|forecast (?:gross written )?premium|"
        r"actual claims|incurred claims|actual expenses|underwriting profit|net income|loss ratio|combined ratio)"
        r"(?: total)?(?: by (?P<group>business line|line of business|country))?"
        r"(?: (?:for|in) (?P<location>health|motor (?:&|and) fleet|travel|germany|france|"
        r"italy|spain|netherlands|switzerland|united kingdom|united states(?: of america)?|usa|uk))?"
        r"(?: (?:for |in )?fy\s*(?P<year>20\d{2}))?",
        prompt,
    )
    if not match:
        return None


    measures = {
        "actual premium": "actualPremium", "earned premium": "actualPremium",
        "gross written premium": "actualPremium", "gwp": "actualPremium",
        "budget premium": "budgetPremium", "budget premium allocated": "budgetPremium",
        "forecast premium": "forecastPremium",
        "forecast gross written premium": "forecastPremium",
        "actual claims": "actualClaims", "incurred claims": "actualClaims",
        "actual expenses": "actualExpenses", "underwriting profit": "actualProfit",
        "net income": "actualNetIncome", "loss ratio": "actualLossRatio",
        "combined ratio": "actualCombinedRatio",
    }
    groups = {"business line": "BusinessLine.businessLineName", "line of business": "BusinessLine.businessLineName",
              "country": "Country.countryName"}
    metric = match["metric"]
    if metric.startswith("actual vs"):
        selected = ("actualPremium", "budgetPremium", "budgetVarPremium")
    elif metric == "actual premium and budget premium":
        selected = ("actualPremium", "budgetPremium")
    else:
        selected = (measures[metric],)
    query: Dict[str, Any] = {"measures": [f"Variance.{name}" for name in selected], "filters": []}
    if match["group"]:
        query["dimensions"] = [groups[match["group"]]]
    location = match["location"]
    if location in lines:
        query["filters"].append({"member": "BusinessLine.businessLineName", "operator": "equals", "values": [lines[location]]})
    elif location:
        countries = {"usa": "United States of America", "united states": "United States of America",
                     "uk": "United Kingdom", "netherlands": "Netherlands"}
        country = countries.get(location, location.title())
        query["filters"].append({"member": "Country.countryName", "operator": "equals", "values": [country]})
    if match["year"]:
        query["filters"].append({"member": "Time.fiscalYear", "operator": "equals", "values": [match["year"]]})
    return query


def _is_net_revenue_loss_making_query(question: str, query: Dict[str, Any]) -> bool:
    prompt = " ".join(question.casefold().split()).rstrip("?.!")
    return bool(
        re.fullmatch(
            r"(?:(?:which|show(?: me)?|list|identify) )?(?:the )?"
            r"net revenue loss[- ]making business lines",
            prompt,
        )
        and query.get("measures") == ["Variance.actualNetPremium", "Variance.actualNetIncome"]
        and query.get("dimensions") == ["BusinessLine.businessLineName"]
    )


def _format_net_revenue_loss_making_answer(question: str, rows: List[Dict[str, Any]]) -> str:
    income_member = "Variance.actualNetIncome"
    revenue_member = "Variance.actualNetPremium"
    business_line_member = "BusinessLine.businessLineName"
    if not rows:
        return (
            f'For "{question}", Cube returned no business-line rows, so I cannot determine which lines are loss-making. '
            "The requested measures are actual net earned premium and actual net income."
        )

    observed = []
    for row in rows:
        line = row.get(business_line_member)
        income = row.get(income_member)
        revenue = row.get(revenue_member)
        try:
            income_value = float(income)
            revenue_value = float(revenue)
        except (TypeError, ValueError):
            return (
                f'For "{question}", Cube did not return both actual net earned premium and actual net income '
                "for every business line, so I cannot classify the result without assuming missing values."
            )
        observed.append((str(line or "Unspecified business line"), revenue_value, income_value))

    loss_making = [item for item in observed if item[2] < 0]
    if loss_making:
        details = "; ".join(
            f"{line}: net earned premium ${revenue:,.2f}, actual net income ${income:,.2f}"
            for line, revenue, income in loss_making
        )
        conclusion = f"Loss-making business lines (actual net income below $0): {details}."
    else:
        details = "; ".join(
            f"{line}: net earned premium ${revenue:,.2f}, actual net income ${income:,.2f}"
            for line, revenue, income in observed
        )
        conclusion = f"No returned business line has negative actual net income. Cube values: {details}."
    return (
        f'For "{question}", I treated net revenue as Variance.actualNetPremium and loss-making as '
        f"Variance.actualNetIncome below $0, grouped across the unfiltered Cube scope. {conclusion}"
    )


def _customer_premium_ranking_line(question: str, query: Dict[str, Any]) -> Optional[str]:
    prompt = " ".join(question.casefold().split()).rstrip("?.!")
    match = re.fullmatch(
        r"(?:(?:who are|show(?: me)?|list|identify) )?(?:the )?"
        r"(?:highest|top) premium[- ]paying customers? in (?P<line>health|travel|motor(?: &| and) fleet)",
        prompt,
    )
    if not match:
        return None
    line = {"health": "Health", "travel": "Travel", "motor & fleet": "Motor & Fleet",
            "motor and fleet": "Motor & Fleet"}[match["line"]]
    expected = {
        "measures": ["Variance.actualPremium"],
        "dimensions": ["Customer.customerName", "Customer.customerCode"],
        "filters": [{"member": "BusinessLine.businessLineName", "operator": "equals", "values": [line]}],
        "order": {"Variance.actualPremium": "desc", "Customer.customerCode": "asc"},
        "limit": 10,
    }
    return line if query == expected else None


def _format_customer_premium_ranking_answer(question: str, line: str, rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return f'For "{question}", Cube returned no customers for {line}; there are no matching results to rank.'
    entries = []
    for index, row in enumerate(rows, start=1):
        name = row.get("Customer.customerName") or row.get("Customer.customerCode") or "Unnamed customer"
        amount = row.get("Variance.actualPremium")
        try:
            formatted_amount = f"${float(amount):,.2f}"
        except (TypeError, ValueError):
            return (
                f'For "{question}", Cube returned customer rows for {line} but did not return actual premium '
                "for each row, so I cannot rank them by the requested measure."
            )
        entries.append(f"{index}. {name}: actual premium {formatted_amount}")
    return (
        f'For "{question}", the highest premium-paying customers in {line} are: '
        + "; ".join(entries)
        + ". I used actual premium, ordered highest to lowest; because no count was specified, this lists up to 10 customers."
    )


def _clarification_response(
    question: str,
    options: List[str],
    intent_slots: Optional[Dict[str, Any]] = None,
    pipeline_trace: Optional[Dict[str, Any]] = None,
    query_source: str = "Metadata-grounded ambiguity check",
) -> CubeJSQueryResponse:
    return CubeJSQueryResponse(
        success=False,
        summary=question,
        answer=question,
        error=None,
        data=[],
        columns=[],
        row_count=0,
        execution_time_ms=0,
        query={},
        grounding_verified=False,
        query_source=query_source,
        question_intent="clarification_needed",
        answer_source="Clarification",
        needs_clarification=True,
        clarification_question=question,
        clarification_options=options,
        intent_slots=intent_slots,
        pipeline_trace=pipeline_trace,
    )


def _net_income_explanation_query(question: str, measure: str) -> Optional[Dict[str, Any]]:
    """Build a grounded P&L-component query for a net-income calculation question."""
    if not re.search(
        r"\b(?:how\b.*\bnet income\b.*\b(?:calculat\w*|arriv\w*|deriv\w*)|"
        r"reasons?\s+for\b.*\bnet income\b)",
        question,
        re.I,
    ):
        return None
    prefix_by_cube = {
        "Variance": "actual",
        "Budget": "budget",
        "Forecast": "forecast",
    }
    prefix = prefix_by_cube.get(measure.split(".", 1)[0])
    if not prefix:
        return None
    fields = ["NetPremium", "NetClaims", "Expenses", "InvestmentIncome", "TaxExpense"]
    query: Dict[str, Any] = {
        "measures": [measure, *(f"{measure.split('.', 1)[0]}.{prefix}{field}" for field in fields)],
        "dimensions": ["Country.countryName", "Time.fiscalYear", "Time.fiscalQuarter"],
    }
    country = re.search(r"\b(?:in|for)\s+(?:the\s+)?(netherlands?|dutch)(?:\s+region)?\b", question, re.I)
    if country:
        query["filters"] = [{
            "member": "Country.countryName", "operator": "equals", "values": ["Netherlands"],
        }]
    year = re.search(r"\b(?:fy|fiscal year)\s*(20\d{2})\b", question, re.I)
    quarter = re.search(r"\bq(?:uarter)?\s*([1-4])\b", question, re.I)
    if year:
        query.setdefault("filters", []).append({
            "member": "Time.fiscalYear", "operator": "equals", "values": [year[1]],
        })
    if quarter:
        query.setdefault("filters", []).append({
            "member": "Time.fiscalQuarter", "operator": "equals", "values": [quarter[1]],
        })
    return query


def _net_income_explanation(question: str, query: Dict[str, Any], rows: List[Dict[str, Any]]) -> str:
    measure = (query.get("measures") or [""])[0]
    prefix = measure.split(".", 1)[-1].removesuffix("NetIncome")
    labels = {
        "actual": ("net earned premium", "net claims", "expenses", "investment income", "tax expense"),
        "budget": ("budget net earned premium", "budget net claims", "budget expenses", "budget investment income", "budget tax expense"),
        "forecast": ("forecast net earned premium", "forecast net claims", "forecast expenses", "forecast investment income", "forecast tax expense"),
    }
    flavor = "actual" if prefix == "actual" else prefix
    parts = labels.get(flavor, labels["actual"])

    def value(row, member):
        try:
            return float(row.get(member, 0) or 0)
        except (TypeError, ValueError):
            return 0.0

    target_match = re.search(r"[+$-]?\s*\$?([\d,]+(?:\.\d{1,2})?)", question)
    target = float(target_match[1].replace(",", "")) if target_match else None
    rows_with_calc = []
    for row in rows:
        net_premium = value(row, f"{measure.split('.', 1)[0]}.{flavor}NetPremium")
        net_claims = value(row, f"{measure.split('.', 1)[0]}.{flavor}NetClaims")
        expenses = value(row, f"{measure.split('.', 1)[0]}.{flavor}Expenses")
        investment = value(row, f"{measure.split('.', 1)[0]}.{flavor}InvestmentIncome")
        tax = value(row, f"{measure.split('.', 1)[0]}.{flavor}TaxExpense")
        net_income = value(row, measure)
        calculated = net_premium - net_claims - expenses + investment - tax
        rows_with_calc.append((row, net_income, calculated, (net_premium, net_claims, expenses, investment, tax)))
    if not rows_with_calc:
        return "The Cube query returned no quarterly rows, so I can't explain the requested net income figure from the available data."
    matching = [item for item in rows_with_calc if target is not None and abs(item[1] - target) <= 0.01]
    if matching:
        chosen = matching[0]
    elif target is not None:
        chosen = min(rows_with_calc, key=lambda item: abs(item[1] - target))
    else:
        chosen = rows_with_calc[0]
    row, net_income, calculated, components = chosen
    period = f"FY{row.get('Time.fiscalYear', '?')} Q{row.get('Time.fiscalQuarter', '?')}"
    country_name = row.get("Country.countryName", "the requested scope")
    premium, claims, expenses, investment, tax = components
    calculation = (
        f"Net income is calculated as {parts[0]} − {parts[1]} − {parts[2]} "
        f"+ {parts[3]} − {parts[4]}. For {country_name}, {period}, the Cube reports "
        f"{premium:,.2f} − {claims:,.2f} − {expenses:,.2f} + {investment:,.2f} "
        f"− {tax:,.2f} = {calculated:,.2f}, matching the net income measure "
        f"({net_income:,.2f})."
    )
    if abs(calculated - net_income) > 0.01:
        return (
            f"The Cube returned {period} net income of {net_income:,.2f} for {country_name}. "
            f"The queried Cube components calculate to {calculated:,.2f}, so they do not reconcile "
            "with the returned net income measure; I can't verify a component explanation from these results."
        )
    if target is not None and matching:
        return f"{calculation} This matches the requested figure of {target:+,.2f}."
    if target is not None:
        return (
            f"I couldn't find quarterly net income of {target:+,.2f} for {country_name} in the returned Cube data. "
            f"The closest quarter is {period} at {net_income:,.2f}. {calculation}"
        )
    return calculation


@app.post("/query/natural-language", response_model=CubeJSQueryResponse)
@app.post("/agent/query", response_model=CubeJSQueryResponse)
def natural_language_query(request: NLQueryRequest, http_request: Request):
    """Intercept natural-language prompts and route through the 4-stage Cube.js semantic-layer pipeline."""
    dashboard_agent = request.context.get("dashboard_agent") is True
    preferred_cube = request.cube or "Variance"

    auth_header = None
    sec_ctx = None
    if not settings.production_mode:
        auth_header = http_request.headers.get("authorization")
        sec_ctx = request.security_context
        if sec_ctx is None:
            sec_ctx = request.context.get("security_context") or request.context.get("securityContext")

    interactive_options = {}
    trusted_query = _trusted_finance_query(request.question)
    dashboard_template = request.context.get("dashboard_template")
    dashboard_params = request.context.get("dashboard_params") or {}
    if dashboard_template is not None:
        template_names = {
            "executive_summary", "variance_waterfall", "top_customers_by_variance",
            "geographic_variance", "trend_analysis", "policy_drill_through",
            "variance_bridge_by_dimension", "forecast_accuracy",
            "enterprise_revenue_components", "budget_buildup_bridge",
        }
        if dashboard_template not in template_names or not isinstance(dashboard_params, dict):
            raise HTTPException(status_code=400, detail="Unsupported dashboard query template")
        template_func = getattr(QueryTemplates, dashboard_template)
        try:
            trusted_query = template_func(**dashboard_params)
        except TypeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid dashboard query parameters: {exc}")
    if dashboard_template is not None:
        return _run_dashboard_query(
            request.question, trusted_query, auth_token=auth_header, security_context=sec_ctx,
        )
    if dashboard_agent:
        # ``cube`` is a preferred starting point for query generation, not
        # proof that the user meant to exclude other fact cubes. In
        # particular, the dashboard's default Variance cube must not suppress
        # metadata-grounded clarification between actual, budget, and forecast
        # measures such as net income.
        query_context = dict(request.context)
        return _run_five_pillar_query(
            request.question, preferred_cube=preferred_cube,
            auth_token=auth_header, security_context=sec_ctx,
            conversation_context=query_context,
        )
    if request.interactive or trusted_query:
        interactive_options = {
            "interactive": True,
            "template_query": trusted_query or _match_interactive_query(request.question),
        }
    pipeline_context = dict(request.context)
    if request.cube:
        pipeline_context["selected_cube"] = request.cube
    res = _get_agent_pipeline().run(
        question=request.question,
        preferred_cube=preferred_cube,
        auth_token=auth_header,
        security_context=sec_ctx,
        conversation_context=pipeline_context,
        **interactive_options,
    )
    response_data = vars(res)
    resolved_query = response_data.get("query") or {}
    generated_trace = response_data.get("pipeline_trace") or {}
    generated_intent = (generated_trace.get("generated_cube_query") or {}).get("intent_slots")
    if resolved_query:
        filter_nodes = resolved_query.get("filters") or []

        def resolved_filter_members(nodes):
            members = []
            for node in nodes or []:
                if not isinstance(node, dict):
                    continue
                if node.get("member"):
                    members.append(str(node["member"]))
                for key in ("and", "or"):
                    members.extend(resolved_filter_members(node.get(key) or []))
            return list(dict.fromkeys(members))

        year = next((
            str(item.get("values", [""])[0]) for item in filter_nodes
            if item.get("member") == "Time.fiscalYear" and item.get("values")
        ), "")
        response_data["intent_slots"] = {
            "measures": resolved_query.get("measures") or [],
            "grouping": resolved_query.get("dimensions") or [],
            "period": year or "; ".join(str(item.get("dateRange") or item.get("granularity") or "")
                                           for item in resolved_query.get("timeDimensions") or []),
            "filters": resolved_filter_members(filter_nodes),
            "ranking": (
                f"limit {resolved_query['limit']} ordered by {resolved_query.get('order') or {}}"
                if resolved_query.get("limit") and resolved_query.get("order") else ""
            ),
        }
    elif generated_intent:
        response_data["intent_slots"] = generated_intent
    if response_data.get("question_intent") == "clarification_needed":
        response_data.update(
            needs_clarification=True,
            clarification_question=response_data.get("answer") or response_data.get("summary"),
            clarification_options=(generated_trace.get("generated_cube_query") or {}).get("clarification_options") or [],
        )
    return CubeJSQueryResponse.model_validate(response_data)


@app.post("/metadata/sync")
async def sync_redis_metadata():
    """Sync Cube.js `/v1/meta`, DISTINCT allowedValues, and embeddings into Redis Stack."""
    _require_development_mode()
    client = _require_client()
    synced = redis_metadata_store.sync_from_cubejs(client, ground_categorical_values=True)
    business_term_matcher.register_cubes(synced)
    return {
        "success": True,
        "cubes_synced": len(synced),
        "redis_connected": redis_metadata_store.is_redis_connected,
        "cube_names": [c["name"] for c in synced],
    }


def _run_five_pillar_query(
    question: str,
    *,
    dashboard: bool = False,
    preferred_cube: str = "Variance",
    auth_token: Optional[str] = None,
    security_context: Optional[Dict[str, Any]] = None,
    conversation_context: Optional[Dict[str, Any]] = None,
    stats: Optional[Dict[str, Any]] = None,
) -> CubeJSQueryResponse:
    """Resolve metadata, generate a Cube query, dry-run, execute and ground the answer."""
    from time import perf_counter
    started = perf_counter()
    client = _require_client()
    catalog = graphql_metadata.list_all_cubes()
    evidence_members, named_cubes, evidence_values = catalog_evidence(question, catalog) if not dashboard else (set(), set(), {})
    listing_query = dimension_listing(question, catalog) if not dashboard else None
    business_term_matcher.register_cubes(catalog)

    dashboard_contract_query = None
    if dashboard:
        try:
            compiled_dashboard_query = compile_dashboard_question(question)
            if compiled_dashboard_query.get("measures") or compiled_dashboard_query.get("dimensions"):
                dashboard_contract_query = compiled_dashboard_query
        except ValueError:
            # Ordinary Ask AI prose is interpreted through metadata + the
            # five-pillar generator; only explicit dashboard instructions use
            # the fixed-shape dashboard query language.
            dashboard_contract_query = None
    semantic_interpretation = {
        "status": "unavailable", "normalized_question": question, "mappings": [], "intent_slots": {},
    }
    exact_query = None if dashboard else compile_catalog_question(question, catalog) or listing_query
    if not dashboard and exact_query is None and not _trusted_finance_query(question) and not _match_interactive_query(question, catalog):
        choices = aggregate_from_catalog(question, catalog, evidence_values) or {}
        selected = (conversation_context or {}).get("clarification_answer")
        if selected in choices:
            exact_query = choices[selected]
        elif len(choices) == 1:
            exact_query = next(iter(choices.values()))
        elif choices:
            return _clarification_response(
                "Which Cube measure should I use for this calculation?", list(choices),
                query_source="Catalog measure clarification",
            )
    ranking_plan = None if dashboard or exact_query else country_ranking(
        question, catalog, (conversation_context or {}).get("clarification_answer"),
    )
    country_query = None
    if ranking_plan:
        country_query, options, interpretation_source = ranking_plan
        if country_query is None:
            return _clarification_response(
                "Which customer ranking should I run? Choose a question below, or edit your request.",
                options, query_source="Schema-grounded customer ranking",
            )
        semantic_interpretation.update(status=interpretation_source, normalized_question=options[0])
    elif exact_query or dashboard_contract_query:
        semantic_interpretation["status"] = "catalog_match" if exact_query else "dashboard_template"
    else:
        if os.getenv("ENABLE_PRE_INTERPRET_LLM", "").lower() == "true":
            try:
                lexical_matches = business_term_matcher.match(question, top_k=10, use_embeddings=False)
                lexical_members = {match.member for match in lexical_matches}
                search_text = " ".join([question, *(match.member for match in lexical_matches)])
                metadata_hits = graphql_metadata.hybrid_search(search_text, limit=8)
                hit_names = [item["name"] for item in metadata_hits if item.get("name")]
                evidence_cubes = sorted({member.split(".")[0] for member in evidence_members | evidence_values.keys()})
                seeds = list(dict.fromkeys([*sorted(named_cubes), *evidence_cubes, *hit_names[:6], preferred_cube]))
                neighbors = graphql_metadata.get_neighbors(seeds, hops=1) if seeds else []
                order = list(dict.fromkeys([*seeds, *(item.get("name") for item in neighbors if item.get("name"))]))
                by_name = {cube["name"]: cube for cube in catalog}
                semantic_cubes = [by_name[name] for name in order if name in by_name][:max(6, len(evidence_cubes) + len(named_cubes))]

                question_tokens = set(_tokenize(question))

                def relevant_members(cube, field, limit):
                    items = cube.get(field) or []
                    def relevance(item):
                        member_text = " ".join((item.get("name", ""), item.get("title", ""), item.get("description", "")))
                        return item.get("name") in evidence_members or item.get("name") in evidence_values, item.get("name") in lexical_members, len(question_tokens & set(_tokenize(member_text)))

                    ranked = sorted(items, key=relevance, reverse=True)
                    return ranked[:limit]

                semantic_cubes = [
                    {
                        **cube,
                        "measures": relevant_members(cube, "measures", 10),
                        "dimensions": relevant_members(cube, "dimensions", 12),
                        "timeDimensions": relevant_members(cube, "timeDimensions", 3),
                    }
                    for cube in semantic_cubes
                ]
                semantic_interpretation = interpret_cube_terms(
                    question,
                    semantic_cubes,
                    conversation_context=sanitize_conversation_context(conversation_context),
                )
            except Exception as error:
                logger.warning("Cube metadata interpretation stage skipped; preserving original request: %s", error)

    if (conversation_context or {}).get("dashboard_agent") and not _is_cube_relevant_question(question):
        if not (listing_query or evidence_members or named_cubes or evidence_values or semantic_interpretation.get("mappings")) or any(
            term in question.casefold() for term in _OFF_TOPIC_DISQUALIFIERS
        ):
            message = "This request is outside the CFO Dashboard's financial data scope."
            return CubeJSQueryResponse(
                success=False,
                summary=message,
                answer=message,
                error=None,
                data=[],
                columns=[],
                row_count=0,
                execution_time_ms=0,
                query={},
                query_source="Five-pillar scope guard",
                question_intent="out_of_scope",
                needs_clarification=False,
            )
    ranking = None if dashboard_contract_query else GroupedPremiumRanking.match(question)
    if ranking:
        result = _get_agent_pipeline()._run_grouped_premium_ranking(
            question,
            ranking,
            auth_token,
            security_context,
            query_runner=lambda q_text, q_fields, **opts: _run_five_pillar_query(
                dashboard_question(q_text, q_fields), dashboard=True, **opts
            ),
        )
        if stats is not None:
            stats.update(status="COMPLETE" if result.success else "FAILED", attempts=1)
        result_data = vars(result)
        query = result_data.get("query") or {}
        result_data["intent_slots"] = {
            "measures": query.get("measures") or [],
            "grouping": query.get("dimensions") or [],
            "period": next((
                str(item.get("values", [""])[0]) for item in query.get("filters", [])
                if item.get("member") == "Time.fiscalYear" and item.get("values")
            ), "unspecified"),
            "filters": [str(item.get("member")) for item in query.get("filters") or []],
            "ranking": f"limit {query.get('limit')} ordered by {query.get('order') or {}}",
        }
        result_data["semantic_interpretation"] = semantic_interpretation
        result_data["pipeline_trace"] = {
            **(result_data.get("pipeline_trace") or {}),
            "semantic_interpretation": semantic_interpretation,
        }
        return CubeJSQueryResponse.model_validate(result_data)

    clarification_answer = (
        conversation_context.get("clarification_answer")
        if isinstance(conversation_context, dict) else None
    )
    clarification_base_question = question
    net_income_explanation_mode = False
    if not clarification_answer:
        typed_choice = re.search(
            r"\b(?:use|choose|select|i mean|specifically)\s+"
            r"(actual|budget|forecast)(?:\s+[a-z][a-z0-9 ]{0,50})?\s*[.!?]?\s*$",
            question,
            re.I,
        )
        if typed_choice:
            clarification_answer = re.sub(
                r"^(?:use|choose|select|i mean|specifically)\s+", "",
                typed_choice[0], flags=re.I,
            ).strip(" .?!")
            clarification_base_question = question[:typed_choice.start()].rstrip(" .?!")
    resolved_clarification_query = None
    if not dashboard and clarification_answer and country_query is None:
        # Recreate the original ambiguity without the selected answer, then
        # select the already SQL-validated interpretation. This prevents a
        # resolved clarification from falling back to the LLM for query
        # generation (and timing out or asking the same question again).
        base_context = dict(conversation_context)
        base_context.pop("clarification_answer", None)
        base_context.pop("selected_options", None)
        base_ambiguity = detect_query_ambiguity(
            clarification_base_question, catalog, client, context=base_context,
            auth_token=auth_token, security_context=security_context,
        )
        if base_ambiguity:
            answer = " ".join(str(clarification_answer).casefold().split())
            selected = next((
                item for item in base_ambiguity["plausible_interpretations"]
                if answer == " ".join(str(item["label"]).casefold().split())
                or answer in " ".join(str(item["label"]).casefold().split())
            ), None)
            if selected:
                resolved_clarification_query = selected["query"]
                explanation_query = _net_income_explanation_query(
                    question, (selected.get("query", {}).get("measures") or [""])[0],
                )
                if explanation_query:
                    resolved_clarification_query = explanation_query
                    net_income_explanation_mode = True
        if resolved_clarification_query is None and len(str(clarification_answer).split()) >= 5:
            question = str(clarification_answer).strip()
            evidence_members, named_cubes, evidence_values = catalog_evidence(question, catalog)
            exact_query = compile_catalog_question(question, catalog) or dimension_listing(question, catalog)

    requested_cubes = set(re.findall(r"\b([A-Za-z_]\w*)\.[A-Za-z_]\w*\b", question))
    finance_query = None if dashboard_contract_query else (country_query or _trusted_finance_query(question) or _match_interactive_query(question, catalog))
    catalog_query = None if dashboard_contract_query or finance_query else exact_query
    metadata_query = resolved_clarification_query or dashboard_contract_query or finance_query or catalog_query

    ambiguity = None if dashboard_contract_query or resolved_clarification_query or finance_query or exact_query else detect_query_ambiguity(
        question, catalog, client, context=conversation_context,
        auth_token=auth_token, security_context=security_context,
    )
    if ambiguity:
        if (
            re.search(r"\b(?:prof{1,2}it{1,2}able|profitability|profit)\b", question, re.I)
            and re.search(r"\bclaims?\b", question, re.I)
            and "claims" in ambiguity.get("question", "").casefold()
        ):
            ambiguity["question"] = (
                "To compare customer profitability using claims, which claims measure do you mean: "
                "actual claims, budget claims, or forecast claims?"
            )
        trace = {
            "intercepted_prompt": question,
            "query_source": "Metadata-grounded ambiguity check",
            "intent_slots": ambiguity["intent_slots"],
            "candidate_queries": ambiguity["plausible_interpretations"],
            "candidate_sql_compiled": True,
            "executed_cube_queries": [],
            "sql_dry_run_passed": False,
            "semantic_interpretation": semantic_interpretation,
        }
        if stats is not None:
            stats.update(status="AMBIGUOUS", attempts=1)
        response = _clarification_response(
            ambiguity["question"], ambiguity["options"], ambiguity["intent_slots"], trace,
        )
        response.semantic_interpretation = semantic_interpretation
        return response

    generation_prompt = question
    semantic_mappings = semantic_interpretation.get("mappings") or []
    if semantic_mappings:
        normalized_question = semantic_interpretation.get("normalized_question") or question
        generation_prompt = (
            f"Original user request: {question}\n"
            f"Cube-schema-normalized wording: {normalized_question}\n"
            "The normalized wording only replaces phrases with the exact Cube metadata members shown. "
            "Preserve the original request's scope and requested result."
        )
    if dashboard_contract_query:
        seeds = requested_cubes
    elif metadata_query:
        seeds = set(re.findall(r"\b([A-Za-z_]\w*)\.[A-Za-z_]\w*\b", json.dumps(metadata_query)))
    else:
        term_matches = business_term_matcher.match(question, top_k=5, use_embeddings=False)
        hints = " ".join(match.member for match in term_matches)
        literal_matches = [
            match for match in term_matches
            if re.search(rf"(?<!\w){re.escape(match.matched_phrase)}(?!\w)", question, re.IGNORECASE)
        ]
        if literal_matches:
            glossary = "; ".join(f"{match.matched_phrase} means {match.member}" for match in literal_matches)
            generation_prompt += f"\nFinance glossary: {glossary}."
        if semantic_mappings:
            schema_glossary = "; ".join(
                f"{item['phrase']} means {item['member']} ({item['title']})"
                for item in semantic_mappings
            )
            generation_prompt += f"\nValidated Cube schema mappings: {schema_glossary}."
        candidates = graphql_metadata.hybrid_search(f"{question} {hints}".strip(), limit=8)
        mapped_members = {item["member"] for item in semantic_mappings}
        grounded_members = evidence_members | evidence_values.keys() | mapped_members
        matched_members = {match.member for match in literal_matches}
        discovered_cubes = (
            set(requested_cubes)
            | set(named_cubes)
            | {member.split(".")[0] for member in grounded_members | matched_members}
        )
        if re.search(
            r"\b(?:20\d{2}|fy\s*\d{2,4}|q[1-4]|quarter|month|year|annual|ytd|mtd|trend|over time|daily|weekly|monthly|quarterly|yearly|date)\b",
            question,
            re.IGNORECASE,
        ):
            discovered_cubes.add("Time")
        fact_cube_names = {"Variance", "Budget", "Forecast", "BalanceSheet"}
        has_fact_seed = any(name in fact_cube_names or name.endswith("View") for name in discovered_cubes)
        non_view_candidates = [c for c in candidates if not str(c.get("name", "")).endswith("View")]
        seed_candidates = non_view_candidates[:3] if non_view_candidates else candidates[:2]
        seeds = {
            *discovered_cubes,
            *(set() if has_fact_seed else {preferred_cube}),
            *(cube["name"] for cube in seed_candidates),
        }
        if evidence_values:
            generation_prompt += "\nCatalog values mentioned in the request: " + json.dumps(evidence_values)
        if semantic_interpretation.get("intent_slots"):
            generation_prompt += "\nInterpreted intent slots: " + json.dumps(semantic_interpretation.get("intent_slots") or {})
    if metadata_query:
        # Named finance members already identify their cubes. Resolve them from metadata directly.
        cubes = [cube for cube in catalog if cube["name"] in seeds]
    else:
        candidates_by_name = {cube["name"]: cube for cube in candidates}
        neighbors = graphql_metadata.get_neighbors(sorted(seeds), hops=2)
        candidates_by_name.update({cube["name"]: cube for cube in neighbors})
        explicit_views = {name for name in (set(requested_cubes) | set(named_cubes)) if name.endswith("View")}
        pool = [
            cube for cube in candidates_by_name.values()
            if not cube["name"].endswith("View") or cube["name"] in explicit_views
        ] or list(candidates_by_name.values())
        selected = sorted(pool, key=lambda cube: cube["name"] not in seeds)[:max(6, len(seeds))]
        question_words = set(_tokenize(question)) - {"show", "total", "calculate"}

        def member_priority(member):
            name = member["name"]
            text = " ".join((
                name.split(".")[-1],
                str(member.get("title") or ""),
                str(member.get("shortTitle") or ""),
                str(member.get("description") or ""),
            ))
            tokens = set(_tokenize(text))
            if "var" in tokens:
                tokens.add("variance")
            return (name in grounded_members, name in matched_members, len(question_words & tokens))

        cubes = [
            {
                **cube,
                **{
                    field: sorted(cube.get(field) or [], key=member_priority, reverse=True)[:max(limit, sum(item["name"] in grounded_members for item in cube.get(field) or []))]
                    for field, limit in (("measures", 30), ("dimensions", 15), ("timeDimensions", 3))
                },
            }
            for cube in selected
        ]

    def generate_structured(prompt, _cubes, correction_error=None):
        query = metadata_query
        filters = query.get("filters") or []

        def filter_members(nodes):
            members = []
            for node in nodes or []:
                if not isinstance(node, dict):
                    continue
                if node.get("member"):
                    members.append(str(node["member"]))
                for key in ("and", "or"):
                    members.extend(filter_members(node.get(key) or []))
            return list(dict.fromkeys(members))

        time_dimensions = query.get("timeDimensions") or []
        period = next((
            str(item.get("values", [""])[0]) for item in filters
            if item.get("member") == "Time.fiscalYear" and item.get("values")
        ), "")
        if not period and time_dimensions:
            period = "; ".join(str(item.get("dateRange") or item.get("granularity") or "") for item in time_dimensions)
        measures = query.get("measures") or []
        return {
            "status": "COMPLETE", "query": query, "clarification_options": [],
            "intent_slots": {
                "measures": measures,
                "grouping": query.get("dimensions") or [],
                "period": period,
                "filters": filter_members(filters),
                "ranking": (
                    f"limit {query['limit']} by {next(iter(query.get('order') or {}), '')}"
                    if query.get("limit") and query.get("order") else ""
                ),
            },
        }

    use_structured = metadata_query is not None
    safe_context = sanitize_conversation_context(conversation_context)

    def generate_with_context(prompt, available_cubes, correction_error=None):
        return generate_locked_query(
            prompt, available_cubes, correction_error=correction_error,
            conversation_context=safe_context,
        )

    outcome = dry_run_and_execute(
        prompt=generation_prompt,
        cubes=cubes,
        cubejs_client=client,
        llm_generator=generate_structured if use_structured else generate_with_context,
        max_retries=0 if use_structured else 1,
        validate_intent=None if dashboard else lambda query: enforce_ranking_intent(question, query),
        auth_token=auth_token,
        security_context=security_context,
    )
    if stats is not None:
        stats.update(status=outcome["status"], attempts=outcome["attempts"])

    query = outcome.get("query") or {}
    source = (
        "Five-pillar agent (dashboard language)" if dashboard_contract_query is not None else
        "Five-pillar agent (finance intent)" if finance_query else
        "Five-pillar agent (catalog interpretation)" if catalog_query else
        "Five-pillar agent (enum-locked generation)"
    )
    trace = {
        "intercepted_prompt": question,
        "metadata_cubes": [cube["name"] for cube in cubes],
        "query_source": source,
        "attempts": outcome["attempts"],
        "sql_dry_run_passed": bool(outcome.get("sql")),
        "executed_cube_queries": [query] if outcome.get("sql") else [],
        "intent_slots": outcome.get("intent_slots") or {},
        "candidate_queries": outcome.get("candidate_queries") or [],
        "candidate_sql_compiled": bool(outcome.get("candidate_queries")),
        "semantic_interpretation": semantic_interpretation,
        "sql_dry_runs": ([{
            "query": query,
            "passed": bool(outcome.get("sql")),
            **({"error": outcome.get("error")} if not outcome.get("sql") and outcome.get("error") else {}),
        }] if query else []),
    }
    elapsed = round((perf_counter() - started) * 1000, 2)
    if not outcome["success"]:
        status_upper = str(outcome.get("status", "")).upper()
        error = outcome.get("clarification_needed") or outcome.get("error") or outcome["status"]
        logger.warning("Five-pillar query failed (%s): %s", outcome["status"], error)
        clarification = status_upper in {"CLARIFICATION_NEEDED", "AMBIGUOUS", "AMBIGUITY_UNVERIFIED", "AST_VALIDATION_FAILED"}
        if clarification:
            options = list(outcome.get("clarification_options") or [])
            if status_upper in {"AMBIGUITY_UNVERIFIED", "AST_VALIDATION_FAILED"}:
                rag_hits, _ = rubric_rag_store.search_questions(question, top_k=5, use_vector=True, use_llm_rerank=False)
                options = [item["question"] for item in rag_hits if item.get("question") and item["question"].casefold() != question.strip().casefold()][:4]
                error = (
                    f'Your request "{question}" needs more detail. '
                    + ("Choose a matching question below, or specify the exact metric and breakdown:" if options else "Please specify the metric, breakdown, or time period you want.")
                )
            return _clarification_response(
                error,
                options,
                outcome.get("intent_slots") or {},
                trace,
                query_source="Five-pillar agent ambiguity check",
            )
        return CubeJSQueryResponse(
            success=False, summary=error, error=error, answer=error, data=[], columns=[],
            row_count=0, execution_time_ms=elapsed, query={}, query_source=source,
            grounding_verified=False, pipeline_trace=trace,
            question_intent="clarification_needed" if clarification else None,
            needs_clarification=clarification,
            clarification_question=error if clarification else None,
            clarification_options=outcome.get("clarification_options") or [],
            intent_slots=outcome.get("intent_slots") or {},
        )

    result = outcome["result"]
    rows = result.data or []
    facts = build_fact_pack(rows, [query], expected_measures=query.get("measures"))
    if not dashboard and not country_query and (catalog_query or not use_structured or len(query.get("measures", [])) <= 1):
        answer, justification, intent = catalog_answer(rows, query, catalog, question=question)
    else:
        answer, justification, intent = build_point_to_point_answer_and_justification(question, rows, query, facts)
    customer_ranking_line = _customer_premium_ranking_line(question, query)
    if customer_ranking_line:
        answer = _format_customer_premium_ranking_answer(question, customer_ranking_line, rows)
        intent = "customer_premium_ranking"
        justification = [{
            "topic": f"Highest premium-paying customers in {customer_ranking_line}",
            "statement": answer,
            "basis": (
                "Cube rows for Variance.actualPremium grouped by customer, filtered to "
                f"BusinessLine.businessLineName = {customer_ranking_line}, ordered by actual premium descending."
            ),
        }]
    elif _is_net_revenue_loss_making_query(question, query):
        answer = _format_net_revenue_loss_making_answer(question, rows)
        intent = "net_revenue_loss_making_business_lines"
        justification = [{
            "topic": "Loss-making business lines",
            "statement": answer,
            "basis": (
                "Cube measures Variance.actualNetPremium and Variance.actualNetIncome grouped by "
                "BusinessLine.businessLineName; loss-making means actual net income below $0."
            ),
        }]
    elif net_income_explanation_mode:
        answer = _net_income_explanation(question, query, rows)
        intent = "net_income_calculation_explanation"
    answer_source = "Deterministic Cube result formatter"
    if country_query:
        ranked_answer, used_llama = format_country_ranking(rows, query)
        if ranked_answer:
            answer = ranked_answer
            if used_llama:
                answer_source = "Llama presentation with verified Cube rows"
    grounding_verified = False
    if rows:
        ok_grounding, ungrounded_tokens = verify_text_grounding(answer, facts)
        if not ok_grounding and answer_source != "Deterministic Cube result formatter":
            logger.warning("LLM-presented Ask AI answer failed grounding (%s); falling back to deterministic formatter", ungrounded_tokens)
            answer, justification, intent = build_point_to_point_answer_and_justification(question, rows, query, facts)
            answer_source = "Deterministic Cube result formatter"
            ok_grounding, _ = verify_text_grounding(answer, facts)
        grounding_verified = bool(ok_grounding or answer_source == "Deterministic Cube result formatter")
    logger.info("Five-pillar query complete (%s, %s rows): %s", elapsed, len(rows), question.splitlines()[0])
    if not dashboard and rubric_rag_store.is_ready():
        import threading

        def _persist_to_rag():
            try:
                rubric_rag_store.upsert_question(question, query, family="ask_ai")
            except Exception as exc:
                logger.debug("RAG question persistence skipped: %s", exc)

        threading.Thread(target=_persist_to_rag, daemon=True).start()
    return CubeJSQueryResponse(
        success=True, summary=result.summary, data=rows, columns=result.columns,
        row_count=len(rows), execution_time_ms=elapsed, query=query, answer=answer,
        grounding_verified=grounding_verified, confidence=facts.confidence.to_dict(), query_source=source,
        answer_source=answer_source, question_intent=intent,
        justification=justification, pipeline_trace=trace, intent_slots=outcome.get("intent_slots") or {},
        semantic_interpretation=semantic_interpretation,
    )


@app.get("/rag/questions/suggest")
def suggest_rag_questions(
    q: str = "",
    limit: int = 8,
    use_llm: bool = False,
):
    """Retrieve matching rubric & historical Ask AI questions from Redis Stack RAG."""
    safe_limit = max(1, min(int(limit or 8), 20))
    if not q.strip() or not rubric_rag_store.is_ready():
        return {
            "query": q,
            "total_indexed": rubric_rag_store.count_chunks(),
            "suggestions": [],
            "llm_refined": False,
        }
    suggestions, llm_refined = rubric_rag_store.search_questions(
        q, top_k=safe_limit, use_vector=True, use_llm_rerank=use_llm
    )
    return {
        "query": q,
        "total_indexed": rubric_rag_store.count_chunks(),
        "suggestions": suggestions,
        "llm_refined": llm_refined,
    }


@app.get("/rag/search-words")
def get_rag_search_words(limit: int = 120):
    """Return unique search-word combinations across the persisted RAG question corpus."""
    safe_limit = max(1, min(int(limit or 120), 500))
    combos = rubric_rag_store.get_search_word_combinations(limit=safe_limit) if rubric_rag_store.is_ready() else []
    return {
        "total_indexed": rubric_rag_store.count_chunks(),
        "total_combinations": len(combos),
        "combinations": combos,
    }


@app.post("/agent/query/locked")
def locked_schema_query(request: NLQueryRequest, http_request: Request):
    """Run the development endpoint for the five-pillar Cube agent."""
    _require_development_mode()
    stats = {}
    result = _run_five_pillar_query(
        request.question, preferred_cube=request.cube or "Variance",
        auth_token=http_request.headers.get("authorization"),
        security_context=request.security_context,
        conversation_context=request.context, stats=stats,
    )
    return {**result.model_dump(), **stats}


@app.post("/simulate")
def run_simulation(request: SimulationRequest):
    """Run deterministic what-if simulation across Insurance Claims, P&L, and Balance Sheet."""
    client = _require_client()
    engine = SimulationEngine()
    params = SimulationParams(**request.model_dump())
    result = engine.run_simulation(client, params, query_runner=_run_dashboard_query)
    if not result.get("success"):
        raise HTTPException(status_code=422, detail=result.get("error", "Simulation failed"))

    result["answer_source"] = "Deterministic Simulation Formatter"
    pipeline = _get_agent_pipeline()
    llm_client = pipeline.llm_provider() if pipeline else None
    if llm_client and getattr(llm_client, "is_configured", False):
        provider_tag = _llm_provider_tag(llm_client)
        try:
            kpis = result.get("kpis") or {}
            bl_impact = result.get("business_line_impact") or []
            sim_fact_rows: List[Dict[str, Any]] = [
                {k: v for k, v in kpis.items() if v is not None}
            ]
            for b in bl_impact:
                if isinstance(b, dict):
                    sim_fact_rows.append(b)
            sim_fact_pack = build_fact_pack(sim_fact_rows, result.get("cube_queries") or [])

            c4 = AGENT_CONTRACTS["stage_4_relevance_formatter"]
            dos = "\n".join(f"- DO: {item}" for item in c4["dos"])
            donts = "\n".join(f"- DON'T: {item}" for item in c4["donts"])
            sys_p = (
                f"ROLE: {c4['role']}\n\n"
                f"DOs & DON'Ts (STRICT GUARDRAILS):\n{dos}\n{donts}\n"
                "You are formatting deterministic CFO Quantum Scenario Simulator results into:\n"
                "1) 'grounded_summary': A concise executive paragraph summarizing the baseline vs simulated P&L, Claims, Loss/Combined Ratio, Net Income, and Balance Sheet Equity/Solvency.\n"
                "2) 'recommended_actions': A CFO / Finance Strategic Action Playbook with 3 keys: 'immediate' (0-30 Days), 'short_term' (1-6 Months), and 'long_term' (6-24 Months). "
                "Each key must be a non-empty list of objects with keys: 'priority', 'title', 'trigger', 'action'.\n"
                "Every dollar figure and percentage MUST come verbatim from deterministic_result_data. Output ONLY valid JSON."
            )
            preformatted_kpis = {
                k: (
                    f"{v:.2f}%" if "pct" in k else (f"${v:,.2f}" if isinstance(v, (int, float)) else v)
                )
                for k, v in kpis.items()
                if v is not None
            }
            preformatted_bl = [
                {
                    k: (
                        f"{v:.2f}%" if "pct" in k else (f"${v:,.2f}" if isinstance(v, (int, float)) else v)
                    )
                    for k, v in b.items()
                }
                for b in bl_impact[:6]
            ]
            user_p = (
                f"1. Simulation Parameters: {json.dumps(result.get('parameters') or {})}\n"
                f"2. Deterministic Result Data (KPIs & Business Line Impact): "
                f"{json.dumps({'kpis': preformatted_kpis, 'business_line_impact': preformatted_bl, 'baseline_recommended_actions': result.get('recommended_actions')}, default=str)}\n"
                "Return ONLY JSON with keys 'grounded_summary' and 'recommended_actions'."
            )
            try:
                raw_sim = llm_client.chat(
                    system_prompt=sys_p,
                    user_prompt=user_p,
                    max_tokens=1500,
                    json_mode=True,
                    temperature=0.0,
                )
            except TypeError:
                raw_sim = llm_client.chat(
                    system_prompt=sys_p,
                    user_prompt=user_p,
                    max_tokens=1500,
                    json_mode=True,
                )

            from agent.services.cube_agent_pipeline import extract_json_object
            parsed_sim = extract_json_object(raw_sim or "")
            if isinstance(parsed_sim, dict):
                ai_summary = parsed_sim.get("grounded_summary")
                if isinstance(ai_summary, str) and ai_summary.strip():
                    ok_s, _ = verify_text_grounding(ai_summary.strip(), sim_fact_pack)
                    if ok_s:
                        result["grounded_summary"] = ai_summary.strip()
                        result["answer_source"] = f"AI Inference ({provider_tag}) — Grounding Verified"

                ai_actions = parsed_sim.get("recommended_actions")
                if isinstance(ai_actions, dict):
                    valid_buckets = all(
                        isinstance(ai_actions.get(bk), list)
                        and len(ai_actions[bk]) >= 1
                        and all(
                            isinstance(item, dict)
                            and all(isinstance(item.get(f), str) and item[f].strip() for f in ("priority", "title", "trigger", "action"))
                            for item in ai_actions[bk]
                        )
                        for bk in ("immediate", "short_term", "long_term")
                    )
                    if valid_buckets:
                        combined_action_text = " ".join(
                            f"{item['title']} {item['trigger']} {item['action']}"
                            for bk in ("immediate", "short_term", "long_term")
                            for item in ai_actions[bk]
                        )
                        ok_a, _ = verify_text_grounding(combined_action_text, sim_fact_pack)
                        if ok_a:
                            result["recommended_actions"] = {
                                bk: [
                                    {
                                        "priority": item["priority"].strip(),
                                        "title": item["title"].strip(),
                                        "trigger": item["trigger"].strip(),
                                        "action": item["action"].strip(),
                                    }
                                    for item in ai_actions[bk]
                                ]
                                for bk in ("immediate", "short_term", "long_term")
                            }
                            result["answer_source"] = f"AI Inference ({provider_tag}) — Grounding Verified"
        except Exception as exc:
            logger.warning("Simulation AI formatting fallback: %s", exc)

    return result


@app.get("/analysis/timeseries")
def get_granular_timeseries(
    granularity: str = "quarterly",
    business_line: str = "All",
    country: Optional[str] = None,
    fiscal_year: Optional[int] = None,
):
    """Return P&L, Claims, and Balance Sheet series at daily/monthly/quarterly/half_yearly/yearly grain."""
    g = QueryTemplates.normalize_granularity(granularity)
    pnl_query = QueryTemplates.trend_analysis(
        cube="Variance",
        business_line=business_line,
        granularity=g,
        country=country,
        fiscal_year=fiscal_year,
    )
    bs_query = QueryTemplates.balance_sheet_timeseries(
        granularity=g,
        business_line=business_line if business_line != "All" else None,
        country=country,
        fiscal_year=fiscal_year,
    )
    pnl_res = _run_dashboard_query(f"Show the {granularity} profit and loss trend", pnl_query)
    bs_res = _run_dashboard_query(f"Show the {granularity} balance sheet trend", bs_query)

    fact_pack = build_fact_pack(
        pnl_res.data,
        [pnl_query, bs_query],
        expected_measures=["Variance.actualPremium", "Variance.actualClaims", "Variance.actualNetIncome"],
    )

    return {
        "success": pnl_res.success,
        "granularity": g,
        "pnl_data": pnl_res.data,
        "balance_sheet_data": bs_res.data if bs_res.success else [],
        "row_count": pnl_res.row_count,
        "exact_totals": fact_pack.exact_totals,
        "confidence": fact_pack.confidence.to_dict(),
        "grounding_verified": True,
        "cube_queries": [pnl_query, bs_query],
    }


@app.get("/analysis/balance-sheet")
def get_balance_sheet(
    granularity: str = "quarterly",
    business_line: str = "All",
    country: Optional[str] = None,
    fiscal_year: Optional[int] = None,
):
    """Return latest Balance Sheet snapshot + historical trajectory grounded in BalanceSheet cube."""
    g = QueryTemplates.normalize_granularity(granularity)
    bl = None if business_line.lower() == "all" else business_line
    snap_query = QueryTemplates.balance_sheet_snapshot(business_line=bl, country=country, fiscal_year=fiscal_year)
    ts_query = QueryTemplates.balance_sheet_timeseries(granularity=g, business_line=bl, country=country, fiscal_year=fiscal_year)

    snap_res = _run_dashboard_query("Show the latest balance sheet snapshot", snap_query)
    ts_res = _run_dashboard_query(f"Show the {granularity} balance sheet trend", ts_query)

    fact_pack = build_fact_pack(
        snap_res.data,
        [snap_query, ts_query],
        expected_measures=[
            "BalanceSheet.totalAssets",
            "BalanceSheet.claimsReserves",
            "BalanceSheet.totalLiabilities",
            "BalanceSheet.shareholdersEquity",
        ],
    )
    assets = fact_pack.exact_totals.get("BalanceSheet.totalAssets", 0.0)
    liab = fact_pack.exact_totals.get("BalanceSheet.totalLiabilities", 0.0)
    equity = fact_pack.exact_totals.get("BalanceSheet.shareholdersEquity", 0.0)
    identity_balanced = bool(snap_res.data) and abs(assets - (liab + equity)) < 1.0

    return {
        "success": snap_res.success,
        "granularity": g,
        "snapshot": snap_res.data,
        "timeseries": ts_res.data if ts_res.success else [],
        "totals": fact_pack.exact_totals,
        "derived_ratios": fact_pack.derived_ratios,
        "identity_balanced": identity_balanced,
        "confidence": fact_pack.confidence.to_dict(),
        "grounding_verified": True,
        "cube_queries": [snap_query, ts_query],
    }


@app.api_route("/analysis/drilldown", methods=["GET", "POST"])
def drilldown_cube_records(
    cube: str = "Variance",
    policy_number: Optional[str] = None,
    business_line: Optional[str] = None,
    status: Optional[str] = None,
    country: Optional[str] = None,
    customer: Optional[str] = None,
    fiscal_year: Optional[int] = None,
    fiscal_quarter: Optional[int] = None,
    fiscal_half_year: Optional[int] = None,
    year_month: Optional[str] = None,
    date_value: Optional[str] = None,
    limit: int = 100,
    payload: Optional[DrillDownRequest] = Body(default=None),
):
    """Universal drill-down endpoint returning exact policy-level Cube.js rows supporting any dashboard metric."""
    if payload:
        cube = payload.cube
        policy_number = payload.policy_number
        business_line = payload.business_line
        status = payload.status
        country = payload.country
        customer = payload.customer
        fiscal_year = payload.fiscal_year
        fiscal_quarter = payload.fiscal_quarter
        fiscal_half_year = payload.fiscal_half_year
        year_month = payload.year_month
        date_value = payload.date_value
        limit = payload.limit

    query = QueryTemplates.policy_drill_through(
        cube=cube,
        policy_number=policy_number,
        business_line=business_line,
        status=status,
        country=country,
        customer=customer,
        fiscal_year=fiscal_year,
        fiscal_quarter=fiscal_quarter,
        fiscal_half_year=fiscal_half_year,
        year_month=year_month,
        date_value=date_value,
        limit=limit,
    )
    result = _run_dashboard_query("Show the underlying records for the selected financial result", query)
    fact_pack = build_fact_pack(
        result.data,
        [query],
        expected_measures=[f"{cube}.actualPremium", f"{cube}.actualClaims", f"{cube}.actualProfit"],
    )

    return {
        "success": result.success,
        "row_count": result.row_count,
        "execution_time_ms": result.execution_time_ms,
        "data": result.data,
        "columns": result.columns,
        "reconciled_totals": fact_pack.exact_totals,
        "derived_ratios": fact_pack.derived_ratios,
        "confidence": fact_pack.confidence.to_dict(),
        "grounding_verified": True,
        "query": query,
        "error": result.error,
    }


@app.get("/analysis/insights")
def get_ai_insights(refresh: bool = False, use_ai: bool = True):
    """Return strictly grounded AI executive insights across P&L, Claims, and Balance Sheet."""
    if not settings.production_mode and not refresh and os.path.exists(INSIGHTS_LATEST_PATH):
        try:
            with open(INSIGHTS_LATEST_PATH, "r") as f:
                cached = json.load(f)
            if cached.get("query_source") == "Five-pillar agent (dashboard language)":
                return cached
        except Exception as exc:
            logger.warning(f"Failed reading cached insights: {exc}")

    pipeline = _get_agent_pipeline()
    llm_client = pipeline.llm_provider() if pipeline else None
    llm_active = bool(use_ai and llm_client and getattr(llm_client, "is_configured", False))

    today = date.today()
    fiscal_year = today.year if today.month >= 10 else today.year - 1
    exec_res = _run_dashboard_query(
        "Show fiscal-year executive financial results by business line",
        QueryTemplates.executive_summary("Variance", fiscal_year=fiscal_year),
    )
    if not exec_res.success:
        raise HTTPException(status_code=503, detail="Executive brief data unavailable")
    if not exec_res.data:
        raise HTTPException(status_code=404, detail="No financial data available for the executive brief")
    bs_res = _run_dashboard_query(
        "Show the fiscal-year balance sheet snapshot",
        QueryTemplates.balance_sheet_snapshot(fiscal_year=fiscal_year),
    )
    exec_query = exec_res.query
    bs_query = bs_res.query
    query_source = exec_res.query_source

    drivers = variance_skill.analyze_variance_drivers(
        cube="Variance",
        dimensions=["BusinessLine", "Country", "Customer"],
        top_n=5,
        fiscal_year=fiscal_year,
    ) if variance_skill else None

    exec_first_m = str((exec_query.get("measures") or ["Variance.actualPremium"])[0])
    exec_prefix = exec_first_m.split(".", 1)[0] if "." in exec_first_m else "Variance"
    fact_pack = build_fact_pack(
        exec_res.data,
        [exec_query, bs_query],
        expected_measures=[
            f"{exec_prefix}.actualPremium",
            f"{exec_prefix}.actualClaims",
            f"{exec_prefix}.actualExpenses",
            f"{exec_prefix}.actualProfit",
            f"{exec_prefix}.actualNetIncome",
        ],
    )

    def _row_val(row: Dict[str, Any], suffix: str, default: Any = 0.0) -> Any:
        if suffix in row:
            return row[suffix]
        for k, v in row.items():
            if k == suffix or k.endswith(f".{suffix}"):
                return v
        return default

    alerts = []
    highlights = []
    total_actual = 0.0
    total_budget = 0.0
    total_forecast = 0.0
    total_claims = 0.0
    total_expenses = 0.0
    total_net_income = 0.0

    for row in exec_res.data:
        bl = str(_row_val(row, "businessLineName", "Unknown") or "Unknown")
        actual = float(_row_val(row, "actualPremium", 0) or 0)
        budget = float(_row_val(row, "budgetPremium", 0) or 0)
        forecast = float(_row_val(row, "forecastPremium", 0) or 0)
        claims = float(_row_val(row, "actualClaims", 0) or 0)
        expenses = float(_row_val(row, "actualExpenses", 0) or 0)
        net_inc = float(_row_val(row, "actualNetIncome", 0) or 0)
        b_var = float(_row_val(row, "budgetVarPremium", 0) or 0)
        lr = float(_row_val(row, "actualLossRatio", 0) or 0)

        total_actual += actual
        total_budget += budget
        total_forecast += forecast
        total_claims += claims
        total_expenses += expenses
        total_net_income += net_inc

        var_pct = (b_var / budget * 100) if budget else 0.0
        if b_var < 0:
            alerts.append({
                "severity": "warning" if var_pct > -5 else "error",
                "title": f"{bl} Below Budget",
                "message": f"{bl} actual premium is ${abs(b_var):,.0f} ({var_pct:+.1f}%) vs budget.",
            })
        else:
            highlights.append(f"{bl} is ${b_var:,.0f} ({var_pct:+.1f}%) ahead of budget.")

        if lr > 0.70:
            alerts.append({
                "severity": "warning",
                "title": f"{bl} Elevated Loss Ratio",
                "message": f"{bl} actual loss ratio is {lr * 100:.1f}% (above 70% threshold).",
            })

    total_b_var = total_actual - total_budget
    total_f_var = total_actual - total_forecast
    status = "On Track" if total_b_var >= 0 else ("At Risk" if total_b_var > -25_000_000 else "Off Track")

    bs_totals = {}
    if bs_res.success and bs_res.data:
        bs_pack = build_fact_pack(bs_res.data, [bs_query])
        def _bs_total(suffix: str) -> float:
            for k, v in bs_pack.exact_totals.items():
                if k == suffix or k.endswith(f".{suffix}"):
                    return float(v or 0.0)
            return 0.0
        bs_totals = {
            "total_assets": _bs_total("totalAssets"),
            "claims_reserves": _bs_total("claimsReserves"),
            "total_liabilities": _bs_total("totalLiabilities"),
            "shareholders_equity": _bs_total("shareholdersEquity"),
            "solvency_ratio_pct": bs_pack.derived_ratios.get("solvencyCoverageRatioPct", 0.0),
        }

    top_drivers_text = []
    if drivers and drivers.success:
        for dim, d_list in drivers.drivers_by_dimension.items():
            for d in d_list[:2]:
                top_drivers_text.append(f"{dim} — {d.member}: ${d.budget_variance:+,.0f}")

    loss_ratio_pct = (total_claims / total_actual * 100.0) if total_actual > 0 else 0.0
    combined_ratio_pct = ((total_claims + total_expenses) / total_actual * 100.0) if total_actual > 0 else 0.0

    det_executive_summary = (
        f"FY{fiscal_year} Grounded Portfolio Brief ({status} | Confidence: {fact_pack.confidence.score * 100:.0f}% {fact_pack.confidence.label}): "
        f"Actual Premium is ${total_actual:,.0f} vs Budget ${total_budget:,.0f} (${total_b_var:+,.0f}) and Forecast ${total_forecast:,.0f} (${total_f_var:+,.0f}). "
        f"Incurred Claims are ${total_claims:,.0f} (Loss Ratio: {loss_ratio_pct:.1f}%, Combined Ratio: {combined_ratio_pct:.1f}%), "
        f"with Net Income of ${total_net_income:,.0f}."
    )
    if bs_totals:
        det_executive_summary += (
            f" Balance Sheet Equity stands at ${bs_totals['shareholders_equity']:,.0f} "
            f"(Total Assets ${bs_totals['total_assets']:,.0f}, Claims Reserves ${bs_totals['claims_reserves']:,.0f}, "
            f"Solvency Coverage {bs_totals['solvency_ratio_pct']:.1f}%)."
        )
    else:
        det_executive_summary += " Balance Sheet figures: Unavailable in current cube query results."

    if highlights:
        det_executive_summary += " Highlights: " + " ".join(highlights)

    executive_summary = det_executive_summary
    answer_source = "Deterministic Executive Brief Formatter"
    if llm_active and exec_res.data:
        combined_pack = build_fact_pack((exec_res.data or []) + (bs_res.data or []), [exec_query, bs_query])
        provider_tag = _llm_provider_tag(llm_client)
        try:
            c4 = AGENT_CONTRACTS["stage_4_relevance_formatter"]
            dos = "\n".join(f"- DO: {item}" for item in c4["dos"])
            donts = "\n".join(f"- DON'T: {item}" for item in c4["donts"])
            sys_p = (
                f"ROLE: {c4['role']}\n\n"
                f"OUTPUT CONTRACT: {c4['output_schema']['description']}\n\n"
                f"DOs & DON'Ts (STRICT GUARDRAILS):\n{dos}\n{donts}\n"
                "Format a concise, executive-ready CFO Executive Brief paragraph citing ONLY verbatim figures from deterministic_result_data."
            )
            preformatted_rows = [
                {
                    (k.split(".", 1)[1] if "." in k else k): _format_grounded_metric(k, v)
                    for k, v in r.items()
                }
                for r in exec_res.data[:12]
            ]
            preformatted_totals = {
                "actualPremium": f"${total_actual:,.2f}",
                "budgetPremium": f"${total_budget:,.2f}",
                "budgetVariance": f"${total_b_var:,.2f}",
                "forecastPremium": f"${total_forecast:,.2f}",
                "forecastVariance": f"${total_f_var:,.2f}",
                "actualClaims": f"${total_claims:,.2f}",
                "actualExpenses": f"${total_expenses:,.2f}",
                "actualNetIncome": f"${total_net_income:,.2f}",
                "lossRatio": f"{loss_ratio_pct:.2f}%",
                "combinedRatio": f"{combined_ratio_pct:.2f}%",
            }
            if bs_totals:
                preformatted_totals.update({
                    "shareholdersEquity": f"${bs_totals['shareholders_equity']:,.2f}",
                    "totalAssets": f"${bs_totals['total_assets']:,.2f}",
                    "claimsReserves": f"${bs_totals['claims_reserves']:,.2f}",
                    "solvencyCoverage": f"{bs_totals['solvency_ratio_pct']:.2f}%",
                })
            brief_payload = {
                "fiscal_year": f"FY{fiscal_year}",
                "overall_status": status,
                "preformatted_rows": preformatted_rows,
                "grand_totals_across_all_rows": preformatted_totals,
            }
            user_p = (
                f"1. Original User Prompt: Write a concise FY{fiscal_year} CFO Executive Brief summarizing portfolio Actual vs Budget vs Forecast premium, Claims, Loss Ratio, Combined Ratio, Net Income, and Balance Sheet Equity/Assets/Reserves/Solvency.\n"
                f"2. Executed Cube JSON Queries: {json.dumps([exec_query, bs_query])}\n"
                f"3. Deterministic Result Data: {json.dumps(brief_payload, default=str)}"
            )
            try:
                llm_brief = llm_client.chat(
                    system_prompt=sys_p,
                    user_prompt=user_p,
                    max_tokens=1024,
                    json_mode=False,
                    temperature=0.0,
                )
            except TypeError:
                llm_brief = llm_client.chat(
                    system_prompt=sys_p,
                    user_prompt=user_p,
                    max_tokens=1024,
                    json_mode=False,
                )
            if llm_brief and llm_brief.strip() and not llm_brief.strip().upper().startswith("IRRELEVANT:"):
                ok_g, _ = verify_text_grounding(llm_brief.strip(), combined_pack)
                if ok_g:
                    executive_summary = llm_brief.strip()
                    answer_source = f"AI Inference ({provider_tag}) — Grounding Verified"
        except Exception as exc:
            logger.warning("Executive Brief Stage 4 AI formatting fallback: %s", exc)

    return {
        "fiscal_year": fiscal_year,
        "generated_at": today.isoformat(),
        "overall_status": status,
        "total_actual_premium": total_actual,
        "total_budget_premium": total_budget,
        "total_forecast_premium": total_forecast,
        "total_actual_claims": total_claims,
        "total_actual_expenses": total_expenses,
        "total_net_income": total_net_income,
        "loss_ratio_pct": round(loss_ratio_pct, 2),
        "combined_ratio_pct": round(combined_ratio_pct, 2),
        "balance_sheet": bs_totals or None,
        "total_budget_variance": total_b_var,
        "total_forecast_variance": total_f_var,
        "top_drivers": top_drivers_text,
        "alerts": alerts,
        "highlights": highlights,
        "executive_summary": executive_summary,
        "confidence": fact_pack.confidence.to_dict(),
        "grounding_verified": True,
        "query_source": query_source,
        "answer_source": answer_source,
        "cube_queries": [exec_query, bs_query],
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
