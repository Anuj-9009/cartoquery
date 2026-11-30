import L from "leaflet";
import { useEffect, useMemo, useRef, useState } from "react";
import { exportPlatePng } from "./posterExport";
import { EvalSummary, GeoFeature, PresetQuery, SpatialQueryResponse } from "./types";

const DEFAULT_PROMPT =
  "Map flood-risk corridors with a 1.5 km buffer around rivers in Bhubaneswar and evaluate nearby hospitals and emergency shelters";

export function App() {
  const mapRef = useRef<L.Map | null>(null);
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const [presets, setPresets] = useState<PresetQuery[]>([]);
  const [prompt, setPrompt] = useState<string>(DEFAULT_PROMPT);
  const [activePresetId, setActivePresetId] = useState<string>("bbsr-flood");
  const [radiusM, setRadiusM] = useState<number>(1500);
  const [preferLiveOsm, setPreferLiveOsm] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [data, setData] = useState<SpatialQueryResponse | null>(null);
  const [hiddenLayers, setHiddenLayers] = useState<Record<string, boolean>>({});
  const [selectedFeature, setSelectedFeature] = useState<GeoFeature | null>(null);
  const [cursorCoords, setCursorCoords] = useState<{ lat: number; lng: number }>({
    lat: 20.2961,
    lng: 85.8245,
  });

  const [railTab, setRailTab] = useState<"trace" | "eval">("trace");
  const [evalSummary, setEvalSummary] = useState<EvalSummary | null>(null);
  const [evalLoading, setEvalLoading] = useState<boolean>(false);

  const [showTable, setShowTable] = useState<boolean>(false);
  const [sortAsc, setSortAsc] = useState<boolean>(true);

  async function runQuery(queryText: string, radiusOverride?: number, liveOsmFlag?: boolean) {
    setLoading(true);
    setErrorMsg(null);
    try {
      const resp = await fetch("/api/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: queryText,
          buffer_radius_override_m: radiusOverride ?? null,
          prefer_live_osm: liveOsmFlag ?? preferLiveOsm,
        }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}));
        throw new Error(body.detail || `HTTP ${resp.status}`);
      }
      const payload: SpatialQueryResponse = await resp.json();
      setData(payload);
      if (payload.analytics.buffer_radius_m) {
        setRadiusM(payload.analytics.buffer_radius_m);
      }
      setHiddenLayers({});
      setSelectedFeature(null);
    } catch (err: any) {
      setErrorMsg(err?.message || "Spatial query failed");
    } finally {
      setLoading(false);
    }
  }

  async function runEvalSuite() {
    setEvalLoading(true);
    try {
      const resp = await fetch("/api/eval", { method: "POST" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const res: EvalSummary = await resp.json();
      setEvalSummary(res);
    } catch (err: any) {
      setErrorMsg(err?.message || "Eval run failed");
    } finally {
      setEvalLoading(false);
    }
  }

  // Initialize Leaflet map once
  useEffect(() => {
    if (!mapElRef.current || mapRef.current) return;
    const map = L.map(mapElRef.current, {
      center: [20.2961, 85.8245],
      zoom: 12,
      zoomControl: false,
    });
    L.control.zoom({ position: "topright" }).addTo(map);
    L.control.scale({ position: "bottomleft", metric: true, imperial: false }).addTo(map);

    L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
      attribution: "&copy; OpenStreetMap &copy; CARTO",
      maxZoom: 19,
    }).addTo(map);

    map.on("mousemove", (ev: L.LeafletMouseEvent) => {
      setCursorCoords({ lat: ev.latlng.lat, lng: ev.latlng.lng });
    });

    layerGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Initial presets + query load
  useEffect(() => {
    fetch("/api/presets")
      .then((r) => r.json())
      .then((d) => setPresets(d.presets || []))
      .catch(() => {});
    runQuery(DEFAULT_PROMPT, 1500, false);
  }, []);

  // Re-render GeoJSON features onto Leaflet when data or visibility changes
  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group || !data) return;

    group.clearLayers();
    const visibleFeatures = (data.geojson.features || []).filter(
      (f) => !hiddenLayers[f.properties.layer_id]
    );

    const geoLayer = L.geoJSON(
      { type: "FeatureCollection", features: visibleFeatures } as any,
      {
        style: (feature: any) => {
          const props = feature?.properties || {};
          const color = props.color || "#1E5B88";
          if (feature?.geometry?.type === "Polygon") {
            const isGrid = props.layer_id === "density_grid";
            return {
              color,
              weight: isGrid ? 1 : 1.5,
              dashArray: isGrid ? undefined : "5 4",
              fillColor: color,
              fillOpacity: isGrid ? Math.min(0.45, 0.14 + (props.density_score || 0.3) * 0.3) : 0.14,
            };
          }
          return {
            color,
            weight: 3.5,
            opacity: 0.9,
          };
        },
        pointToLayer: (feature: any, latlng) => {
          const props = feature?.properties || {};
          const isInside = props.within_radius === true;
          return L.circleMarker(latlng, {
            radius: isInside ? 7.5 : 6,
            fillColor: props.color || "#B83A2D",
            color: isInside ? "#141413" : "#F6F4EF",
            weight: isInside ? 2.2 : 1.6,
            fillOpacity: 0.95,
          });
        },
        onEachFeature: (feature: any, layer) => {
          const props = feature?.properties || {};
          layer.bindTooltip(
            `${props.name || "Feature"}${
              props.distance_m !== undefined ? ` (${props.distance_m}m to ref)` : ""
            }`,
            { direction: "top", opacity: 0.92 }
          );
          layer.on("click", () => {
            setSelectedFeature(feature as GeoFeature);
          });
        },
      }
    );

    geoLayer.addTo(group);

    const [s, w, n, e] = data.plan.bbox;
    map.fitBounds(
      [
        [s, w],
        [n, e],
      ],
      { padding: [32, 32], animate: true }
    );
  }, [data, hiddenLayers]);

  const pointFeatures = useMemo(() => {
    if (!data) return [];
    const pts = data.geojson.features.filter((f) => f.geometry.type === "Point");
    return [...pts].sort((a, b) => {
      const da = a.properties.distance_m ?? 999999;
      const db = b.properties.distance_m ?? 999999;
      return sortAsc ? da - db : db - da;
    });
  }, [data, sortAsc]);

  function handleExportGeoJson() {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data.geojson, null, 2)], {
      type: "application/geo+json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `cartoquery_${data.plan.city}.geojson`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="studio-shell">
      <header className="masthead">
        <div className="brand-group">
          <span className="wordmark">CARTOQUERY</span>
          <span className="plate-badge">
            WGS84 / EPSG:4326 | {data ? data.analytics.city.toUpperCase() : "LOADING"}
          </span>
        </div>

        <div className="masthead-right">
          <div className="coord-readout">
            LAT {cursorCoords.lat.toFixed(4)} | LNG {cursorCoords.lng.toFixed(4)}
          </div>
          <button
            className="btn"
            onClick={() => setShowTable((prev) => !prev)}
            disabled={!data}
          >
            {showTable ? "Hide Table" : `Attributes (${pointFeatures.length})`}
          </button>
          <button className="btn" onClick={handleExportGeoJson} disabled={!data}>
            Export GeoJSON
          </button>
          <button
            className="btn btn-primary"
            onClick={() => data && exportPlatePng(data)}
            disabled={!data}
          >
            Export Plate PNG
          </button>
        </div>
      </header>

      <div className="workspace">
        <aside className="drafting-rail">
          <div className="rail-section">
            <div className="section-label">
              <span>Natural-Language Spatial Query</span>
              <span>{data?.plan.provider_used || "planner"}</span>
            </div>
            <textarea
              className="query-box"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Ask a spatial query across rivers, hospitals, transit, shelters, EV hubs, or parks..."
            />
            <div className="query-controls">
              <label className="osm-toggle">
                <input
                  type="checkbox"
                  checked={preferLiveOsm}
                  onChange={(e) => setPreferLiveOsm(e.target.checked)}
                />
                Live OSM Overpass
              </label>
              <button
                className="btn btn-primary"
                disabled={loading || prompt.trim().length < 4}
                onClick={() => runQuery(prompt)}
              >
                {loading ? "Computing..." : "Execute Query"}
              </button>
            </div>
          </div>

          {data?.plan.prompt_injection_detected && (
            <div className="guardrail-banner">
              <strong>SECURITY GUARDRAIL TRIGGERED</strong>
              Malicious prompt/SQL syntax neutralized before LLM routing:{" "}
              {data.plan.injection_signals.join(", ")}. Fallback deterministic geometry executed safely.
            </div>
          )}

          {errorMsg && (
            <div className="guardrail-banner">
              <strong>REQUEST ERROR</strong>
              {errorMsg}
            </div>
          )}

          <div className="rail-section">
            <div className="section-label">
              <span>Preset Plates</span>
              <span>4 Cities</span>
            </div>
            <div className="preset-list">
              {presets.map((p) => (
                <button
                  key={p.id}
                  className={`preset-chip ${activePresetId === p.id ? "active" : ""} ${
                    p.id === "sec-injection" ? "security" : ""
                  }`}
                  onClick={() => {
                    setActivePresetId(p.id);
                    setPrompt(p.prompt);
                    runQuery(p.prompt);
                  }}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          <div className="rail-section">
            <div className="section-label">
              <span>Geodesic Buffer Radius</span>
              <span>LIVE RECOMPUTE</span>
            </div>
            <div className="radius-row">
              <input
                type="range"
                min={250}
                max={5000}
                step={250}
                value={radiusM}
                onChange={(e) => setRadiusM(Number(e.target.value))}
                onMouseUp={() => runQuery(prompt, radiusM)}
                onTouchEnd={() => runQuery(prompt, radiusM)}
                className="radius-slider"
              />
              <span className="radius-val">{radiusM} m</span>
            </div>
          </div>

          {data && (
            <div className="rail-section">
              <div className="section-label">
                <span>Layer Stack</span>
                <span>{data.layers.length} Layers</span>
              </div>
              <div className="layer-list">
                {data.layers.map((layer) => {
                  const isHidden = !!hiddenLayers[layer.id];
                  return (
                    <label key={layer.id} className="layer-row">
                      <span className="layer-left">
                        <input
                          type="checkbox"
                          checked={!isHidden}
                          onChange={() =>
                            setHiddenLayers((prev) => ({
                              ...prev,
                              [layer.id]: !prev[layer.id],
                            }))
                          }
                        />
                        {layer.geometry_type === "LineString" ? (
                          <span
                            className="swatch-line"
                            style={{ backgroundColor: layer.color }}
                          />
                        ) : layer.geometry_type === "Polygon" ? (
                          <span
                            className="swatch-poly"
                            style={{
                              borderColor: layer.color,
                              backgroundColor: `${layer.color}33`,
                            }}
                          />
                        ) : (
                          <span
                            className="swatch-point"
                            style={{ backgroundColor: layer.color }}
                          />
                        )}
                        <span>{layer.label}</span>
                      </span>
                      <span className="layer-meta">{layer.feature_count}</span>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          {data && (
            <div className="rail-section">
              <div className="section-label">
                <span>Spatial Analytics</span>
                <span>{data.analytics.total_features} Features</span>
              </div>
              <div className="metrics-grid">
                <div className="metric-box">
                  <div className="metric-k">BUFFER AREA</div>
                  <div className="metric-v">{data.analytics.buffer_area_sq_km} sq km</div>
                </div>
                <div className="metric-box">
                  <div className="metric-k">PIPELINE LATENCY</div>
                  <div className="metric-v">
                    {data.trace.total_ms} ms
                  </div>
                </div>
                {data.analytics.proximity && (
                  <>
                    <div className="metric-box">
                      <div className="metric-k">WITHIN BUFFER</div>
                      <div className="metric-v">
                        {data.analytics.proximity.within_radius_count}/
                        {data.analytics.proximity.evaluated_features} (
                        {data.analytics.proximity.coverage_pct}%)
                      </div>
                    </div>
                    <div className="metric-box">
                      <div className="metric-k">MEAN DIST TO REF</div>
                      <div className="metric-v">
                        {data.analytics.proximity.mean_distance_m} m
                      </div>
                    </div>
                  </>
                )}
              </div>
            </div>
          )}

          <div className="rail-section">
            <div className="tab-row">
              <button
                className={`tab-btn ${railTab === "trace" ? "active" : ""}`}
                onClick={() => setRailTab("trace")}
              >
                Pipeline Trace
              </button>
              <button
                className={`tab-btn ${railTab === "eval" ? "active" : ""}`}
                onClick={() => setRailTab("eval")}
              >
                AI Eval Harness
              </button>
            </div>

            {railTab === "trace" && data && (
              <table className="trace-table">
                <tbody>
                  <tr>
                    <td>Cache Status</td>
                    <td>{data.trace.cache_hit ? "HIT" : "MISS"}</td>
                  </tr>
                  <tr>
                    <td>Guardrail & Plan</td>
                    <td>{(data.trace.guardrail_ms + data.trace.plan_ms).toFixed(2)} ms</td>
                  </tr>
                  <tr>
                    <td>Layer Fetch ({data.trace.live_osm_used ? "OSM" : "Atlas"})</td>
                    <td>{data.trace.fetch_ms} ms</td>
                  </tr>
                  <tr>
                    <td>Geodesic Spatial Ops</td>
                    <td>{data.trace.spatial_ms} ms</td>
                  </tr>
                  <tr>
                    <td>Total End-to-End</td>
                    <td>{data.trace.total_ms} ms</td>
                  </tr>
                </tbody>
              </table>
            )}

            {railTab === "eval" && (
              <div>
                <button
                  className="btn btn-primary"
                  style={{ width: "100%" }}
                  disabled={evalLoading}
                  onClick={runEvalSuite}
                >
                  {evalLoading ? "Running 12-Case Suite..." : "Run 12-Case Golden Eval"}
                </button>
                {evalSummary && (
                  <>
                    <div className="metrics-grid" style={{ marginTop: 8 }}>
                      <div className="metric-box">
                        <div className="metric-k">PLAN ACCURACY</div>
                        <div className="metric-v">
                          {evalSummary.passed}/{evalSummary.total_cases} ({evalSummary.plan_accuracy_pct}%)
                        </div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-k">INJECTION BLOCK</div>
                        <div className="metric-v">{evalSummary.injection_detection_pct}%</div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-k">MEAN COLD</div>
                        <div className="metric-v">{evalSummary.mean_cold_ms} ms</div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-k">CACHE SPEEDUP</div>
                        <div className="metric-v">{evalSummary.cache_speedup_x}x</div>
                      </div>
                    </div>
                    <div className="eval-case-list">
                      {evalSummary.cases.map((c) => (
                        <div key={c.id} className="eval-case-row">
                          <span>
                            #{c.id} {c.prompt.slice(0, 38)}...
                          </span>
                          <span>
                            {c.passed ? "PASS" : "FAIL"} ({c.cold_ms}ms)
                          </span>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
            )}
          </div>
        </aside>

        <main className="map-stage">
          <div ref={mapElRef} className="map-container" />

          {data && (
            <div className="plate-title-card">
              <h1>{data.plan.cartographic_title}</h1>
              <p>{data.plan.cartographic_subtitle}</p>
            </div>
          )}

          {selectedFeature && (
            <div className="inspector-card">
              <div className="inspector-head">
                <div className="inspector-title">
                  {selectedFeature.properties.name || "Feature Inspector"}
                </div>
                <button className="btn" onClick={() => setSelectedFeature(null)}>
                  Close
                </button>
              </div>
              <table className="kv-table">
                <tbody>
                  {Object.entries(selectedFeature.properties)
                    .filter(([k]) => !["id", "color", "layer_id"].includes(k))
                    .map(([k, v]) => (
                      <tr key={k}>
                        <td>{k}</td>
                        <td>{String(v)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}

          {showTable && data && (
            <div className="attr-drawer">
              <div className="attr-head">
                <span>FEATURE ATTRIBUTE TABLE ({pointFeatures.length} RECORDS)</span>
                <button className="btn" onClick={() => setShowTable(false)}>
                  Close Table
                </button>
              </div>
              <div className="attr-scroll">
                <table className="attr-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Layer</th>
                      <th>Source</th>
                      <th>Nearest Ref</th>
                      <th onClick={() => setSortAsc((p) => !p)}>
                        Dist (m) {sortAsc ? "[ASC]" : "[DESC]"}
                      </th>
                      <th>Zone Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pointFeatures.map((f, idx) => (
                      <tr
                        key={f.properties.id || idx}
                        onClick={() => {
                          setSelectedFeature(f);
                          const [lon, lat] = f.geometry.coordinates;
                          mapRef.current?.setView([lat, lon], 14, { animate: true });
                        }}
                      >
                        <td>{f.properties.name}</td>
                        <td>{f.properties.layer_label}</td>
                        <td>{f.properties.source}</td>
                        <td>{f.properties.nearest_ref || "N/A"}</td>
                        <td>
                          {f.properties.distance_m !== undefined
                            ? f.properties.distance_m
                            : "N/A"}
                        </td>
                        <td>{f.properties.risk_or_coverage || "N/A"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
