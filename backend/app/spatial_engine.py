from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Exact great-circle distance in meters between two WGS84 points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def point_to_segment_distance_m(
    lat: float, lon: float, lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Minimum distance in meters from a point to a line segment using local equirectangular projection."""
    cos_lat = math.cos(math.radians(lat))
    px, py = lon * cos_lat, lat
    ax, ay = lon1 * cos_lat, lat1
    bx, by = lon2 * cos_lat, lat2
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom < 1e-12:
        return haversine_m(lat, lon, lat1, lon1)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    proj_lat = lat1 + t * (lat2 - lat1)
    proj_lon = lon1 + t * (lon2 - lon1)
    return haversine_m(lat, lon, proj_lat, proj_lon)


def geodesic_circle_coords(lat: float, lon: float, radius_m: float, segments: int = 36) -> List[List[float]]:
    """Generate a closed GeoJSON Polygon ring representing a geodesic buffer of radius_m."""
    lat_rad = math.radians(lat)
    d_lat = (radius_m / EARTH_RADIUS_M) * (180.0 / math.pi)
    d_lon = d_lat / max(0.15, math.cos(lat_rad))
    ring: List[List[float]] = []
    for i in range(segments + 1):
        theta = 2.0 * math.pi * (i / segments)
        p_lat = lat + d_lat * math.sin(theta)
        p_lon = lon + d_lon * math.cos(theta)
        ring.append([round(p_lon, 6), round(p_lat, 6)])
    return ring


def buffer_linestring_coords(coords: List[List[float]], radius_m: float) -> List[List[float]]:
    """Build a smooth corridor polygon around a LineString (lon, lat pairs)."""
    if len(coords) < 2:
        lon, lat = coords[0]
        return geodesic_circle_coords(lat, lon, radius_m)

    left_side: List[List[float]] = []
    right_side: List[List[float]] = []

    for i, (lon, lat) in enumerate(coords):
        if i == 0:
            dlon = coords[1][0] - lon
            dlat = coords[1][1] - lat
        elif i == len(coords) - 1:
            dlon = lon - coords[i - 1][0]
            dlat = lat - coords[i - 1][1]
        else:
            dlon = coords[i + 1][0] - coords[i - 1][0]
            dlat = coords[i + 1][1] - coords[i - 1][1]

        cos_lat = max(0.15, math.cos(math.radians(lat)))
        nx = -dlat
        ny = dlon * cos_lat
        norm = math.hypot(nx, ny) or 1.0
        nx /= norm
        ny /= norm

        deg_lat = (radius_m / EARTH_RADIUS_M) * (180.0 / math.pi)
        deg_lon = deg_lat / cos_lat

        left_side.append([round(lon + nx * deg_lon, 6), round(lat + ny * deg_lat, 6)])
        right_side.append([round(lon - nx * deg_lon, 6), round(lat - ny * deg_lat, 6)])

    ring = left_side + list(reversed(right_side)) + [left_side[0]]
    return ring


def min_distance_to_reference_m(pt_lat: float, pt_lon: float, ref_features: List[Dict[str, Any]]) -> Tuple[float, str]:
    """Compute shortest distance from a point to any Point or LineString feature in ref_features."""
    best_dist = float("inf")
    best_name = "Unknown"
    for feat in ref_features:
        geom = feat.get("geometry", {})
        gtype = geom.get("type")
        name = feat.get("properties", {}).get("name", "Feature")
        if gtype == "Point":
            rlon, rlat = geom["coordinates"]
            d = haversine_m(pt_lat, pt_lon, rlat, rlon)
            if d < best_dist:
                best_dist = d
                best_name = name
        elif gtype == "LineString":
            pts = geom["coordinates"]
            for i in range(len(pts) - 1):
                d = point_to_segment_distance_m(pt_lat, pt_lon, pts[i][1], pts[i][0], pts[i + 1][1], pts[i + 1][0])
                if d < best_dist:
                    best_dist = d
                    best_name = name
        elif gtype == "MultiLineString":
            for part in geom["coordinates"]:
                for i in range(len(part) - 1):
                    d = point_to_segment_distance_m(pt_lat, pt_lon, part[i][1], part[i][0], part[i + 1][1], part[i + 1][0])
                    if d < best_dist:
                        best_dist = d
                        best_name = name
    return best_dist, best_name


def compute_buffers(
    features: List[Dict[str, Any]],
    radius_m: int,
    layer_id: str,
    label: str,
    color: str,
) -> List[Dict[str, Any]]:
    buffers: List[Dict[str, Any]] = []
    for idx, feat in enumerate(features):
        geom = feat.get("geometry", {})
        gtype = geom.get("type")
        props = feat.get("properties", {})
        name = props.get("name", f"Feature {idx + 1}")
        if gtype == "Point":
            lon, lat = geom["coordinates"]
            ring = geodesic_circle_coords(lat, lon, radius_m)
            poly_geom = {"type": "Polygon", "coordinates": [ring]}
            area_est = round(math.pi * (radius_m / 1000.0) ** 2, 2)
        elif gtype == "LineString":
            ring = buffer_linestring_coords(geom["coordinates"], radius_m)
            poly_geom = {"type": "Polygon", "coordinates": [ring]}
            area_est = round((radius_m * 2 / 1000.0) * max(1.0, len(geom["coordinates"]) * 0.4), 2)
        elif gtype == "MultiLineString":
            rings = [[buffer_linestring_coords(part, radius_m)] for part in geom["coordinates"] if len(part) >= 2]
            if not rings:
                continue
            poly_geom = {"type": "MultiPolygon", "coordinates": rings}
            total_pts = sum(len(part) for part in geom["coordinates"])
            area_est = round((radius_m * 2 / 1000.0) * max(1.0, total_pts * 0.4), 2)
        else:
            continue
        buffers.append(
            {
                "type": "Feature",
                "geometry": poly_geom,
                "properties": {
                    "id": f"{layer_id}-{idx + 1}",
                    "name": f"{name} ({radius_m}m buffer)",
                    "layer_id": layer_id,
                    "layer_label": label,
                    "color": color,
                    "radius_m": radius_m,
                    "source_feature": name,
                    "area_sq_km": area_est,
                },
            }
        )
    return buffers


def compute_proximity_analysis(
    target_features: List[Dict[str, Any]],
    ref_features: List[Dict[str, Any]],
    radius_m: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Annotate each target feature with exact distance to nearest reference feature and within-buffer flag."""
    enriched: List[Dict[str, Any]] = []
    within_count = 0
    distances: List[float] = []

    for feat in target_features:
        geom = feat.get("geometry", {})
        if geom.get("type") != "Point":
            enriched.append(feat)
            continue
        lon, lat = geom["coordinates"]
        dist_m, nearest_name = min_distance_to_reference_m(lat, lon, ref_features)
        is_within = dist_m <= radius_m
        if is_within:
            within_count += 1
        distances.append(dist_m)
        new_props = dict(feat.get("properties", {}))
        new_props["nearest_ref"] = nearest_name
        new_props["distance_m"] = round(dist_m, 1)
        new_props["within_radius"] = is_within
        new_props["risk_or_coverage"] = "Inside Zone" if is_within else "Outside Zone"
        enriched.append(
            {
                "type": "Feature",
                "geometry": geom,
                "properties": new_props,
            }
        )

    total = len(distances)
    stats = {
        "evaluated_features": total,
        "within_radius_count": within_count,
        "outside_radius_count": total - within_count,
        "coverage_pct": round((within_count / max(1, total)) * 100.0, 1),
        "mean_distance_m": round(sum(distances) / max(1, total), 1),
        "min_distance_m": round(min(distances), 1) if distances else 0.0,
        "max_distance_m": round(max(distances), 1) if distances else 0.0,
    }
    return enriched, stats


def compute_density_grid(
    features: List[Dict[str, Any]],
    bbox: List[float],
    layer_id: str = "density_grid",
    grid_n: int = 6,
) -> List[Dict[str, Any]]:
    """Compute a spatial choropleth density grid over the city bounding box."""
    south, west, north, east = bbox
    lat_step = (north - south) / grid_n
    lon_step = (east - west) / grid_n

    points = [
        (f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0])
        for f in features
        if f.get("geometry", {}).get("type") == "Point"
    ]
    cells: List[Dict[str, Any]] = []
    max_cnt = 1
    counts = []
    for r in range(grid_n):
        for c in range(grid_n):
            s = south + r * lat_step
            n = s + lat_step
            w = west + c * lon_step
            e = w + lon_step
            cnt = sum(1 for plat, plon in points if s <= plat < n and w <= plon < e)
            if cnt > max_cnt:
                max_cnt = cnt
            counts.append((r, c, s, w, n, e, cnt))

    for r, c, s, w, n, e, cnt in counts:
        if cnt == 0:
            continue
        intensity = round(cnt / max_cnt, 2)
        cells.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]],
                },
                "properties": {
                    "id": f"cell-{r}-{c}",
                    "name": f"Grid Sector R{r+1}C{c+1}",
                    "layer_id": layer_id,
                    "layer_label": "Spatial Density Grid",
                    "feature_count": cnt,
                    "density_score": intensity,
                    "color": "#B83A2D" if intensity >= 0.66 else ("#D47A2A" if intensity >= 0.34 else "#2B5B84"),
                },
            }
        )
    return cells
