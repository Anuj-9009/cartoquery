export interface SpatialOperation {
  op: string;
  target_layer: string;
  reference_layer?: string | null;
  radius_m?: number | null;
  note: string;
}

export interface SpatialPlan {
  city: string;
  place_name?: string;
  region?: string;
  utm_epsg?: string;
  is_global?: boolean;
  bbox: [number, number, number, number];
  center: [number, number];
  zoom: number;
  layers_requested: string[];
  operations: SpatialOperation[];
  cartographic_title: string;
  cartographic_subtitle: string;
  provider_used: string;
  prompt_injection_detected: boolean;
  injection_signals: string[];
}

export interface LayerSummary {
  id: string;
  label: string;
  geometry_type: string;
  feature_count: number;
  color: string;
  data_source: string;
}

export interface ExecutionTrace {
  guardrail_ms: number;
  plan_ms: number;
  cache_ms: number;
  fetch_ms: number;
  spatial_ms: number;
  total_ms: number;
  cache_hit: boolean;
  live_osm_used: boolean;
  spatial_engine?: string;
}

export interface GeoFeature {
  type: "Feature";
  geometry: {
    type: "Point" | "LineString" | "MultiLineString" | "Polygon" | "MultiPolygon";
    coordinates: any;
  };
  properties: Record<string, any>;
}

export interface ProximityAnalytics {
  target_layer: string;
  reference_layer: string;
  radius_m: number;
  evaluated_features: number;
  within_radius_count: number;
  outside_radius_count: number;
  coverage_pct: number;
  mean_distance_m: number;
  min_distance_m: number;
  max_distance_m: number;
}

export interface SpatialQueryResponse {
  query_id: string;
  created_at: string;
  plan: SpatialPlan;
  layers: LayerSummary[];
  geojson: {
    type: "FeatureCollection";
    features: GeoFeature[];
  };
  analytics: {
    city: string;
    region: string;
    utm_epsg?: string;
    operations_executed: number;
    proximity: ProximityAnalytics | null;
    terrain_flood?: {
      flooded_area_sq_km: number;
      flood_rise_m: number;
      dem_min_m: number;
      dem_max_m: number;
      facilities_at_risk: number;
      facilities_evaluated: number;
    } | null;
    buffer_radius_m: number | null;
    buffer_area_sq_km: number;
    total_features: number;
  };
  trace: ExecutionTrace;
}

export interface PresetQuery {
  id: string;
  label: string;
  city: string;
  prompt: string;
}

export interface EvalCaseResult {
  id: number;
  prompt: string;
  passed: boolean;
  cold_ms: number;
  warm_ms: number;
  injection_case: boolean;
}

export interface EvalSummary {
  total_cases: number;
  passed: number;
  plan_accuracy_pct: number;
  schema_validity_pct: number;
  injection_detection_pct: number;
  mean_cold_ms: number;
  mean_warm_ms: number;
  cache_speedup_x: number;
  cases: EvalCaseResult[];
}

export interface SystemMetrics {
  total_queries: number;
  cache_hits: number;
  cache_misses: number;
  cache_hit_rate: number;
  rate_limited_requests: number;
  injections_blocked: number;
  avg_total_ms: number;
  p95_total_ms: number;
  supported_cities: string[];
  supported_layers: string[];
}
