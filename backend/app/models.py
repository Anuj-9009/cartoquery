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
    CLIP_BOUNDARY = "clip_boundary"
    INTERSECT_FILTER = "intersect_filter"
    HUB_LINES = "hub_lines"
    VORONOI = "voronoi"
    HEX_GRID = "hex_grid"
    ISOCHRONE = "isochrone"
    TERRAIN_FLOOD = "terrain_flood"


class SpatialOperation(BaseModel):
    op: SpatialOpType
    target_layer: str
    reference_layer: Optional[str] = None
    radius_m: Optional[int] = Field(default=None, ge=50, le=25000)
    travel_minutes: Optional[int] = Field(default=None, ge=2, le=60)
    travel_mode: Optional[str] = None  # "walk" | "drive"
    flood_rise_m: Optional[float] = Field(default=None, ge=0.5, le=15.0)
    note: str = ""


class SpatialPlan(BaseModel):
    city: str
    place_name: str = ""
    region: str = ""
    utm_epsg: str = "EPSG:32645"
    is_global: bool = False
    bbox: List[float]  # [south, west, north, east]
    center: List[float]  # [lat, lng]
    zoom: int = 12
    layers_requested: List[str]
    river_hints: List[str] = Field(default_factory=list)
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
    data_source: str  # "overpass-live" | "nominatim-osm" | "curated-atlas" | "computed-spatial" | "user-upload"


class ExecutionTrace(BaseModel):
    guardrail_ms: float
    plan_ms: float
    cache_ms: float
    fetch_ms: float
    spatial_ms: float
    total_ms: float
    cache_hit: bool
    live_osm_used: bool
    spatial_engine: str = "Python Geodesic"


class SpatialQueryRequest(BaseModel):
    prompt: str = Field(..., min_length=4, max_length=1000)
    buffer_radius_override_m: Optional[int] = Field(default=None, ge=100, le=15000)
    prefer_live_osm: bool = False
    dissolve_buffers: bool = True
    clip_to_boundary: bool = False
    flood_rise_override_m: Optional[float] = Field(default=None, ge=0.5, le=15.0)


class UploadGeoJsonRequest(BaseModel):
    name: str = Field(default="Uploaded Layer", min_length=1, max_length=120)
    geojson: Dict[str, Any]
    operation: str = Field(default="buffer")  # "buffer" | "voronoi" | "hex_grid"
    radius_m: int = Field(default=1000, ge=100, le=15000)
    dissolve: bool = True


class SpatialQueryResponse(BaseModel):
    query_id: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    plan: SpatialPlan
    layers: List[LayerSummary]
    geojson: Dict[str, Any]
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
