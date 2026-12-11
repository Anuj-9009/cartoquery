#!/usr/bin/env python3
"""Persistent headless QGIS 3.44 Processing worker for global spatial ops and native rendering."""

from __future__ import annotations

import base64
import heapq
import json
import math
import os
import sys
import tempfile
from typing import Any, Dict, List, Optional
import numpy as np
from osgeo import gdal, ogr, osr

# Ensure QGIS Processing plugin path is importable
_PLUGINS_DIR = "/Applications/QGIS-LTR.app/Contents/Resources/qgis/python/plugins"
if os.path.isdir(_PLUGINS_DIR) and _PLUGINS_DIR not in sys.path:
    sys.path.insert(0, _PLUGINS_DIR)

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeature,
    QgsField,
    QgsFillSymbol,
    QgsGeometry,
    QgsLineSymbol,
    QgsMapRendererCustomPainterJob,
    QgsMapSettings,
    QgsMarkerSymbol,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QBuffer, QIODevice, QRectF, QSize, Qt, QVariant
from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter, QPen


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> str:
    h = hex_color.strip().lstrip("#")
    if len(h) != 6:
        return f"30,91,136,{alpha}"
    return f"{int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha}"


def _utm_crs(lat: float, lon: float) -> QgsCoordinateReferenceSystem:
    zone = max(1, min(60, int((lon + 180.0) // 6.0) + 1))
    epsg = (32600 if lat >= 0.0 else 32700) + zone
    return QgsCoordinateReferenceSystem(f"EPSG:{epsg}")


def _geojson_to_qgs_geom(geom: Dict[str, Any]) -> QgsGeometry:
    gtype = geom.get("type")
    coords = geom.get("coordinates")
    if gtype == "Point":
        return QgsGeometry.fromPointXY(QgsPointXY(float(coords[0]), float(coords[1])))
    if gtype == "LineString":
        pts = [QgsPointXY(float(c[0]), float(c[1])) for c in coords]
        return QgsGeometry.fromPolylineXY(pts)
    if gtype == "MultiLineString":
        parts = [[QgsPointXY(float(c[0]), float(c[1])) for c in line] for line in coords]
        return QgsGeometry.fromMultiPolylineXY(parts)
    if gtype == "Polygon":
        rings = [[QgsPointXY(float(c[0]), float(c[1])) for c in ring] for ring in coords]
        return QgsGeometry.fromPolygonXY(rings)
    if gtype == "MultiPolygon":
        polys = [
            [[QgsPointXY(float(c[0]), float(c[1])) for c in ring] for ring in poly]
            for poly in coords
        ]
        return QgsGeometry.fromMultiPolygonXY(polys)
    return QgsGeometry()


def _ref_lat_lon(features: List[Dict[str, Any]], bbox: Optional[List[float]] = None) -> tuple[float, float]:
    if bbox and len(bbox) == 4:
        return (bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0
    for f in features:
        g = f.get("geometry", {})
        gt = g.get("type")
        c = g.get("coordinates")
        if gt == "Point" and c:
            return float(c[1]), float(c[0])
        if gt == "LineString" and c:
            mid = c[len(c) // 2]
            return float(mid[1]), float(mid[0])
        if gt == "MultiLineString" and c and c[0]:
            return float(c[0][0][1]), float(c[0][0][0])
    return 20.2961, 85.8245


def _mem_layer_from_features(
    features: List[Dict[str, Any]],
    geom_kind: str,
    crs: QgsCoordinateReferenceSystem,
    xform: Optional[QgsCoordinateTransform] = None,
) -> QgsVectorLayer:
    vl = QgsVectorLayer(f"{geom_kind}?crs={crs.authid()}", "mem", "memory")
    dp = vl.dataProvider()
    dp.addAttributes([QgsField("fid_str", QVariant.String), QgsField("name", QVariant.String)])
    vl.updateFields()
    qfeats = []
    for idx, f in enumerate(features):
        g = _geojson_to_qgs_geom(f.get("geometry", {}))
        if g.isEmpty():
            continue
        if xform is not None:
            g.transform(xform)
        qf = QgsFeature(vl.fields())
        qf.setGeometry(g)
        props = f.get("properties", {})
        qf.setAttributes([str(props.get("id", idx)), str(props.get("name", f"Feature {idx + 1}"))])
        qfeats.append(qf)
    dp.addFeatures(qfeats)
    vl.updateExtents()
    return vl


def handle_buffer(req: Dict[str, Any], wgs84: QgsCoordinateReferenceSystem) -> Dict[str, Any]:
    features = req.get("features", [])
    radius_m = float(req.get("radius_m", 1500))
    layer_id = str(req.get("layer_id", "buffer"))
    label = str(req.get("label", "Geodesic Buffer"))
    color = str(req.get("color", "#D47A2A"))
    dissolve = bool(req.get("dissolve", True))
    bbox = req.get("bbox")

    lat, lon = _ref_lat_lon(features, bbox)
    utm = _utm_crs(lat, lon)
    project = QgsProject.instance()
    to_utm = QgsCoordinateTransform(wgs84, utm, project)
    to_wgs = QgsCoordinateTransform(utm, wgs84, project)
    da = QgsDistanceArea()
    da.setSourceCrs(wgs84, project.transformContext())
    da.setEllipsoid("WGS84")

    raw_bufs: List[tuple[QgsGeometry, str]] = []
    for idx, feat in enumerate(features):
        qgeom = _geojson_to_qgs_geom(feat.get("geometry", {}))
        if qgeom.isEmpty():
            continue
        qgeom.transform(to_utm)
        buf = qgeom.buffer(radius_m, 18, Qgis.EndCapStyle.Round, Qgis.JoinStyle.Round, 2.0)
        if not buf.isEmpty():
            name = feat.get("properties", {}).get("name", f"Feature {idx + 1}")
            raw_bufs.append((buf, str(name)))

    out_features: List[Dict[str, Any]] = []
    if dissolve and len(raw_bufs) > 1:
        unioned = QgsGeometry.unaryUnion([g for g, _ in raw_bufs])
        unioned.transform(to_wgs)
        area_km2 = round(da.measureArea(unioned) / 1e6, 2)
        out_features.append(
            {
                "type": "Feature",
                "geometry": json.loads(unioned.asJson(6)),
                "properties": {
                    "id": f"{layer_id}-dissolved",
                    "name": f"{label} (Unified Corridor)",
                    "layer_id": layer_id,
                    "layer_label": label,
                    "color": color,
                    "radius_m": int(radius_m),
                    "source_feature": f"{len(raw_bufs)} dissolved features",
                    "area_sq_km": area_km2,
                    "utm_crs": utm.authid(),
                    "engine": f"QGIS {Qgis.QGIS_VERSION}",
                },
            }
        )
    else:
        for idx, (buf, name) in enumerate(raw_bufs):
            buf.transform(to_wgs)
            area_km2 = round(da.measureArea(buf) / 1e6, 2)
            out_features.append(
                {
                    "type": "Feature",
                    "geometry": json.loads(buf.asJson(6)),
                    "properties": {
                        "id": f"{layer_id}-{idx + 1}",
                        "name": f"{name} ({int(radius_m)}m buffer)",
                        "layer_id": layer_id,
                        "layer_label": label,
                        "color": color,
                        "radius_m": int(radius_m),
                        "source_feature": name,
                        "area_sq_km": area_km2,
                        "utm_crs": utm.authid(),
                        "engine": f"QGIS {Qgis.QGIS_VERSION}",
                    },
                }
            )

    return {"ok": True, "features": out_features, "version": Qgis.QGIS_VERSION, "utm_epsg": utm.authid()}


def handle_voronoi(req: Dict[str, Any], wgs84: QgsCoordinateReferenceSystem, processing) -> Dict[str, Any]:
    features = [f for f in req.get("features", []) if f.get("geometry", {}).get("type") == "Point"]
    if len(features) < 3:
        return {"ok": True, "features": [], "version": Qgis.QGIS_VERSION}
    bbox = req.get("bbox")
    boundary = req.get("boundary_geojson")
    layer_id = str(req.get("layer_id", "voronoi_catchments"))
    label = str(req.get("label", "Voronoi Service Catchments"))
    color = str(req.get("color", "#1D6B52"))

    lat, lon = _ref_lat_lon(features, bbox)
    utm = _utm_crs(lat, lon)
    project = QgsProject.instance()
    to_utm = QgsCoordinateTransform(wgs84, utm, project)
    to_wgs = QgsCoordinateTransform(utm, wgs84, project)
    da = QgsDistanceArea()
    da.setSourceCrs(wgs84, project.transformContext())
    da.setEllipsoid("WGS84")

    pts_layer = _mem_layer_from_features(features, "Point", utm, to_utm)
    res = processing.run(
        "native:voronoipolygons",
        {"INPUT": pts_layer, "BUFFER": 18, "TOLERANCE": 0, "COPY_ATTRIBUTES": True, "OUTPUT": "memory:"},
    )
    vor_layer = res["OUTPUT"]

    clip_geom = None
    if boundary:
        clip_geom = _geojson_to_qgs_geom(boundary)
        if not clip_geom.isEmpty():
            clip_geom.transform(to_utm)
    elif bbox and len(bbox) == 4:
        s, w, n, e = bbox
        clip_geom = QgsGeometry.fromRect(QgsRectangle(w, s, e, n))
        clip_geom.transform(to_utm)

    out_features: List[Dict[str, Any]] = []
    for idx, qf in enumerate(vor_layer.getFeatures()):
        g = QgsGeometry(qf.geometry())
        if clip_geom is not None and not clip_geom.isEmpty():
            g = g.intersection(clip_geom)
        if g.isEmpty():
            continue
        g.transform(to_wgs)
        area_km2 = round(da.measureArea(g) / 1e6, 2)
        name = str(qf["name"] or f"Catchment {idx + 1}")
        out_features.append(
            {
                "type": "Feature",
                "geometry": json.loads(g.asJson(6)),
                "properties": {
                    "id": f"{layer_id}-{idx + 1}",
                    "name": f"{name} Catchment",
                    "layer_id": layer_id,
                    "layer_label": label,
                    "color": color,
                    "area_sq_km": area_km2,
                    "utm_crs": utm.authid(),
                    "engine": f"QGIS {Qgis.QGIS_VERSION} (native:voronoipolygons)",
                },
            }
        )
    return {"ok": True, "features": out_features, "version": Qgis.QGIS_VERSION}


def handle_hex_grid(req: Dict[str, Any], wgs84: QgsCoordinateReferenceSystem, processing) -> Dict[str, Any]:
    features = [f for f in req.get("features", []) if f.get("geometry", {}).get("type") == "Point"]
    bbox = req.get("bbox")
    if not features or not bbox:
        return {"ok": True, "features": [], "version": Qgis.QGIS_VERSION}

    layer_id = str(req.get("layer_id", "hex_grid"))
    label = str(req.get("label", "Hexbin Spatial Density (QGIS)"))

    lat, lon = _ref_lat_lon(features, bbox)
    utm = _utm_crs(lat, lon)
    project = QgsProject.instance()
    to_utm = QgsCoordinateTransform(wgs84, utm, project)
    to_wgs = QgsCoordinateTransform(utm, wgs84, project)

    s, w, n, e = bbox
    rect_utm = to_utm.transformBoundingBox(QgsRectangle(w, s, e, n))
    span_m = max(rect_utm.width(), rect_utm.height())
    hex_size_m = max(600.0, min(4000.0, span_m / 7.5))

    grid_res = processing.run(
        "native:creategrid",
        {
            "TYPE": 4,  # Hexagon
            "EXTENT": f"{rect_utm.xMinimum()},{rect_utm.xMaximum()},{rect_utm.yMinimum()},{rect_utm.yMaximum()} [{utm.authid()}]",
            "HSPACING": hex_size_m,
            "VSPACING": hex_size_m,
            "HOVERLAY": 0,
            "VOVERLAY": 0,
            "CRS": utm,
            "OUTPUT": "memory:",
        },
    )
    pts_layer = _mem_layer_from_features(features, "Point", utm, to_utm)
    cnt_res = processing.run(
        "native:countpointsinpolygon",
        {
            "POLYGONS": grid_res["OUTPUT"],
            "POINTS": pts_layer,
            "FIELD": "NUMPOINTS",
            "OUTPUT": "memory:",
        },
    )
    counted = cnt_res["OUTPUT"]

    raw_cells = []
    max_cnt = 1
    for idx, qf in enumerate(counted.getFeatures()):
        cnt = int(qf["NUMPOINTS"] or 0)
        if cnt <= 0:
            continue
        max_cnt = max(max_cnt, cnt)
        raw_cells.append((idx, QgsGeometry(qf.geometry()), cnt))

    out_features: List[Dict[str, Any]] = []
    for idx, g, cnt in raw_cells:
        g.transform(to_wgs)
        score = round(cnt / max_cnt, 2)
        color = "#B83A2D" if score >= 0.66 else ("#D47A2A" if score >= 0.34 else "#1E5B88")
        out_features.append(
            {
                "type": "Feature",
                "geometry": json.loads(g.asJson(6)),
                "properties": {
                    "id": f"{layer_id}-{idx + 1}",
                    "name": f"Hex Sector #{idx + 1} ({cnt} pts)",
                    "layer_id": layer_id,
                    "layer_label": label,
                    "feature_count": cnt,
                    "density_score": score,
                    "color": color,
                    "hex_size_m": int(hex_size_m),
                    "engine": f"QGIS {Qgis.QGIS_VERSION} (native:creategrid)",
                },
            }
        )
    return {"ok": True, "features": out_features, "version": Qgis.QGIS_VERSION}


def handle_hub_lines(req: Dict[str, Any], wgs84: QgsCoordinateReferenceSystem) -> Dict[str, Any]:
    targets = [f for f in req.get("target_features", []) if f.get("geometry", {}).get("type") == "Point"]
    refs = req.get("reference_features", [])
    if not targets or not refs:
        return {"ok": True, "features": [], "version": Qgis.QGIS_VERSION}

    layer_id = str(req.get("layer_id", "hub_lines"))
    label = str(req.get("label", "Nearest-Facility Hub Lines"))
    color = str(req.get("color", "#D47A2A"))
    bbox = req.get("bbox")

    lat, lon = _ref_lat_lon(targets, bbox)
    utm = _utm_crs(lat, lon)
    project = QgsProject.instance()
    to_utm = QgsCoordinateTransform(wgs84, utm, project)
    to_wgs = QgsCoordinateTransform(utm, wgs84, project)

    ref_geoms = []
    for r in refs:
        rg = _geojson_to_qgs_geom(r.get("geometry", {}))
        if not rg.isEmpty():
            rg.transform(to_utm)
            ref_geoms.append((rg, str(r.get("properties", {}).get("name", "Reference"))))

    out_features: List[Dict[str, Any]] = []
    for idx, t in enumerate(targets):
        tg = _geojson_to_qgs_geom(t.get("geometry", {}))
        if tg.isEmpty():
            continue
        tg.transform(to_utm)
        best_d = float("inf")
        best_line = None
        best_ref_name = "Reference"
        for rg, rname in ref_geoms:
            d = tg.distance(rg)
            if d < best_d:
                best_d = d
                best_line = tg.shortestLine(rg)
                best_ref_name = rname
        if best_line is not None and not best_line.isEmpty():
            best_line.transform(to_wgs)
            tname = str(t.get("properties", {}).get("name", f"Target {idx + 1}"))
            out_features.append(
                {
                    "type": "Feature",
                    "geometry": json.loads(best_line.asJson(6)),
                    "properties": {
                        "id": f"{layer_id}-{idx + 1}",
                        "name": f"{tname} -> {best_ref_name}",
                        "layer_id": layer_id,
                        "layer_label": label,
                        "distance_m": round(best_d, 1),
                        "nearest_ref": best_ref_name,
                        "color": color,
                        "engine": f"QGIS {Qgis.QGIS_VERSION} (shortestLine UTM)",
                    },
                }
            )
    return {"ok": True, "features": out_features, "version": Qgis.QGIS_VERSION}


def handle_clip(req: Dict[str, Any], wgs84: QgsCoordinateReferenceSystem) -> Dict[str, Any]:
    features = req.get("features", [])
    boundary = req.get("boundary_geojson")
    if not boundary or not features:
        return {"ok": True, "features": features, "version": Qgis.QGIS_VERSION}
    bgeom = _geojson_to_qgs_geom(boundary)
    if bgeom.isEmpty():
        return {"ok": True, "features": features, "version": Qgis.QGIS_VERSION}

    clipped: List[Dict[str, Any]] = []
    for f in features:
        g = _geojson_to_qgs_geom(f.get("geometry", {}))
        if g.isEmpty():
            continue
        if f.get("geometry", {}).get("type") == "Point":
            if bgeom.contains(g) or bgeom.intersects(g):
                clipped.append(f)
        else:
            cg = g.intersection(bgeom)
            if not cg.isEmpty():
                nf = dict(f)
                nf["geometry"] = json.loads(cg.asJson(6))
                clipped.append(nf)
    return {"ok": True, "features": clipped, "version": Qgis.QGIS_VERSION}


def handle_isochrone(req: Dict[str, Any], wgs84: QgsCoordinateReferenceSystem, processing) -> Dict[str, Any]:
    points = [f for f in req.get("features", []) if f.get("geometry", {}).get("type") == "Point"][:12]
    roads = [f for f in req.get("roads", []) if f.get("geometry", {}).get("type") in ("LineString", "MultiLineString")]
    minutes = int(req.get("travel_minutes", 10))
    mode = str(req.get("travel_mode", "walk")).lower()
    speed_kmh = 5.0 if mode == "walk" else 30.0
    travel_m = (speed_kmh * 1000.0 / 60.0) * minutes
    layer_id = str(req.get("layer_id", "isochrone"))
    label = str(req.get("label", f"{minutes}-min {mode.title()} Service Area"))
    color = str(req.get("color", "#1E5B88"))
    bbox = req.get("bbox")

    if not points:
        return {"ok": True, "features": [], "version": Qgis.QGIS_VERSION}

    lat, lon = _ref_lat_lon(points, bbox)
    utm = _utm_crs(lat, lon)
    project = QgsProject.instance()
    to_utm = QgsCoordinateTransform(wgs84, utm, project)
    to_wgs = QgsCoordinateTransform(utm, wgs84, project)
    da = QgsDistanceArea()
    da.setSourceCrs(wgs84, project.transformContext())
    da.setEllipsoid("WGS84")

    if roads:
        try:
            road_layer = _mem_layer_from_features(roads, "LineString", utm, to_utm)
            geoms = []
            for p in points[:6]:
                lon_p, lat_p = p["geometry"]["coordinates"]
                pt_utm = to_utm.transform(QgsPointXY(float(lon_p), float(lat_p)))
                res = processing.run(
                    "native:serviceareafrompoint",
                    {
                        "INPUT": road_layer,
                        "STRATEGY": 0,  # Shortest (meters)
                        "TRAVEL_COST2": travel_m,
                        "START_POINT": f"{pt_utm.x()},{pt_utm.y()} [{utm.authid()}]",
                        "OUTPUT_LINES": "memory:",
                    },
                )
                out_lyr = res["OUTPUT_LINES"]
                for qf in out_lyr.getFeatures():
                    g = QgsGeometry(qf.geometry())
                    if not g.isEmpty():
                        geoms.append(g.buffer(120.0, 8, Qgis.EndCapStyle.Round, Qgis.JoinStyle.Round, 2.0))
            if geoms:
                unioned = QgsGeometry.unaryUnion(geoms)
                unioned.transform(to_wgs)
                area_km2 = round(da.measureArea(unioned) / 1e6, 2)
                return {
                    "ok": True,
                    "features": [
                        {
                            "type": "Feature",
                            "geometry": json.loads(unioned.asJson(6)),
                            "properties": {
                                "id": f"{layer_id}-network",
                                "name": f"{label} (Road Network)",
                                "layer_id": layer_id,
                                "layer_label": label,
                                "color": color,
                                "travel_minutes": minutes,
                                "travel_mode": mode,
                                "area_sq_km": area_km2,
                                "engine": f"QGIS {Qgis.QGIS_VERSION} (native:serviceareafrompoint)",
                            },
                        }
                    ],
                    "version": Qgis.QGIS_VERSION,
                }
        except Exception:
            pass

    # Metric network-detour fallback (0.78x straight-line urban street factor)
    eff_r = travel_m * 0.78
    geoms = []
    for p in points:
        g = _geojson_to_qgs_geom(p["geometry"])
        g.transform(to_utm)
        geoms.append(g.buffer(eff_r, 18, Qgis.EndCapStyle.Round, Qgis.JoinStyle.Round, 2.0))
    unioned = QgsGeometry.unaryUnion(geoms)
    unioned.transform(to_wgs)
    area_km2 = round(da.measureArea(unioned) / 1e6, 2)
    return {
        "ok": True,
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(unioned.asJson(6)),
                "properties": {
                    "id": f"{layer_id}-utm",
                    "name": f"{label} (Urban Detour Model)",
                    "layer_id": layer_id,
                    "layer_label": label,
                    "color": color,
                    "travel_minutes": minutes,
                    "travel_mode": mode,
                    "area_sq_km": area_km2,
                    "engine": f"QGIS {Qgis.QGIS_VERSION} (UTM Service Area)",
                },
            }
        ],
        "version": Qgis.QGIS_VERSION,
    }


def handle_terrain_flood(req: Dict[str, Any], wgs84: QgsCoordinateReferenceSystem, merc: QgsCoordinateReferenceSystem, processing) -> Dict[str, Any]:
    """Hydrologically connected DEM flood propagation (HAND + priority flood) + GDAL polygonize."""
    dem_info = req.get("dem_info")
    river_features = req.get("river_features", [])
    target_features = req.get("target_features", [])
    flood_rise_m = float(req.get("flood_rise_m", 3.0))
    max_dist_m = float(req.get("max_distance_m", 3500.0))
    bbox = req.get("bbox")
    if not dem_info or not river_features:
        return {"ok": False, "error": "Missing DEM or river features"}

    x_min, x_max = int(dem_info["x_min"]), int(dem_info["x_max"])
    y_min, y_max = int(dem_info["y_min"]), int(dem_info["y_max"])
    cols_t = x_max - x_min + 1
    rows_t = y_max - y_min + 1
    W, H = cols_t * 256, rows_t * 256
    elev = np.full((H, W), np.nan, dtype=np.float32)

    for t in dem_info.get("tiles", []):
        ds = gdal.Open(t["path"])
        if ds is None:
            continue
        arr = ds.ReadAsArray().astype(np.float32)
        if arr.ndim != 3 or arr.shape[0] < 3:
            continue
        tile_e = (arr[0] * 256.0 + arr[1] + arr[2] / 256.0) - 32768.0
        ox = (int(t["x"]) - x_min) * 256
        oy = (int(t["y"]) - y_min) * 256
        elev[oy : oy + 256, ox : ox + 256] = tile_e

    if np.all(np.isnan(elev)):
        return {"ok": False, "error": "Empty DEM mosaic"}

    # Downsample 2x if mosaic is huge (>768px) to keep flood-fill & polygonize <120ms
    stride = 2 if max(H, W) > 768 else 1
    if stride > 1:
        elev = elev[::stride, ::stride]
        H, W = elev.shape

    xmin, ymin, xmax, ymax = [float(v) for v in dem_info["merc_bounds"]]
    px_w = (xmax - xmin) / W
    px_h = (ymax - ymin) / H

    project = QgsProject.instance()
    to_merc = QgsCoordinateTransform(wgs84, merc, project)
    to_wgs = QgsCoordinateTransform(merc, wgs84, project)

    # Rasterize river centerlines onto DEM grid
    river_mask = np.zeros((H, W), dtype=np.uint8)
    seed_pts: List[tuple[int, int]] = []

    def _merc_to_rc(mx: float, my: float) -> tuple[int, int]:
        c = int((mx - xmin) / px_w)
        r = int((ymax - my) / px_h)
        return r, c

    def _draw_segment(r0: int, c0: int, r1: int, c1: int) -> None:
        steps = max(abs(r1 - r0), abs(c1 - c0), 1)
        for s in range(steps + 1):
            rr = int(round(r0 + (r1 - r0) * s / steps))
            cc = int(round(c0 + (c1 - c0) * s / steps))
            if 0 <= rr < H and 0 <= cc < W and not np.isnan(elev[rr, cc]):
                if river_mask[rr, cc] == 0:
                    river_mask[rr, cc] = 1
                    seed_pts.append((rr, cc))

    for feat in river_features:
        g = feat.get("geometry", {})
        gt = g.get("type")
        lines = [g["coordinates"]] if gt == "LineString" else (g["coordinates"] if gt == "MultiLineString" else [])
        for line in lines:
            prev_rc = None
            for pt in line:
                mp = to_merc.transform(QgsPointXY(float(pt[0]), float(pt[1])))
                rc = _merc_to_rc(mp.x(), mp.y())
                if prev_rc is not None:
                    _draw_segment(prev_rc[0], prev_rc[1], rc[0], rc[1])
                prev_rc = rc

    if not seed_pts:
        return {"ok": False, "error": "No river pixels intersected DEM"}

    # Estimate local channel floor elevation (3x3 min around each river pixel to ignore bridge decks)
    water_surface = np.full((H, W), -9999.0, dtype=np.float32)
    dist_px = np.full((H, W), 1e9, dtype=np.float32)
    lat_ref, _ = _ref_lat_lon(river_features, bbox)
    meter_per_px = px_w * max(0.2, math.cos(math.radians(lat_ref)))
    max_steps = max(5.0, max_dist_m / max(1.0, meter_per_px))

    # Multi-source priority flood propagation from riverbed pixels
    # Water spreads to 8-neighbors whenever ground elevation <= local water_surface AND within max_dist_m
    pq: List[tuple[float, int, int, float]] = []
    for r, c in seed_pts:
        r0, r1 = max(0, r - 1), min(H, r + 2)
        c0, c1 = max(0, c - 1), min(W, c + 2)
        bed_z = float(np.nanmin(elev[r0:r1, c0:c1]))
        ws = bed_z + flood_rise_m
        if ws > water_surface[r, c]:
            water_surface[r, c] = ws
            dist_px[r, c] = 0.0
            heapq.heappush(pq, (0.0, r, c, ws))

    neighbors = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0), (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]
    # Gentle hydraulic slope attenuation (~0.15m per km away from channel)
    slope_per_px = (0.15 / 1000.0) * meter_per_px

    while pq:
        d, r, c, ws = heapq.heappop(pq)
        if d > dist_px[r, c] + 1e-3:
            continue
        for dr, dc, step_cost in neighbors:
            nr, nc = r + dr, c + dc
            if not (0 <= nr < H and 0 <= nc < W):
                continue
            nd = d + step_cost
            if nd > max_steps:
                continue
            z = float(elev[nr, nc])
            if math.isnan(z):
                continue
            nws = ws - slope_per_px * step_cost
            # Floodwater only enters connected terrain lower than the local water surface!
            if z <= nws and (nws > water_surface[nr, nc] + 0.05 or nd < dist_px[nr, nc] - 0.5):
                if nws > water_surface[nr, nc]:
                    water_surface[nr, nc] = nws
                if nd < dist_px[nr, nc]:
                    dist_px[nr, nc] = nd
                    heapq.heappush(pq, (nd, nr, nc, nws))

    raw_depth = np.where(water_surface > -9000.0, np.maximum(0.0, water_surface - elev), 0.0).astype(np.float32)

    # Fast separable box-blur (3 passes of 7x7 ≈ Gaussian sigma ~3.5 px) to eliminate 30m DEM speckle
    # and produce smooth, continuous cartographic flood contours
    def _smooth_2d(arr: np.ndarray, radius: int = 3, passes: int = 3) -> np.ndarray:
        out = arr.copy()
        k = 2 * radius + 1
        for _ in range(passes):
            # Horizontal pass
            pad_h = np.pad(out, ((0, 0), (radius, radius)), mode="edge")
            cs_h = np.cumsum(pad_h, axis=1, dtype=np.float64)
            cs_h = np.pad(cs_h, ((0, 0), (1, 0)), mode="constant", constant_values=0.0)
            out = ((cs_h[:, k:] - cs_h[:, :-k]) / k).astype(np.float32)
            # Vertical pass
            pad_v = np.pad(out, ((radius, radius), (0, 0)), mode="edge")
            cs_v = np.cumsum(pad_v, axis=0, dtype=np.float64)
            cs_v = np.pad(cs_v, ((1, 0), (0, 0)), mode="constant", constant_values=0.0)
            out = ((cs_v[k:, :] - cs_v[:-k, :]) / k).astype(np.float32)
        return out

    depth = _smooth_2d(raw_depth, radius=3, passes=3)

    # Thresholds for 3 hydrological inundation depth tiers: 1=Low/Shallow, 2=Moderate, 3=High/Severe
    t_low = 0.20
    t_mod = round(max(0.8, flood_rise_m * 0.35), 1)
    t_sev = round(max(1.8, flood_rise_m * 0.68), 1)

    da = QgsDistanceArea()
    da.setSourceCrs(wgs84, project.transformContext())
    da.setEllipsoid("WGS84")

    tier_meta = {
        3: ("High Flood Risk", "#C0392B", f"Deep water (> {t_sev:.1f} m)"),
        2: ("Moderate Flood Risk", "#D97724", f"Waist-to-chest deep ({t_mod:.1f}–{t_sev:.1f} m)"),
        1: ("Low / Shallow Flood Risk", "#E6B422", f"Ankle-to-knee deep ({t_low:.1f}–{t_mod:.1f} m)"),
    }
    tier_thresholds = {1: t_low, 2: t_mod, 3: t_sev}

    flood_features: List[Dict[str, Any]] = []
    total_flood_km2 = 0.0

    # Clip to city bbox (+small pad) so out-of-view tile fringes stay tidy
    clip_merc = None
    if bbox and len(bbox) == 4:
        bs, bw, bn, be = bbox
        r_clip = to_merc.transformBoundingBox(QgsRectangle(bw, bs, be, bn))
        r_clip.scale(1.06)
        clip_merc = QgsGeometry.fromRect(r_clip)

    # In-process GDAL C++ Polygonize for each cumulative contour envelope (drawn bottom-to-top: 1 -> 2 -> 3)
    # Using cumulative smooth envelopes eliminates jagged seams and speckled islands between tiers!
    from osgeo import ogr

    mem_drv = gdal.GetDriverByName("MEM")
    ogr_drv = ogr.GetDriverByName("Memory")
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(3857)
    srs_wkt = srs.ExportToWkt()

    min_island_m2 = 80_000.0   # drop noisy speckles < 0.08 sq km
    min_hole_m2 = 120_000.0    # fill tiny dry pinholes < 0.12 sq km

    env_areas_km2: Dict[int, float] = {1: 0.0, 2: 0.0, 3: 0.0}
    env_geoms_wgs: Dict[int, QgsGeometry] = {}

    for tv in (1, 2, 3):
        mask = (depth >= tier_thresholds[tv]).astype(np.uint8)
        if not np.any(mask):
            continue
        out_ds = mem_drv.Create("", W, H, 1, gdal.GDT_Byte)
        out_ds.SetGeoTransform((xmin, px_w, 0.0, ymax, 0.0, -px_h))
        out_ds.SetProjection(srs_wkt)
        band = out_ds.GetRasterBand(1)
        band.WriteArray(mask)
        band.SetNoDataValue(0)

        ogr_ds = ogr_drv.CreateDataSource(f"flood_mem_{tv}")
        ogr_layer = ogr_ds.CreateLayer(f"flood_{tv}", srs=srs, geom_type=ogr.wkbPolygon)
        ogr_layer.CreateField(ogr.FieldDefn("val", ogr.OFTInteger))
        gdal.Polygonize(band, band.GetMaskBand(), ogr_layer, 0, ["8CONNECTED=8"])

        geoms: List[QgsGeometry] = []
        for ofeat in ogr_layer:
            if int(ofeat.GetField("val") or 0) == 1:
                ogeom = ofeat.GetGeometryRef()
                if ogeom is not None and ogeom.GetArea() >= min_island_m2:
                    qg = QgsGeometry.fromWkt(ogeom.ExportToWkt())
                    if not qg.isEmpty():
                        geoms.append(qg)
        ogr_ds = None
        out_ds = None

        if not geoms:
            continue
        merged = QgsGeometry.unaryUnion(geoms)
        # Fill tiny interior pinholes, then simplify & Chaikin-smooth for clean organic contours
        merged = merged.removeInteriorRings(min_hole_m2)
        if clip_merc is not None:
            merged = merged.intersection(clip_merc)
        merged = merged.simplify(px_w * 2.2)
        merged = merged.smooth(3, 0.25)
        merged = merged.simplify(px_w * 1.0)
        if merged.isEmpty():
            continue
        merged.transform(to_wgs)
        env_geoms_wgs[tv] = merged
        env_areas_km2[tv] = round(da.measureArea(merged) / 1e6, 2)

    # Total inundated footprint is the outer Low/Shallow envelope (or max available envelope)
    total_flood_km2 = max(env_areas_km2.values()) if env_areas_km2 else 0.0

    for tv in (1, 2, 3):
        merged = env_geoms_wgs.get(tv)
        if merged is None:
            continue
        # Exclusive band area (so legend/inspector shows each risk band's own area)
        higher_area = env_areas_km2.get(tv + 1, 0.0) if tv < 3 else 0.0
        band_area_km2 = round(max(0.0, env_areas_km2[tv] - higher_area), 2)
        t_label, t_color, t_desc = tier_meta[tv]
        flood_features.append(
            {
                "type": "Feature",
                "geometry": json.loads(merged.asJson(5)),
                "properties": {
                    "id": f"terrain_flood-tier-{tv}",
                    "name": t_label,
                    "layer_id": "terrain_flood",
                    "layer_label": f"Flood Risk Zones (+{flood_rise_m:.0f}m river rise)",
                    "flood_tier": tv,
                    "depth_range": t_desc,
                    "area_sq_km": band_area_km2,
                    "cumulative_area_sq_km": env_areas_km2[tv],
                    "color": t_color,
                    "flood_rise_m": flood_rise_m,
                    "engine": f"QGIS {Qgis.QGIS_VERSION} (Smoothed DEM HAND + GDAL)",
                },
            }
        )

    # Enrich target point facilities (hospitals/shelters) with exact DEM elevation & predicted flood depth!
    enriched_targets: List[Dict[str, Any]] = []
    flooded_count = 0
    for feat in target_features:
        g = feat.get("geometry", {})
        if g.get("type") != "Point":
            enriched_targets.append(feat)
            continue
        lon_p, lat_p = float(g["coordinates"][0]), float(g["coordinates"][1])
        mp = to_merc.transform(QgsPointXY(lon_p, lat_p))
        r, c = _merc_to_rc(mp.x(), mp.y())
        props = dict(feat.get("properties", {}))
        if 0 <= r < H and 0 <= c < W and not np.isnan(elev[r, c]):
            gz = round(float(elev[r, c]), 1)
            fd = round(float(depth[r, c]), 2)
            ws = float(water_surface[r, c])
            props["ground_elevation_m"] = gz
            props["flood_depth_m"] = fd
            if ws > -9000.0:
                props["height_above_river_m"] = round(gz - (ws - flood_rise_m), 1)
            if fd >= t_sev:
                props["flood_risk_tier"] = f"High Risk ({fd} m)"
                props["within_radius"] = True
                props["risk_or_coverage"] = "Inside Zone"
                flooded_count += 1
            elif fd >= t_mod:
                props["flood_risk_tier"] = f"Moderate Risk ({fd} m)"
                props["within_radius"] = True
                props["risk_or_coverage"] = "Inside Zone"
                flooded_count += 1
            elif fd >= t_low:
                props["flood_risk_tier"] = f"Low Risk ({fd} m)"
                props["within_radius"] = True
                props["risk_or_coverage"] = "Inside Zone"
                flooded_count += 1
            else:
                props["flood_risk_tier"] = "Safe (High Ground)"
                props["within_radius"] = False
                props["risk_or_coverage"] = "Outside Zone"
        enriched_targets.append({"type": "Feature", "geometry": g, "properties": props})

    valid_elev = elev[~np.isnan(elev)]
    return {
        "ok": True,
        "flood_features": flood_features,
        "enriched_targets": enriched_targets,
        "stats": {
            "flooded_area_sq_km": round(total_flood_km2, 2),
            "flood_rise_m": flood_rise_m,
            "dem_min_m": round(float(valid_elev.min()), 1),
            "dem_max_m": round(float(valid_elev.max()), 1),
            "facilities_at_risk": flooded_count,
            "facilities_evaluated": len([f for f in target_features if f.get("geometry", {}).get("type") == "Point"]),
        },
        "version": Qgis.QGIS_VERSION,
    }


def _style_layer(vlayer: QgsVectorLayer, geom_type: str, color: str, layer_id: str) -> None:
    gt = geom_type.lower()
    if "polygon" in gt:
        is_solid = layer_id in ("density_grid", "hex_grid", "voronoi_catchments")
        sym = QgsFillSymbol.createSimple(
            {
                "color": _hex_to_rgba(color, 65 if is_solid else 40),
                "outline_color": _hex_to_rgba(color, 235),
                "outline_style": "solid" if is_solid else "dash",
                "outline_width": "0.55",
            }
        )
    elif "line" in gt:
        sym = QgsLineSymbol.createSimple(
            {
                "line_color": _hex_to_rgba(color, 255),
                "line_style": "dash" if layer_id == "hub_lines" else "solid",
                "line_width": "0.65" if layer_id == "hub_lines" else "1.0",
            }
        )
    else:
        sym = QgsMarkerSymbol.createSimple(
            {
                "name": "circle",
                "color": _hex_to_rgba(color, 255),
                "outline_color": "246,244,239,255",
                "outline_width": "0.45",
                "size": "3.2",
            }
        )
    if vlayer.renderer() is not None and sym is not None:
        vlayer.renderer().setSymbol(sym)


def handle_render_png(req: Dict[str, Any], wgs84: QgsCoordinateReferenceSystem, merc: QgsCoordinateReferenceSystem) -> Dict[str, Any]:
    width = int(req.get("width", 1600))
    height = int(req.get("height", 1000))
    bbox = req.get("bbox", [20.215, 85.755, 20.365, 85.915])
    title = str(req.get("title", "CartoQuery Plate"))
    subtitle = str(req.get("subtitle", ""))
    city_label = str(req.get("city_label", ""))
    layers_meta = req.get("layers", [])
    features_by_layer = req.get("features_by_layer", {})
    analytics = req.get("analytics", {})

    project = QgsProject.instance()
    to_merc = QgsCoordinateTransform(wgs84, merc, project)

    south, west, north, east = [float(x) for x in bbox]
    rect = QgsRectangle(west, south, east, north)
    rect_merc = to_merc.transformBoundingBox(rect)
    rect_merc.scale(1.12)

    map_x, map_y, map_w, map_h = 56, 128, 1120, 776
    side_x, side_w = 1204, 340

    image = QImage(QSize(width, height), QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("#F6F4EF"))

    with tempfile.TemporaryDirectory(prefix="cq_render_") as tmpdir:
        def _rank(lmeta: Dict[str, Any]) -> int:
            gt = str(lmeta.get("geometry_type", "")).lower()
            if "point" in gt:
                return 0
            if "line" in gt:
                return 1
            return 2

        render_layers = []
        for lmeta in sorted(layers_meta, key=_rank):
            lid = lmeta["id"]
            feats = features_by_layer.get(lid, [])
            if not feats:
                continue
            gj_path = os.path.join(tmpdir, f"{lid}.geojson")
            with open(gj_path, "w", encoding="utf-8") as fh:
                json.dump({"type": "FeatureCollection", "features": feats}, fh)
            vlayer = QgsVectorLayer(gj_path, lmeta["label"], "ogr")
            if vlayer.isValid():
                _style_layer(vlayer, lmeta.get("geometry_type", "Point"), lmeta.get("color", "#1E5B88"), lid)
                render_layers.append(vlayer)

        osm_uri = "type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0"
        osm_layer = QgsRasterLayer(osm_uri, "OpenStreetMap", "wms")
        if osm_layer.isValid():
            osm_layer.setOpacity(0.75)
            render_layers.append(osm_layer)

        settings = QgsMapSettings()
        settings.setDestinationCrs(merc)
        settings.setLayers(render_layers)
        settings.setBackgroundColor(QColor("#FCFBF8"))
        settings.setOutputSize(QSize(map_w, map_h))
        settings.setOutputDpi(96)
        settings.setExtent(rect_merc)

        map_img = QImage(QSize(map_w, map_h), QImage.Format_ARGB32_Premultiplied)
        map_img.fill(QColor("#FCFBF8"))
        map_painter = QPainter(map_img)
        job = QgsMapRendererCustomPainterJob(settings, map_painter)
        job.start()
        job.waitForFinished()
        map_painter.end()

        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)

        painter.setPen(QPen(QColor("#141413"), 2))
        painter.drawRect(24, 24, width - 48, height - 48)
        painter.setPen(QPen(QColor("#D4CEC2"), 1))
        painter.drawRect(32, 32, width - 64, height - 64)

        painter.setPen(QColor("#141413"))
        painter.setFont(QFont("IBM Plex Mono", 11, QFont.Bold))
        painter.drawText(56, 62, f"CARTOQUERY · QGIS {Qgis.QGIS_VERSION} NATIVE PLATE")
        painter.setPen(QColor("#5F5E5D"))
        painter.setFont(QFont("IBM Plex Mono", 10))
        utm_txt = analytics.get("utm_epsg", "UTM")
        painter.drawText(56, 82, f"ENGINE: EMBEDDED PYQGIS PROCESSING   |   LOCAL PROJECTION: {utm_txt}")
        painter.setPen(QColor("#1E5B88"))
        painter.setFont(QFont("IBM Plex Mono", 11, QFont.Bold))
        painter.drawText(side_x, 62, city_label.upper()[:34])

        painter.setPen(QPen(QColor("#141413"), 1.5))
        painter.drawLine(56, 102, width - 56, 102)

        painter.drawImage(map_x, map_y, map_img)
        painter.setPen(QPen(QColor("#141413"), 1.2))
        painter.drawRect(map_x, map_y, map_w, map_h)

        cur_y = 148
        painter.setPen(QColor("#141413"))
        painter.setFont(QFont("Georgia", 20, QFont.Bold))
        painter.drawText(QRectF(side_x, cur_y - 24, side_w, 90), Qt.TextWordWrap, title)
        cur_y += 74

        painter.setPen(QColor("#5F5E5D"))
        painter.setFont(QFont("Helvetica", 11))
        painter.drawText(QRectF(side_x, cur_y, side_w, 72), Qt.TextWordWrap, subtitle)
        cur_y += 76

        painter.setPen(QPen(QColor("#D4CEC2"), 1))
        painter.drawLine(side_x, cur_y, side_x + side_w, cur_y)
        cur_y += 28

        painter.setPen(QColor("#141413"))
        painter.setFont(QFont("IBM Plex Mono", 10, QFont.Bold))
        painter.drawText(side_x, cur_y, "LAYER STACK (QGIS SYMBOLOGY)")
        cur_y += 24

        for lmeta in layers_meta[:9]:
            col = QColor(lmeta.get("color", "#1E5B88"))
            gt = str(lmeta.get("geometry_type", "")).lower()
            if "line" in gt:
                painter.fillRect(side_x, cur_y - 6, 16, 3, col)
            elif "polygon" in gt:
                fill_c = QColor(col)
                fill_c.setAlpha(60)
                painter.fillRect(side_x, cur_y - 11, 14, 12, fill_c)
                painter.setPen(QPen(col, 1.5))
                painter.drawRect(side_x, cur_y - 11, 14, 12)
            else:
                painter.setBrush(col)
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(side_x + 2, cur_y - 9, 10, 10)
            painter.setPen(QColor("#141413"))
            painter.setFont(QFont("Helvetica", 11))
            painter.drawText(side_x + 24, cur_y, f"{lmeta['label']} ({lmeta['feature_count']})"[:38])
            cur_y += 24

        cur_y += 14
        painter.setPen(QPen(QColor("#D4CEC2"), 1))
        painter.drawLine(side_x, cur_y, side_x + side_w, cur_y)
        cur_y += 26

        painter.setPen(QColor("#141413"))
        painter.setFont(QFont("IBM Plex Mono", 10, QFont.Bold))
        painter.drawText(side_x, cur_y, "QGIS GEOMETRIC SUMMARY")
        cur_y += 22

        painter.setFont(QFont("IBM Plex Mono", 10))
        painter.setPen(QColor("#2E2D2A"))
        stats_lines = [
            f"TOTAL FEATURES : {analytics.get('total_features', 0)}",
            f"BUFFER RADIUS  : {analytics.get('buffer_radius_m') or 0} m",
            f"BUFFER AREA    : {analytics.get('buffer_area_sq_km', 0)} sq km",
        ]
        prox = analytics.get("proximity")
        if prox:
            stats_lines.append(
                f"INSIDE ZONE    : {prox['within_radius_count']}/{prox['evaluated_features']} ({prox['coverage_pct']}%)"
            )
            stats_lines.append(f"MEAN DISTANCE  : {prox['mean_distance_m']} m")
        for line in stats_lines:
            painter.drawText(side_x, cur_y, line)
            cur_y += 20

        painter.setPen(QColor("#5F5E5D"))
        painter.setFont(QFont("IBM Plex Mono", 9))
        painter.drawText(56, height - 46, f"CartoQuery Embedded QGIS {Qgis.QGIS_VERSION} Processing | OpenStreetMap")
        painter.end()

    qbuf = QBuffer()
    qbuf.open(QIODevice.WriteOnly)
    image.save(qbuf, "PNG")
    b64 = base64.b64encode(bytes(qbuf.data())).decode("ascii")
    return {"ok": True, "png_b64": b64, "version": Qgis.QGIS_VERSION}


def main() -> None:
    QgsApplication.setPrefixPath("/Applications/QGIS-LTR.app/Contents/MacOS", True)
    QgsApplication.setPluginPath("/Applications/QGIS-LTR.app/Contents/PlugIns/qgis")
    qgs = QgsApplication([], False)
    qgs.initQgis()

    import processing
    from processing.core.Processing import Processing

    Processing.initialize()

    wgs84 = QgsCoordinateReferenceSystem("EPSG:4326")
    merc = QgsCoordinateReferenceSystem("EPSG:3857")

    sys.stdout.write(json.dumps({"ready": True, "version": Qgis.QGIS_VERSION}) + "\n")
    sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            cmd = req.get("cmd")
            if cmd == "buffer":
                res = handle_buffer(req, wgs84)
            elif cmd == "voronoi":
                res = handle_voronoi(req, wgs84, processing)
            elif cmd == "hex_grid":
                res = handle_hex_grid(req, wgs84, processing)
            elif cmd == "hub_lines":
                res = handle_hub_lines(req, wgs84)
            elif cmd == "clip":
                res = handle_clip(req, wgs84)
            elif cmd == "isochrone":
                res = handle_isochrone(req, wgs84, processing)
            elif cmd == "terrain_flood":
                res = handle_terrain_flood(req, wgs84, merc, processing)
            elif cmd == "render_png":
                res = handle_render_png(req, wgs84, merc)
            elif cmd == "ping":
                res = {"ok": True, "version": Qgis.QGIS_VERSION}
            else:
                res = {"ok": False, "error": f"Unknown cmd: {cmd}"}
        except Exception as exc:
            res = {"ok": False, "error": str(exc)}
        sys.stdout.write(json.dumps(res) + "\n")
        sys.stdout.flush()

    qgs.exitQgis()


if __name__ == "__main__":
    main()
