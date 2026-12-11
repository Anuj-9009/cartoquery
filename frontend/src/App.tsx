import L from "leaflet";
import { useEffect, useMemo, useRef, useState } from "react";
import { exportPlatePng, PlateExportOptions, renderPlateDataUrl } from "./posterExport";
import { EvalSummary, GeoFeature, PresetQuery, SpatialQueryResponse, SystemMetrics } from "./types";

const DEFAULT_PROMPT =
  "Map flood-risk corridors with a 1.5 km buffer around rivers in Bhubaneswar and evaluate nearby hospitals and emergency shelters";

function haversineMeters(a: [number, number], b: [number, number]): number {
  const R = 6371000;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const dLat = toRad(b[0] - a[0]);
  const dLon = toRad(b[1] - a[1]);
  const s =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(a[0])) * Math.cos(toRad(b[0])) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(s), Math.sqrt(Math.max(0, 1 - s)));
}

export function App() {
  const mapRef = useRef<L.Map | null>(null);
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);
  const measureGroupRef = useRef<L.LayerGroup | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const reqSeqRef = useRef<number>(0);

  const [presets, setPresets] = useState<PresetQuery[]>([]);
  const [prompt, setPrompt] = useState<string>(DEFAULT_PROMPT);
  const [activePresetId, setActivePresetId] = useState<string>("bbsr-flood");
  const [radiusM, setRadiusM] = useState<number>(1500);
  const [preferLiveOsm, setPreferLiveOsm] = useState<boolean>(false);
  const [dissolveBuffers, setDissolveBuffers] = useState<boolean>(true);
  const [clipBoundary, setClipBoundary] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [data, setData] = useState<SpatialQueryResponse | null>(null);
  const [hiddenLayers, setHiddenLayers] = useState<Record<string, boolean>>({});
  const [selectedFeature, setSelectedFeature] = useState<GeoFeature | null>(null);
  const [cursorCoords, setCursorCoords] = useState<{ lat: number; lng: number }>({
    lat: 20.2961,
    lng: 85.8245,
  });

  const [measureMode, setMeasureMode] = useState<boolean>(false);
  const [measurePts, setMeasurePts] = useState<[number, number][]>([]);

  const [railTab, setRailTab] = useState<"trace" | "eval">("trace");
  const [evalSummary, setEvalSummary] = useState<EvalSummary | null>(null);
  const [evalLoading, setEvalLoading] = useState<boolean>(false);
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);

  const [showTable, setShowTable] = useState<boolean>(false);
  const [sortAsc, setSortAsc] = useState<boolean>(true);
  const [tableSearch, setTableSearch] = useState<string>("");
  const [zoneFilter, setZoneFilter] = useState<"all" | "inside" | "outside">("all");

  const [qgisExporting, setQgisExporting] = useState<boolean>(false);
  const [showExportModal, setShowExportModal] = useState<boolean>(false);
  const [exportTab, setExportTab] = useState<"canvas" | "qgis">("canvas");
  const [qgisRenderUrl, setQgisRenderUrl] = useState<string | null>(null);
  const [qgisRenderLoading, setQgisRenderLoading] = useState<boolean>(false);
  const [qgisRenderError, setQgisRenderError] = useState<string | null>(null);
  const [legendOpen, setLegendOpen] = useState(true);
  const [showTechProps, setShowTechProps] = useState(false);
  const [floodRiseM, setFloodRiseM] = useState<number>(3);
  const [plateOpts, setPlateOpts] = useState<PlateExportOptions>({
    showGraticule: true,
    showNorthArrow: true,
    showSummary: true,
  });

  function refreshMetrics() {
    fetch("/api/metrics")
      .then((r) => (r.ok ? r.json() : null))
      .then((m) => m && setMetrics(m))
      .catch(() => {});
  }

  async function runQuery(
    queryText: string,
    radiusOverride?: number,
    liveOsmFlag?: boolean,
    dissolveFlag?: boolean,
    clipFlag?: boolean,
    floodRiseOverride?: number | null
  ) {
    const seq = ++reqSeqRef.current;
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
          dissolve_buffers: dissolveFlag ?? dissolveBuffers,
          clip_to_boundary: clipFlag ?? clipBoundary,
          flood_rise_override_m: floodRiseOverride ?? null,
        }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}));
        throw new Error(body.detail || `HTTP ${resp.status}`);
      }
      const payload: SpatialQueryResponse = await resp.json();
      if (seq !== reqSeqRef.current) return;
      setData(payload);
      if (payload.analytics.buffer_radius_m) {
        setRadiusM(payload.analytics.buffer_radius_m);
      }
      if (payload.analytics.terrain_flood?.flood_rise_m) {
        setFloodRiseM(payload.analytics.terrain_flood.flood_rise_m);
      }
      setHiddenLayers({});
      setSelectedFeature(null);
      setShowTechProps(false);
      refreshMetrics();
    } catch (err: any) {
      if (seq === reqSeqRef.current) {
        setErrorMsg(err?.message || "Spatial query failed");
      }
    } finally {
      if (seq === reqSeqRef.current) {
        setLoading(false);
      }
    }
  }

  async function runEvalSuite() {
    setEvalLoading(true);
    try {
      const resp = await fetch("/api/eval", { method: "POST" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const res: EvalSummary = await resp.json();
      setEvalSummary(res);
      refreshMetrics();
    } catch (err: any) {
      setErrorMsg(err?.message || "Eval run failed");
    } finally {
      setEvalLoading(false);
    }
  }

  async function loadQgisNativeRender() {
    if (!data) return;
    setQgisRenderLoading(true);
    setQgisRenderError(null);
    try {
      const resp = await fetch("/api/render/qgis-png", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt,
          buffer_radius_override_m: radiusM,
          prefer_live_osm: preferLiveOsm,
          dissolve_buffers: dissolveBuffers,
        }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}));
        throw new Error(body.detail || `QGIS render failed (HTTP ${resp.status})`);
      }
      const blob = await resp.blob();
      const nextUrl = URL.createObjectURL(blob);
      setQgisRenderUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return nextUrl;
      });
    } catch (err: any) {
      setQgisRenderError(err?.message || "Embedded QGIS render failed");
    } finally {
      setQgisRenderLoading(false);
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

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    const floodPane = map.createPane("floodPane");
    floodPane.style.zIndex = "350";
    floodPane.classList.add("leaflet-flood-pane");

    map.on("mousemove", (ev: L.LeafletMouseEvent) => {
      setCursorCoords({ lat: ev.latlng.lat, lng: ev.latlng.lng });
    });

    layerGroupRef.current = L.layerGroup().addTo(map);
    measureGroupRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Measure mode click listener & polyline rendering
  useEffect(() => {
    const map = mapRef.current;
    const group = measureGroupRef.current;
    if (!map || !group) return;

    if (mapElRef.current) {
      mapElRef.current.style.cursor = measureMode ? "crosshair" : "";
    }

    const onClick = (ev: L.LeafletMouseEvent) => {
      if (!measureMode) return;
      const pt: [number, number] = [ev.latlng.lat, ev.latlng.lng];
      setMeasurePts((prev) => (prev.length >= 2 ? [pt] : [...prev, pt]));
    };
    map.on("click", onClick);

    group.clearLayers();
    for (const pt of measurePts) {
      L.circleMarker(pt, {
        radius: 5,
        color: "#B83A2D",
        fillColor: "#FCFBF8",
        fillOpacity: 1,
        weight: 2,
      }).addTo(group);
    }
    if (measurePts.length === 2) {
      L.polyline(measurePts, {
        color: "#B83A2D",
        weight: 2.5,
        dashArray: "6 4",
      }).addTo(group);
    }

    return () => {
      map.off("click", onClick);
    };
  }, [measureMode, measurePts]);

  // Initial presets + query load
  useEffect(() => {
    fetch("/api/presets")
      .then((r) => r.json())
      .then((d) => setPresets(d.presets || []))
      .catch(() => {});
    runQuery(DEFAULT_PROMPT, 1500, false, true);
  }, []);

  // Close export modal with Escape
  useEffect(() => {
    if (!showExportModal) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") setShowExportModal(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [showExportModal]);

  // Re-render GeoJSON features onto Leaflet when data or visibility changes
  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group || !data) return;

    group.clearLayers();
    const visibleFeatures = (data.geojson.features || []).filter(
      (f) => !hiddenLayers[f.properties.layer_id]
    );
    const floodFeats = visibleFeatures.filter((f) => f.properties.layer_id === "terrain_flood");
    const boundaryFeats = visibleFeatures.filter((f) => f.properties.layer_id === "city_boundary");
    const mainFeats = visibleFeatures.filter(
      (f) => f.properties.layer_id !== "terrain_flood" && f.properties.layer_id !== "city_boundary"
    );

    if (floodFeats.length > 0) {
      L.geoJSON({ type: "FeatureCollection", features: floodFeats } as any, {
        pane: "floodPane",
        style: (feature: any) => {
          const props = feature?.properties || {};
          const color = props.color || "#C0392B";
          const tier = Number(props.flood_tier || 1);
          return {
            stroke: false,
            fillColor: color,
            fillOpacity: tier === 3 ? 0.34 : tier === 2 ? 0.24 : 0.18,
          };
        },
        onEachFeature: (feature: any, layer) => {
          const props = feature?.properties || {};
          const tip = props.depth_range ? `${props.name} · ${props.depth_range}` : props.name || "Flood Risk Zone";
          layer.bindTooltip(tip, { direction: "top", opacity: 0.94, sticky: true });
          layer.on("click", () => {
            if (!measureMode) {
              setSelectedFeature(feature as GeoFeature);
              setShowTechProps(false);
            }
          });
        },
      }).addTo(group);
    }

    if (boundaryFeats.length > 0) {
      L.geoJSON({ type: "FeatureCollection", features: boundaryFeats } as any, {
        interactive: false,
        style: () => ({
          color: "#141413",
          weight: 2,
          dashArray: "6 4",
          fillOpacity: 0,
        }),
      }).addTo(group);
    }

    const geoLayer = L.geoJSON(
      { type: "FeatureCollection", features: mainFeats } as any,
      {
        style: (feature: any) => {
          const props = feature?.properties || {};
          const color = props.color || "#1E5B88";
          const gt = feature?.geometry?.type;
          if (gt === "Polygon" || gt === "MultiPolygon") {
            const lid = props.layer_id;
            const isGrid = lid === "density_grid" || lid === "hex_grid";
            const isVoronoi = lid === "voronoi_catchments";
            return {
              color,
              weight: isGrid || isVoronoi ? 1.2 : 1.5,
              dashArray: isGrid || isVoronoi ? undefined : "5 4",
              fillColor: color,
              fillOpacity: isGrid
                ? Math.min(0.45, 0.14 + (props.density_score || 0.3) * 0.3)
                : isVoronoi
                ? 0.12
                : 0.16,
            };
          }
          if (props.layer_id === "hub_lines") {
            return {
              color,
              weight: 1.8,
              dashArray: "4 4",
              opacity: 0.85,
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
          let tip = props.name || "Feature";
          if (props.layer_id === "terrain_flood" && props.depth_range) {
            tip = `${props.name} · ${props.depth_range}`;
          } else if (props.flood_risk_tier) {
            tip = `${props.name} · ${props.flood_risk_tier}`;
          } else if (props.distance_m !== undefined) {
            tip = `${props.name} · ${props.distance_m} m from river`;
          }
          layer.bindTooltip(tip, { direction: "top", opacity: 0.94 });
          layer.on("click", () => {
            if (!measureMode) {
              setSelectedFeature(feature as GeoFeature);
              setShowTechProps(false);
            }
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
  }, [data, hiddenLayers, measureMode]);

  const pointFeatures = useMemo(() => {
    if (!data) return [];
    const pts = data.geojson.features.filter((f) => f.geometry.type === "Point");
    return [...pts].sort((a, b) => {
      const da = a.properties.distance_m ?? 999999;
      const db = b.properties.distance_m ?? 999999;
      return sortAsc ? da - db : db - da;
    });
  }, [data, sortAsc]);

  const filteredPoints = useMemo(() => {
    const q = tableSearch.trim().toLowerCase();
    return pointFeatures.filter((f) => {
      const status = String(f.properties.risk_or_coverage || "").toLowerCase();
      if (zoneFilter === "inside" && status !== "inside zone") return false;
      if (zoneFilter === "outside" && status !== "outside zone") return false;
      if (!q) return true;
      return (
        String(f.properties.name || "").toLowerCase().includes(q) ||
        String(f.properties.layer_label || "").toLowerCase().includes(q) ||
        String(f.properties.source || "").toLowerCase().includes(q)
      );
    });
  }, [pointFeatures, tableSearch, zoneFilter]);

  const previewUrl = useMemo(() => {
    if (!showExportModal || !data || exportTab !== "canvas") return "";
    return renderPlateDataUrl(data, plateOpts);
  }, [showExportModal, data, plateOpts, exportTab]);

  const measuredDistanceM = useMemo(() => {
    if (measurePts.length !== 2) return null;
    return Math.round(haversineMeters(measurePts[0], measurePts[1]));
  }, [measurePts]);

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

  async function handleExportQgis() {
    if (!data) return;
    setQgisExporting(true);
    setErrorMsg(null);
    try {
      const resp = await fetch("/api/export/qgis", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt,
          buffer_radius_override_m: radiusM,
          prefer_live_osm: preferLiveOsm,
          dissolve_buffers: dissolveBuffers,
        }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}));
        throw new Error(body.detail || `QGIS export failed (HTTP ${resp.status})`);
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `cartoquery_${data.plan.city}_qgis.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      setErrorMsg(err?.message || "QGIS export failed");
    } finally {
      setQgisExporting(false);
    }
  }

  function handleDownloadQgisRenderPng() {
    if (!data || !qgisRenderUrl) return;
    const a = document.createElement("a");
    a.href = qgisRenderUrl;
    a.download = `cartoquery_${data.plan.city}_qgis_render.png`;
    a.click();
  }

  function applyQuickQgisOp(clause: string) {
    const clean = prompt.trim().replace(/[.;]+$/, "");
    const next = clean.toLowerCase().includes(clause.toLowerCase())
      ? clean
      : `${clean} with ${clause}`;
    setPrompt(next);
    runQuery(next);
  }

  async function handleUploadGeoJsonFile(ev: React.ChangeEvent<HTMLInputElement>) {
    const file = ev.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const resp = await fetch("/api/upload-geojson", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: file.name.replace(/\.(geo)?json$/i, ""),
          geojson: parsed,
          operation: "buffer",
          radius_m: radiusM,
          dissolve: dissolveBuffers,
        }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}));
        throw new Error(body.detail || `Upload failed (HTTP ${resp.status})`);
      }
      const payload: SpatialQueryResponse = await resp.json();
      setData(payload);
      setHiddenLayers({});
      setSelectedFeature(null);
    } catch (err: any) {
      setErrorMsg(err?.message || "Invalid GeoJSON file");
    } finally {
      setLoading(false);
      ev.target.value = "";
    }
  }

  function centerMapOnFeature(feat: GeoFeature) {
    const map = mapRef.current;
    if (!map) return;
    if (feat.geometry.type === "Point") {
      const [lon, lat] = feat.geometry.coordinates as [number, number];
      map.setView([lat, lon], 14, { animate: true });
      return;
    }
    const layer = L.geoJSON(feat as any);
    const bounds = layer.getBounds();
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [40, 40], animate: true });
    }
  }

  return (
    <div className="studio-shell">
      <header className="masthead">
        <div className="brand-group">
          <div className="wordmark-wrap">
            <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="8" fill="none" stroke="#1E5B88" strokeWidth="1.6" />
              <path d="M12 2v20M2 12h20" stroke="#141413" strokeWidth="1.4" />
              <circle cx="12" cy="12" r="2.2" fill="#B83A2D" />
            </svg>
            <span className="wordmark">CARTOQUERY</span>
          </div>

          <span className="masthead-divider" aria-hidden="true" />

          <div className="crs-badge tabular">
            <span className="crs-dot" aria-hidden="true" />
            <span>
              {data ? data.analytics.city.toUpperCase() : "LOADING"} ·{" "}
              {data?.plan.utm_epsg || "WGS84 / EPSG:4326"}
            </span>
          </div>

          <div className="engine-badge tabular">
            <span>{(data?.trace.spatial_engine || "QGIS 3.44 EMBEDDED").toUpperCase()}</span>
          </div>

          <div className="coord-readout tabular">
            <span className="coord-k">LAT/LNG</span>
            <span>
              {cursorCoords.lat.toFixed(4)}° N, {cursorCoords.lng.toFixed(4)}° E
            </span>
          </div>
        </div>

        <nav className="masthead-right" aria-label="Workbench actions">
          <button
            className={`btn ${measureMode ? "active" : ""}`}
            onClick={() => {
              setMeasureMode((prev) => !prev);
              setMeasurePts([]);
            }}
          >
            {measureMode ? "Measuring" : "Measure"}
          </button>
          <button
            className={`btn ${showTable ? "active" : ""}`}
            onClick={() => setShowTable((prev) => !prev)}
            disabled={!data}
          >
            {showTable ? "Hide Table" : `Attributes (${pointFeatures.length})`}
          </button>
          <button className="btn" onClick={handleExportGeoJson} disabled={!data}>
            Export GeoJSON
          </button>
          <button
            className="btn"
            onClick={handleExportQgis}
            disabled={!data || qgisExporting}
          >
            {qgisExporting ? "Exporting..." : "Export QGIS (.qgs)"}
          </button>
          <button
            className="btn btn-primary"
            onClick={() => {
              if (!data) return;
              setExportTab("canvas");
              setQgisRenderUrl((prev) => {
                if (prev) URL.revokeObjectURL(prev);
                return null;
              });
              setQgisRenderError(null);
              setShowExportModal(true);
            }}
            disabled={!data}
          >
            Export Plate PNG
          </button>
        </nav>
      </header>

      <div className="workspace">
        <aside className="drafting-rail">
          <div className="rail-card">
            <div className="section-label">
              <span>Natural-Language Spatial Query</span>
              <span className="mono-tag">{data?.plan.provider_used || "planner"}</span>
            </div>
            <textarea
              className="query-box"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Ask any spatial query worldwide — e.g. 'Voronoi service catchments for hospitals in Lisbon, Portugal'..."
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
                className="btn btn-primary btn-sm"
                disabled={loading || prompt.trim().length < 4}
                onClick={() => runQuery(prompt)}
              >
                {loading ? "Computing..." : "Execute Query"}
              </button>
            </div>
          </div>

          {data?.plan.prompt_injection_detected && (
            <div className="guardrail-banner" role="alert">
              <div className="guardrail-head">
                <span className="guardrail-title">SECURITY GUARDRAIL TRIGGERED</span>
                <span className="guardrail-pill">NEUTRALIZED</span>
              </div>
              <ul className="guardrail-list">
                {data.plan.injection_signals.map((sig) => (
                  <li key={sig}>{sig}</li>
                ))}
              </ul>
              <p className="guardrail-sub">
                Prompt/SQL payload blocked before LLM routing. Deterministic geometry executed safely.
              </p>
            </div>
          )}

          {errorMsg && (
            <div className="guardrail-banner" role="alert">
              <div className="guardrail-head">
                <span className="guardrail-title">REQUEST ERROR</span>
              </div>
              <p className="guardrail-sub">{errorMsg}</p>
            </div>
          )}

          <div className="rail-card">
            <div className="section-label">
              <span>Preset Plates</span>
              <span className="mono-tag">GLOBAL + INDIA</span>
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

          <div className="rail-card">
            <div className="section-label">
              <span>Geodesic Buffer Radius</span>
              <span className="mono-tag">LIVE RECOMPUTE</span>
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
                className="carto-slider"
              />
              <span className="radius-val tabular">{radiusM.toLocaleString()} m</span>
            </div>
            <div className="radius-ticks tabular">
              <span>250 m</span>
              <span>2,500 m</span>
              <span>5,000 m</span>
            </div>
            <div className="dissolve-toggle">
              <label>
                <input
                  type="checkbox"
                  checked={dissolveBuffers}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setDissolveBuffers(checked);
                    runQuery(prompt, radiusM, preferLiveOsm, checked, clipBoundary);
                  }}
                />
                Dissolve corridors (QGIS Union)
              </label>
              <span>{dissolveBuffers ? "UNIFIED" : "PER-FEATURE"}</span>
            </div>
            <div className="dissolve-toggle">
              <label>
                <input
                  type="checkbox"
                  checked={clipBoundary}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setClipBoundary(checked);
                    runQuery(prompt, radiusM, preferLiveOsm, dissolveBuffers, checked);
                  }}
                />
                Clip to city boundary (native:clip)
              </label>
              <span>{clipBoundary ? "CLIPPED" : "BBOX"}</span>
            </div>
          </div>

          <div className="rail-card">
            <div className="section-label">
              <span>QGIS 3.44 Processing Ops</span>
              <span className="mono-tag">{data?.plan.utm_epsg || "AUTO UTM"}</span>
            </div>
            <div className="qgis-ops-row">
              <button
                className="qgis-op-chip"
                disabled={loading}
                onClick={() => applyQuickQgisOp("3m elevation terrain flood model")}
              >
                + Terrain Flood (DEM)
              </button>
              <button
                className="qgis-op-chip"
                disabled={loading}
                onClick={() => applyQuickQgisOp("Voronoi catchments")}
              >
                + Voronoi
              </button>
              <button
                className="qgis-op-chip"
                disabled={loading}
                onClick={() => applyQuickQgisOp("hexbin density")}
              >
                + Hexbin
              </button>
              <button
                className="qgis-op-chip"
                disabled={loading}
                onClick={() => applyQuickQgisOp("nearest hub lines")}
              >
                + Hub Lines
              </button>
              <button
                className="qgis-op-chip"
                disabled={loading}
                onClick={() => applyQuickQgisOp("10 minute walk isochrone")}
              >
                + 10m Isochrone
              </button>
            </div>
            <div className="upload-row">
              <span>Analyze local GeoJSON in QGIS:</span>
              <input
                ref={fileInputRef}
                type="file"
                accept=".geojson,.json"
                style={{ display: "none" }}
                onChange={handleUploadGeoJsonFile}
              />
              <button
                className="btn btn-sm"
                disabled={loading}
                onClick={() => fileInputRef.current?.click()}
              >
                Upload GeoJSON
              </button>
            </div>
          </div>

          {data && (
            <div className="rail-card">
              <div className="section-label">
                <span>Layer Stack</span>
                <span className="mono-tag">{data.layers.length} ACTIVE</span>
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
                        <span className="layer-name">{layer.label}</span>
                      </span>
                      <span className="layer-meta tabular">{layer.feature_count}</span>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          {data && (
            <div className="rail-card">
              <div className="section-label">
                <span>Spatial Analytics</span>
                <span className="mono-tag tabular">{data.analytics.total_features} FEATURES</span>
              </div>
              <div className="metrics-grid">
                <div className="metric-box">
                  <div className="metric-k">BUFFER AREA</div>
                  <div className="metric-v tabular">{data.analytics.buffer_area_sq_km} sq km</div>
                </div>
                <div className="metric-box">
                  <div className="metric-k">PIPELINE LATENCY</div>
                  <div className="metric-v tabular">{data.trace.total_ms} ms</div>
                </div>
                {data.analytics.terrain_flood && (
                  <>
                    <div className="metric-box">
                      <div className="metric-k">DEM ELEVATION</div>
                      <div className="metric-v tabular">
                        {data.analytics.terrain_flood.dem_min_m}–{data.analytics.terrain_flood.dem_max_m} m
                      </div>
                    </div>
                    <div className="metric-box">
                      <div className="metric-k">AT-RISK (DEM +{data.analytics.terrain_flood.flood_rise_m}m)</div>
                      <div className="metric-v tabular">
                        {data.analytics.terrain_flood.facilities_at_risk}/
                        {data.analytics.terrain_flood.facilities_evaluated}
                      </div>
                    </div>
                  </>
                )}
                {data.analytics.proximity && (
                  <>
                    <div className="metric-box">
                      <div className="metric-k">WITHIN BUFFER</div>
                      <div className="metric-v tabular">
                        {data.analytics.proximity.within_radius_count}/
                        {data.analytics.proximity.evaluated_features} (
                        {data.analytics.proximity.coverage_pct}%)
                      </div>
                    </div>
                    <div className="metric-box">
                      <div className="metric-k">MEAN DIST TO REF</div>
                      <div className="metric-v tabular">
                        {data.analytics.proximity.mean_distance_m} m
                      </div>
                    </div>
                  </>
                )}
              </div>
            </div>
          )}

          <div className="rail-card">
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
              <table className="trace-table tabular">
                <tbody>
                  <tr>
                    <td>
                      <span className="trace-step-num">00.</span>Spatial Engine
                    </td>
                    <td>{data.trace.spatial_engine || "Python Geodesic"}</td>
                  </tr>
                  <tr>
                    <td>
                      <span className="trace-step-num">01.</span>Cache Status
                    </td>
                    <td>{data.trace.cache_hit ? "HIT" : "MISS"}</td>
                  </tr>
                  <tr>
                    <td>
                      <span className="trace-step-num">02.</span>Guardrail &amp; NL Plan
                    </td>
                    <td>{(data.trace.guardrail_ms + data.trace.plan_ms).toFixed(2)} ms</td>
                  </tr>
                  <tr>
                    <td>
                      <span className="trace-step-num">03.</span>Layer Fetch (
                      {data.trace.live_osm_used ? "OSM" : "Atlas"})
                    </td>
                    <td>{data.trace.fetch_ms} ms</td>
                  </tr>
                  <tr>
                    <td>
                      <span className="trace-step-num">04.</span>Geodesic Spatial Ops
                    </td>
                    <td>{data.trace.spatial_ms} ms</td>
                  </tr>
                  <tr>
                    <td>
                      <span className="trace-step-num">05.</span>Total End-to-End
                    </td>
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
                        <div className="metric-v tabular">
                          {evalSummary.passed}/{evalSummary.total_cases} ({evalSummary.plan_accuracy_pct}%)
                        </div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-k">INJECTION BLOCK</div>
                        <div className="metric-v tabular">{evalSummary.injection_detection_pct}%</div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-k">MEAN COLD</div>
                        <div className="metric-v tabular">{evalSummary.mean_cold_ms} ms</div>
                      </div>
                      <div className="metric-box">
                        <div className="metric-k">CACHE SPEEDUP</div>
                        <div className="metric-v tabular">{evalSummary.cache_speedup_x}x</div>
                      </div>
                    </div>
                    <div className="eval-case-list tabular">
                      {evalSummary.cases.map((c) => (
                        <div key={c.id} className="eval-case-row">
                          <span className="eval-case-prompt">
                            #{String(c.id).padStart(2, "0")} {c.prompt}
                          </span>
                          <span className="eval-case-right">
                            <span className={`eval-pill ${c.passed ? "pass" : "fail"}`}>
                              {c.passed ? "PASS" : "FAIL"}
                            </span>
                            <span>{c.cold_ms}ms</span>
                          </span>
                        </div>
                      ))}
                    </div>
                  </>
                )}
                {metrics && (
                  <div className="telemetry-bar tabular">
                    <span>
                      CACHE HIT RATE: <strong>{metrics.cache_hit_rate}%</strong>
                    </span>
                    <span>
                      P95 LATENCY: <strong>{metrics.p95_total_ms} ms</strong>
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>
        </aside>

        <main className="map-stage">
          <div ref={mapElRef} className="map-container" />

          {measureMode && !showTable && (
            <div className="measure-pill tabular">
              <span>
                {measuredDistanceM !== null
                  ? `MEASURE: ${measuredDistanceM.toLocaleString()} m (${(
                      measuredDistanceM / 1000
                    ).toFixed(2)} km)`
                  : measurePts.length === 1
                  ? "MEASURE: Click destination point on map"
                  : "MEASURE: Click two points on map"}
              </span>
              {measurePts.length > 0 && (
                <button className="btn btn-sm" onClick={() => setMeasurePts([])}>
                  Clear
                </button>
              )}
            </div>
          )}

          {data && (
            <div className={`map-legend-card ${legendOpen ? "" : "collapsed"}`}>
              <div className="legend-head">
                <span className="legend-title">MAP LEGEND</span>
                <button
                  className="legend-toggle"
                  onClick={() => setLegendOpen((v) => !v)}
                  title={legendOpen ? "Hide legend" : "Show legend"}
                >
                  {legendOpen ? "Hide" : "Show"}
                </button>
              </div>
              {legendOpen && (
                <div className="legend-body">
                  {data.layers.some((l) => l.id === "terrain_flood") && !hiddenLayers["terrain_flood"] && (
                    <div className="legend-group">
                      <div className="legend-group-title">
                        Flood Risk (+{data.analytics.terrain_flood?.flood_rise_m ?? floodRiseM}m river rise)
                      </div>
                      <div className="legend-item">
                        <span className="legend-swatch" style={{ background: "rgba(192, 57, 43, 0.52)" }} />
                        <span>
                          <strong>High Risk</strong> · Deep water (&gt; {Math.max(1.8, (data.analytics.terrain_flood?.flood_rise_m ?? 3) * 0.68).toFixed(1)} m)
                        </span>
                      </div>
                      <div className="legend-item">
                        <span className="legend-swatch" style={{ background: "rgba(217, 119, 36, 0.42)" }} />
                        <span>
                          <strong>Moderate Risk</strong> · {Math.max(0.8, (data.analytics.terrain_flood?.flood_rise_m ?? 3) * 0.35).toFixed(1)}–{Math.max(1.8, (data.analytics.terrain_flood?.flood_rise_m ?? 3) * 0.68).toFixed(1)} m
                        </span>
                      </div>
                      <div className="legend-item">
                        <span className="legend-swatch" style={{ background: "rgba(230, 180, 34, 0.36)" }} />
                        <span>
                          <strong>Low / Shallow</strong> · 0.2–{Math.max(0.8, (data.analytics.terrain_flood?.flood_rise_m ?? 3) * 0.35).toFixed(1)} m
                        </span>
                      </div>
                      <div className="legend-rise-row">
                        <span className="legend-rise-label">River rise:</span>
                        {[1, 2, 3, 5].map((m) => (
                          <button
                            key={m}
                            disabled={loading}
                            className={`rise-btn ${Math.round(data.analytics.terrain_flood?.flood_rise_m ?? floodRiseM) === m ? "active" : ""}`}
                            onClick={() => {
                              setFloodRiseM(m);
                              runQuery(prompt, radiusM, preferLiveOsm, dissolveBuffers, clipBoundary, m);
                            }}
                          >
                            +{m}m
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="legend-group">
                    <div className="legend-group-title">Map Symbols</div>
                    {data.layers
                      .filter((l) => l.id !== "terrain_flood" && !hiddenLayers[l.id])
                      .map((layer) => (
                        <div key={layer.id} className="legend-item">
                          <span
                            className={`legend-sym ${layer.geometry_type.toLowerCase()}`}
                            style={{
                              background:
                                layer.geometry_type === "Point" || layer.geometry_type === "LineString"
                                  ? layer.color
                                  : `${layer.color}33`,
                              borderColor: layer.color,
                            }}
                          />
                          <span>
                            {layer.label} <span className="legend-cnt">({layer.feature_count})</span>
                          </span>
                        </div>
                      ))}
                  </div>
                  <div className="legend-hint">Click any place or flood zone for plain-English details.</div>
                </div>
              )}
            </div>
          )}

          {data && (
            <div className="plate-title-card">
              <div className="plate-kicker tabular">
                PLATE 01 · {data.analytics.city.toUpperCase()}
              </div>
              <h1>{data.plan.cartographic_title}</h1>
              <p>{data.plan.cartographic_subtitle}</p>
            </div>
          )}

          {selectedFeature && (() => {
            const p = selectedFeature.properties;
            const riskStr = String(p.flood_risk_tier || "");
            const isFloodPoly = p.layer_id === "terrain_flood";
            const badgeText = isFloodPoly
              ? String(p.name || "Flood Risk Zone")
              : riskStr || (p.risk_or_coverage === "Inside Zone" ? "Inside Buffer Zone" : p.risk_or_coverage === "Outside Zone" ? "Outside Buffer Zone" : "");
            const badgeKind =
              badgeText.includes("High") || badgeText.includes("Severe")
                ? "high"
                : badgeText.includes("Moderate") || badgeText.includes("Inside")
                ? "moderate"
                : badgeText.includes("Low") || badgeText.includes("Shallow")
                ? "low"
                : badgeText.includes("Safe") || badgeText.includes("Outside")
                ? "safe"
                : "";

            const humanRows: Array<[string, string]> = [];
            if (isFloodPoly) {
              if (p.depth_range) humanRows.push(["Expected Water Depth", String(p.depth_range)]);
              if (p.area_sq_km !== undefined) humanRows.push(["Zone Area", `${p.area_sq_km} sq km`]);
              if (p.flood_rise_m !== undefined) humanRows.push(["Simulated River Rise", `+${p.flood_rise_m} m above normal`]);
            } else {
              if (p.ground_elevation_m !== undefined) humanRows.push(["Ground Elevation", `${p.ground_elevation_m} m above sea level`]);
              if (p.flood_depth_m !== undefined) humanRows.push(["Predicted Water Depth", Number(p.flood_depth_m) > 0 ? `${p.flood_depth_m} m` : "Dry (0 m)"]);
              if (p.height_above_river_m !== undefined) humanRows.push(["Height Above River", `${p.height_above_river_m} m`]);
              if (p.nearest_ref) humanRows.push(["Nearest River / Ref", String(p.nearest_ref)]);
              if (p.distance_m !== undefined) humanRows.push(["Distance to River", `${Number(p.distance_m).toLocaleString()} m`]);
              if (p.beds !== undefined) humanRows.push(["Hospital Beds", String(p.beds)]);
              if (p.capacity !== undefined) humanRows.push(["Capacity", String(p.capacity)]);
              if (p.tier) humanRows.push(["Facility Tier", String(p.tier)]);
            }

            const techEntries = Object.entries(p).filter(
              ([k]) => !["id", "color", "layer_id", "name"].includes(k)
            );

            return (
              <div className="inspector-card">
                <div className="inspector-head">
                  <div>
                    <div className="inspector-title">
                      {p.name || "Selected Location"}
                    </div>
                    {badgeText && (
                      <span className={`risk-badge ${badgeKind}`}>{badgeText}</span>
                    )}
                  </div>
                  <div className="inspector-actions">
                    <button
                      className="btn btn-sm"
                      onClick={() => centerMapOnFeature(selectedFeature)}
                    >
                      Center Map
                    </button>
                    <button className="btn btn-sm" onClick={() => setSelectedFeature(null)}>
                      Close
                    </button>
                  </div>
                </div>
                {humanRows.length > 0 && (
                  <table className="kv-table human-kv tabular">
                    <tbody>
                      {humanRows.map(([label, val]) => (
                        <tr key={label}>
                          <td>{label}</td>
                          <td>{val}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                <button
                  className="tech-toggle"
                  onClick={() => setShowTechProps((v) => !v)}
                >
                  {showTechProps ? "Hide GIS technical metadata" : "Show GIS technical metadata"}
                </button>
                {showTechProps && (
                  <table className="kv-table tabular">
                    <tbody>
                      {techEntries.map(([k, v]) => (
                        <tr key={k}>
                          <td>{k}</td>
                          <td>{String(v)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            );
          })()}

          {showTable && data && (
            <div className="attr-drawer">
              <div className="attr-head">
                <span className="tabular">
                  FEATURE ATTRIBUTE TABLE ({filteredPoints.length} OF {pointFeatures.length} RECORDS)
                </span>
                <div className="attr-tools">
                  <input
                    type="text"
                    className="attr-search"
                    value={tableSearch}
                    onChange={(e) => setTableSearch(e.target.value)}
                    placeholder="Filter name or source..."
                  />
                  <select
                    className="attr-select"
                    value={zoneFilter}
                    onChange={(e) => setZoneFilter(e.target.value as "all" | "inside" | "outside")}
                  >
                    <option value="all">All Zones</option>
                    <option value="inside">Inside Zone</option>
                    <option value="outside">Outside Zone</option>
                  </select>
                  <button className="btn btn-sm" onClick={() => setShowTable(false)}>
                    Close Table
                  </button>
                </div>
              </div>
              <div className="attr-scroll">
                <table className="attr-table tabular">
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
                    {filteredPoints.map((f, idx) => {
                      const isSelected = selectedFeature?.properties.id === f.properties.id;
                      const status = String(f.properties.risk_or_coverage || "N/A");
                      const statusCls =
                        status === "Inside Zone"
                          ? "zone-pill inside"
                          : status === "Outside Zone"
                          ? "zone-pill outside"
                          : "";
                      return (
                        <tr
                          key={f.properties.id || idx}
                          className={isSelected ? "selected-row" : ""}
                          onClick={() => {
                            setSelectedFeature(f);
                            centerMapOnFeature(f);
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
                          <td>
                            {statusCls ? <span className={statusCls}>{status}</span> : status}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </main>
      </div>

      {showExportModal && data && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Cartographic Plate & QGIS Export Preview"
          onClick={() => setShowExportModal(false)}
        >
          <div className="export-modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <div className="modal-title-group">
                <h2 className="modal-title">Cartographic Plate &amp; QGIS Export Preview</h2>
                <span className="crs-badge tabular">1600 × 1000 PX · WGS84</span>
              </div>
              <button className="btn btn-sm" onClick={() => setShowExportModal(false)}>
                Close
              </button>
            </div>

            <div className="modal-body">
              <div className="modal-preview-mat">
                <div className="modal-tabs">
                  <button
                    className={`tab-btn ${exportTab === "canvas" ? "active" : ""}`}
                    onClick={() => setExportTab("canvas")}
                  >
                    Archival Plate (Canvas)
                  </button>
                  <button
                    className={`tab-btn ${exportTab === "qgis" ? "active" : ""}`}
                    onClick={() => {
                      setExportTab("qgis");
                      if (!qgisRenderUrl && !qgisRenderLoading) {
                        loadQgisNativeRender();
                      }
                    }}
                  >
                    QGIS 3.44 Native Render
                  </button>
                </div>

                {exportTab === "canvas" && previewUrl && (
                  <img
                    src={previewUrl}
                    alt={`Cartographic plate preview for ${data.plan.cartographic_title}`}
                    className="modal-preview-img"
                  />
                )}

                {exportTab === "qgis" && (
                  <>
                    {qgisRenderLoading && (
                      <div className="modal-preview-status">
                        Rendering high-resolution plate via embedded QGIS 3.44 engine...
                      </div>
                    )}
                    {qgisRenderError && (
                      <div className="modal-preview-status">{qgisRenderError}</div>
                    )}
                    {!qgisRenderLoading && !qgisRenderError && qgisRenderUrl && (
                      <img
                        src={qgisRenderUrl}
                        alt={`QGIS 3.44 native render for ${data.plan.cartographic_title}`}
                        className="modal-preview-img"
                      />
                    )}
                  </>
                )}
              </div>

              <div className="modal-side">
                <div>
                  <div className="section-label">
                    <span>Export Specification</span>
                  </div>
                  <table className="kv-table tabular">
                    <tbody>
                      <tr>
                        <td>Plate ID</td>
                        <td>{data.query_id.toUpperCase()}</td>
                      </tr>
                      <tr>
                        <td>Spatial Engine</td>
                        <td>{data.trace.spatial_engine || "Python Geodesic"}</td>
                      </tr>
                      <tr>
                        <td>Dimensions</td>
                        <td>1600 × 1000 px</td>
                      </tr>
                      <tr>
                        <td>CRS Datum</td>
                        <td>WGS84 / EPSG:4326</td>
                      </tr>
                      <tr>
                        <td>Layers</td>
                        <td>
                          {data.layers.length} ({data.analytics.total_features} features)
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                {exportTab === "canvas" && (
                  <div>
                    <div className="section-label">
                      <span>Collar Options</span>
                    </div>
                    <div className="collar-options">
                      <label className="collar-check">
                        <input
                          type="checkbox"
                          checked={plateOpts.showGraticule}
                          onChange={(e) =>
                            setPlateOpts((p) => ({ ...p, showGraticule: e.target.checked }))
                          }
                        />
                        Coordinate Graticule (5×5)
                      </label>
                      <label className="collar-check">
                        <input
                          type="checkbox"
                          checked={plateOpts.showNorthArrow}
                          onChange={(e) =>
                            setPlateOpts((p) => ({ ...p, showNorthArrow: e.target.checked }))
                          }
                        />
                        Compass North Arrow
                      </label>
                      <label className="collar-check">
                        <input
                          type="checkbox"
                          checked={plateOpts.showSummary}
                          onChange={(e) =>
                            setPlateOpts((p) => ({ ...p, showSummary: e.target.checked }))
                          }
                        />
                        Spatial Computation Summary
                      </label>
                    </div>
                  </div>
                )}

                <div className="modal-actions">
                  {exportTab === "canvas" ? (
                    <button
                      className="btn btn-primary"
                      onClick={() => exportPlatePng(data, plateOpts)}
                    >
                      Download Plate PNG (1600×1000)
                    </button>
                  ) : (
                    <button
                      className="btn btn-primary"
                      onClick={handleDownloadQgisRenderPng}
                      disabled={!qgisRenderUrl || qgisRenderLoading}
                    >
                      Download QGIS Render PNG
                    </button>
                  )}
                  <button className="btn" onClick={handleExportGeoJson}>
                    Download GeoJSON
                  </button>
                  <button
                    className="btn"
                    onClick={handleExportQgis}
                    disabled={qgisExporting}
                  >
                    {qgisExporting ? "Exporting..." : "Download QGIS Project (.qgs)"}
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
