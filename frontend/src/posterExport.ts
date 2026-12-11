import { GeoFeature, LayerSummary, SpatialQueryResponse } from "./types";

export interface PlateExportOptions {
  showGraticule: boolean;
  showNorthArrow: boolean;
  showSummary: boolean;
}

const DEFAULT_OPTS: PlateExportOptions = {
  showGraticule: true,
  showNorthArrow: true,
  showSummary: true,
};

function projectCoord(
  lon: number,
  lat: number,
  bbox: [number, number, number, number],
  mapRect: { x: number; y: number; w: number; h: number }
): [number, number] {
  const [south, west, north, east] = bbox;
  const x = mapRect.x + ((lon - west) / Math.max(1e-6, east - west)) * mapRect.w;
  const y = mapRect.y + ((north - lat) / Math.max(1e-6, north - south)) * mapRect.h;
  return [x, y];
}

export function renderPlateDataUrl(
  data: SpatialQueryResponse,
  opts?: Partial<PlateExportOptions>
): string {
  const merged = { ...DEFAULT_OPTS, ...opts };
  const width = 1600;
  const height = 1000;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";

  // Archival paper base
  ctx.fillStyle = "#F6F4EF";
  ctx.fillRect(0, 0, width, height);

  // Outer double drafting frame
  ctx.strokeStyle = "#141413";
  ctx.lineWidth = 2;
  ctx.strokeRect(24, 24, width - 48, height - 48);
  ctx.strokeStyle = "#D4CEC2";
  ctx.lineWidth = 1;
  ctx.strokeRect(32, 32, width - 64, height - 64);

  // Layout zones
  const mapRect = { x: 56, y: 128, w: 1120, h: 776 };
  const sideX = 1204;
  const sideW = 340;

  // Header strip
  ctx.fillStyle = "#141413";
  ctx.font = "600 12px 'IBM Plex Mono', monospace";
  ctx.fillText(`CARTOQUERY ATLAS PLATE  |  ID: ${data.query_id.toUpperCase()}`, 56, 62);
  ctx.fillStyle = "#5F5E5D";
  ctx.fillText("DATUM: WGS84 / EPSG:4326   |   GENERATED FROM STRUCTURED GEOJSON", 56, 82);
  ctx.fillStyle = "#1E5B88";
  ctx.fillText(
    `${data.analytics.city.toUpperCase()}  (${data.analytics.region.toUpperCase()})`,
    1204,
    62
  );

  ctx.strokeStyle = "#141413";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(56, 102);
  ctx.lineTo(width - 56, 102);
  ctx.stroke();

  // Map frame & graticule
  ctx.fillStyle = "#FCFBF8";
  ctx.fillRect(mapRect.x, mapRect.y, mapRect.w, mapRect.h);
  ctx.strokeStyle = "#141413";
  ctx.lineWidth = 1.2;
  ctx.strokeRect(mapRect.x, mapRect.y, mapRect.w, mapRect.h);

  const [south, west, north, east] = data.plan.bbox;
  const padLat = (north - south) * 0.08;
  const padLon = (east - west) * 0.08;
  const viewBbox: [number, number, number, number] = [
    south - padLat,
    west - padLon,
    north + padLat,
    east + padLon,
  ];

  ctx.save();
  ctx.beginPath();
  ctx.rect(mapRect.x, mapRect.y, mapRect.w, mapRect.h);
  ctx.clip();

  if (merged.showGraticule) {
    const gridCount = 5;
    ctx.strokeStyle = "#E7E2D8";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#5F5E5D";
    ctx.font = "400 10px 'IBM Plex Mono', monospace";
    for (let i = 1; i < gridCount; i++) {
      const gx = mapRect.x + (mapRect.w * i) / gridCount;
      const gy = mapRect.y + (mapRect.h * i) / gridCount;
      ctx.beginPath();
      ctx.moveTo(gx, mapRect.y);
      ctx.lineTo(gx, mapRect.y + mapRect.h);
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(mapRect.x, gy);
      ctx.lineTo(mapRect.x + mapRect.w, gy);
      ctx.stroke();

      const lonLabel = (viewBbox[1] + ((viewBbox[3] - viewBbox[1]) * i) / gridCount).toFixed(3);
      const latLabel = (viewBbox[2] - ((viewBbox[2] - viewBbox[0]) * i) / gridCount).toFixed(3);
      ctx.fillText(`${lonLabel}E`, gx + 4, mapRect.y + 14);
      ctx.fillText(`${latLabel}N`, mapRect.x + 6, gy - 4);
    }
  }

  const features: GeoFeature[] = data.geojson.features || [];

  // 1. Polygons first (buffers & density grids — Polygon and MultiPolygon)
  for (const f of features) {
    if (f.geometry.type !== "Polygon" && f.geometry.type !== "MultiPolygon") continue;
    const polyList: [number, number][][][] =
      f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
    const color = f.properties.color || "#D47A2A";
    for (const polyRings of polyList) {
      const ring = polyRings?.[0] as [number, number][];
      if (!ring || ring.length < 3) continue;
      ctx.beginPath();
      ring.forEach(([lon, lat], idx) => {
        const [px, py] = projectCoord(lon, lat, viewBbox, mapRect);
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.closePath();
      ctx.fillStyle = `${color}28`;
      ctx.fill();
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.4;
      ctx.setLineDash(f.properties.layer_id === "density_grid" ? [] : [5, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }

  // 2. LineStrings & MultiLineStrings (rivers & corridors)
  for (const f of features) {
    if (f.geometry.type !== "LineString" && f.geometry.type !== "MultiLineString") continue;
    const lineList: [number, number][][] =
      f.geometry.type === "LineString" ? [f.geometry.coordinates] : f.geometry.coordinates;
    const color = f.properties.color || "#1E5B88";
    let labelPt: [number, number] | null = null;
    for (const pts of lineList) {
      if (!pts || pts.length < 2) continue;
      ctx.beginPath();
      pts.forEach(([lon, lat], idx) => {
        const [px, py] = projectCoord(lon, lat, viewBbox, mapRect);
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.strokeStyle = color;
      ctx.lineWidth = 3.2;
      ctx.stroke();
      if (!labelPt) {
        labelPt = pts[Math.floor(pts.length / 2)];
      }
    }
    if (labelPt) {
      const [mx, my] = projectCoord(labelPt[0], labelPt[1], viewBbox, mapRect);
      ctx.fillStyle = "#1E5B88";
      ctx.font = "600 11px 'IBM Plex Sans', sans-serif";
      ctx.fillText(String(f.properties.name || ""), mx + 6, my - 6);
    }
  }

  // 3. Points (facilities, transit, shelters, parks)
  for (const f of features) {
    if (f.geometry.type !== "Point") continue;
    const [lon, lat] = f.geometry.coordinates as [number, number];
    const [px, py] = projectCoord(lon, lat, viewBbox, mapRect);
    const color = f.properties.color || "#B83A2D";
    const highlight = f.properties.within_radius === true;

    ctx.beginPath();
    ctx.arc(px, py, highlight ? 8 : 6, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#F6F4EF";
    ctx.stroke();

    ctx.fillStyle = "#141413";
    ctx.font = "500 11px 'IBM Plex Sans', sans-serif";
    ctx.fillText(String(f.properties.name || ""), px + 9, py + 4);
  }

  // Compass North Arrow inside top-right of map frame
  if (merged.showNorthArrow) {
    const cx = mapRect.x + mapRect.w - 48;
    const cy = mapRect.y + 48;
    ctx.strokeStyle = "#141413";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(cx, cy, 20, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(cx, cy - 15);
    ctx.lineTo(cx - 5, cy + 7);
    ctx.lineTo(cx, cy + 2);
    ctx.lineTo(cx + 5, cy + 7);
    ctx.closePath();
    ctx.fillStyle = "#141413";
    ctx.fill();
    ctx.font = "600 10px 'IBM Plex Mono', monospace";
    ctx.fillText("N", cx - 3.5, cy - 24);
  }

  ctx.restore();

  // Right Sidebar on Poster: Title Block, Legend, Analytics, Metadata
  let curY = 148;
  ctx.fillStyle = "#141413";
  ctx.font = "600 26px 'Newsreader', Georgia, serif";
  const titleWords = data.plan.cartographic_title.split(" ");
  let line = "";
  for (const w of titleWords) {
    const test = line ? `${line} ${w}` : w;
    if (ctx.measureText(test).width > sideW) {
      ctx.fillText(line, sideX, curY);
      curY += 32;
      line = w;
    } else {
      line = test;
    }
  }
  if (line) {
    ctx.fillText(line, sideX, curY);
    curY += 28;
  }

  ctx.fillStyle = "#5F5E5D";
  ctx.font = "400 13px 'IBM Plex Sans', sans-serif";
  let subLine = "";
  for (const w of data.plan.cartographic_subtitle.split(" ")) {
    const test = subLine ? `${subLine} ${w}` : w;
    if (ctx.measureText(test).width > sideW) {
      ctx.fillText(subLine, sideX, curY);
      curY += 18;
      subLine = w;
    } else {
      subLine = test;
    }
  }
  if (subLine) {
    ctx.fillText(subLine, sideX, curY);
    curY += 24;
  }

  ctx.strokeStyle = "#D4CEC2";
  ctx.beginPath();
  ctx.moveTo(sideX, curY);
  ctx.lineTo(sideX + sideW, curY);
  ctx.stroke();
  curY += 26;

  // Legend
  ctx.fillStyle = "#141413";
  ctx.font = "600 11px 'IBM Plex Mono', monospace";
  ctx.fillText("LAYER LEGEND", sideX, curY);
  curY += 22;

  (data.layers || []).forEach((layer: LayerSummary) => {
    ctx.fillStyle = layer.color;
    if (layer.geometry_type === "LineString") {
      ctx.fillRect(sideX, curY - 6, 16, 3);
    } else if (layer.geometry_type === "Polygon") {
      ctx.fillStyle = `${layer.color}40`;
      ctx.fillRect(sideX, curY - 10, 14, 12);
      ctx.strokeStyle = layer.color;
      ctx.strokeRect(sideX, curY - 10, 14, 12);
    } else {
      ctx.beginPath();
      ctx.arc(sideX + 7, curY - 4, 5, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = "#141413";
    ctx.font = "500 12px 'IBM Plex Sans', sans-serif";
    ctx.fillText(`${layer.label} (${layer.feature_count})`, sideX + 24, curY);
    curY += 24;
  });

  if (merged.showSummary) {
    curY += 12;
    ctx.strokeStyle = "#D4CEC2";
    ctx.beginPath();
    ctx.moveTo(sideX, curY);
    ctx.lineTo(sideX + sideW, curY);
    ctx.stroke();
    curY += 26;

    ctx.fillStyle = "#141413";
    ctx.font = "600 11px 'IBM Plex Mono', monospace";
    ctx.fillText("SPATIAL COMPUTATION SUMMARY", sideX, curY);
    curY += 22;

    const statsLines: string[] = [
      `TOTAL FEATURES : ${data.analytics.total_features}`,
      `BUFFER RADIUS  : ${data.analytics.buffer_radius_m ?? 0} m`,
      `BUFFER AREA    : ${data.analytics.buffer_area_sq_km} sq km`,
      `PIPELINE TIME  : ${data.trace.total_ms} ms (${data.trace.cache_hit ? "CACHE HIT" : "COLD"})`,
    ];
    if (data.analytics.proximity) {
      const p = data.analytics.proximity;
      statsLines.push(`INSIDE ZONE    : ${p.within_radius_count}/${p.evaluated_features} (${p.coverage_pct}%)`);
      statsLines.push(`MEAN DISTANCE  : ${p.mean_distance_m} m`);
    }

    ctx.font = "400 12px 'IBM Plex Mono', monospace";
    ctx.fillStyle = "#2E2D2A";
    for (const s of statsLines) {
      ctx.fillText(s, sideX, curY);
      curY += 20;
    }
  }

  // Footer colophon
  ctx.fillStyle = "#5F5E5D";
  ctx.font = "400 10px 'IBM Plex Mono', monospace";
  ctx.fillText(
    `CartoQuery Geospatial Engine | Planner: ${data.plan.provider_used} | Printed ${new Date().toISOString().slice(0, 10)}`,
    56,
    height - 46
  );

  return canvas.toDataURL("image/png");
}

export function exportPlatePng(
  data: SpatialQueryResponse,
  opts?: Partial<PlateExportOptions>
): void {
  const dataUrl = renderPlateDataUrl(data, opts);
  if (!dataUrl) return;
  const link = document.createElement("a");
  link.download = `cartoquery_${data.plan.city}_plate.png`;
  link.href = dataUrl;
  link.click();
}
