from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SpatialOpType(str, Enum):
    FETCH_LAYER = "fetch_layer"
    BUFFER = "buffer"
    PROXIMITY_FILTER = "proximity_filter"
    COVERAGE_GAPS = "coverage_gaps"
    DENSITY_GRID = "density_grid"


class SpatialOperation(BaseModel):
    op: SpatialOpType
    target_layer: str
    reference_layer: Optional[str] = None
    radius_m: Optional[int] = Field(default=None, ge=50, le=25000)
    note: str = ""


class SpatialPlan(BaseModel):
    city: str
    bbox: List[float]  # [south, west, north, east]
    center: List[float]  # [lat, lng]
    zoom: int = 12
    layers_requested: List[str]
    operations: List[SpatialOperation]
    cartographic_title: str
    cartographic_subtitle: str
    provider_used: str = "deterministic-planner"
    prompt_injection_detected: bool = False
    injection_signals: List[str] = Field(default_factory=list)


class LayerSummary(BaseModel):
    id: str
    label: str
    geometry_type: str
    feature_count: int
    color: str
    data_source: str  # "overpass-live" | "curated-atlas" | "computed-spatial"


class ExecutionTrace(BaseModel):
    guardrail_ms: float
    plan_ms: float
    cache_ms: float
    fetch_ms: float
    spatial_ms: float
    total_ms: float
    cache_hit: bool
    live_osm_used: bool


class SpatialQueryRequest(BaseModel):
    prompt: str = Field(..., min_length=4, max_length=1000)
    buffer_radius_override_m: Optional[int] = Field(default=None, ge=100, le=15000)
    prefer_live_osm: bool = False


class SpatialQueryResponse(BaseModel):
    query_id: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    plan: SpatialPlan
    layers: List[LayerSummary]
    geojson: Dict[str, Any]  # FeatureCollection with layer_id on every feature
    analytics: Dict[str, Any]
    trace: ExecutionTrace


class SystemMetrics(BaseModel):
    total_queries: int
    cache_hits: int
    cache_misses: int
    cache_hit_rate: float
    rate_limited_requests: int
    injections_blocked: int
    avg_total_ms: float
    p95_total_ms: float
    supported_cities: List[str]
    supported_layers: List[str]
