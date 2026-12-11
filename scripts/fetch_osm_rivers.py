#!/usr/bin/env python3
"""Fetch and clip exact OpenStreetMap river/canal centerlines for CartoQuery's 4 cities."""

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Tuple
import httpx

HEADERS = {"User-Agent": "CartoQuery/1.0 (osm-river-curation)"}

BBOXES = {
    "bhubaneswar": [20.215, 85.755, 20.365, 85.915],
    "noida": [28.515, 77.285, 28.640, 77.425],
    "bengaluru": [12.900, 77.520, 13.040, 77.685],
    "delhi": [28.540, 77.130, 28.690, 77.300],
}


def _pt_in_bbox(lon: float, lat: float, bbox: List[float], margin: float = 0.015) -> bool:
    s, w, n, e = bbox
    return (s - margin) <= lat <= (n + margin) and (w - margin) <= lon <= (e + margin)


def _rdp_simplify(pts: List[List[float]], eps: float = 0.00018) -> List[List[float]]:
    if len(pts) <= 2:
        return pts

    def perp_dist(p, a, b):
        if a == b:
            return math.hypot(p[0] - a[0], p[1] - a[1])
        dx, dy = b[0] - a[0], b[1] - a[1]
        return abs(dx * (a[1] - p[1]) - (a[0] - p[0]) * dy) / math.hypot(dx, dy)

    dmax, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        d = perp_dist(pts[i], pts[0], pts[-1])
        if d > dmax:
            idx, dmax = i, d
    if dmax > eps:
        left = _rdp_simplify(pts[: idx + 1], eps)
        right = _rdp_simplify(pts[idx:], eps)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def _clip_line_segments(coords: List[List[float]], bbox: List[float], min_pts: int = 3) -> List[List[List[float]]]:
    """Split a polyline into contiguous runs intersecting bbox (+small margin)."""
    runs: List[List[List[float]]] = []
    cur: List[List[float]] = []
    for c in coords:
        lon, lat = float(c[0]), float(c[1])
        if _pt_in_bbox(lon, lat, bbox):
            cur.append([round(lon, 6), round(lat, 6)])
        else:
            if len(cur) >= min_pts:
                runs.append(_rdp_simplify(cur))
            cur = []
    if len(cur) >= min_pts:
        runs.append(_rdp_simplify(cur))
    return runs


def _stitch_ways(way_lines: List[List[List[float]]]) -> List[List[List[float]]]:
    """Stitch connected OSM ways into maximal continuous polylines."""
    remaining = [list(w) for w in way_lines if len(w) >= 2]
    stitched: List[List[List[float]]] = []

    def close(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1]) < 0.00035

    while remaining:
        cur = remaining.pop(0)
        changed = True
        while changed:
            changed = False
            for i, w in enumerate(remaining):
                if close(cur[-1], w[0]):
                    cur.extend(w[1:])
                    remaining.pop(i)
                    changed = True
                    break
                if close(cur[-1], w[-1]):
                    cur.extend(list(reversed(w[:-1])))
                    remaining.pop(i)
                    changed = True
                    break
                if close(cur[0], w[-1]):
                    cur = w[:-1] + cur
                    remaining.pop(i)
                    changed = True
                    break
                if close(cur[0], w[0]):
                    cur = list(reversed(w[1:])) + cur
                    remaining.pop(i)
                    changed = True
                    break
        stitched.append(_rdp_simplify(cur))
    return stitched


def fetch_osm_way(client: httpx.Client, way_id: int) -> List[List[float]]:
    r = client.get(f"https://api.openstreetmap.org/api/0.6/way/{way_id}/full.json", timeout=20.0)
    r.raise_for_status()
    els = r.json().get("elements", [])
    nodes = {e["id"]: [round(e["lon"], 6), round(e["lat"], 6)] for e in els if e["type"] == "node"}
    for e in els:
        if e["type"] == "way" and e["id"] == way_id:
            return [nodes[nid] for nid in e.get("nodes", []) if nid in nodes]
    return []


def fetch_osm_map_waterways(client: httpx.Client, w: float, s: float, e: float, n: float, types: set[str]) -> List[Dict[str, Any]]:
    """Fetch waterways from OSM API 0.6 by subdividing into small 0.025 deg tiles."""
    seen: Dict[int, Dict[str, Any]] = {}
    step = 0.025
    lat = s
    while lat < n:
        lat2 = min(n, lat + step)
        lon = w
        while lon < e:
            lon2 = min(e, lon + step)
            try:
                r = client.get(
                    f"https://api.openstreetmap.org/api/0.6/map.json?bbox={lon:.4f},{lat:.4f},{lon2:.4f},{lat2:.4f}",
                    timeout=20.0,
                )
                if r.status_code == 200:
                    els = r.json().get("elements", [])
                    nodes = {el["id"]: [round(el["lon"], 6), round(el["lat"], 6)] for el in els if el["type"] == "node"}
                    for el in els:
                        if el["type"] == "way" and el["id"] not in seen:
                            tags = el.get("tags", {})
                            if tags.get("waterway") in types:
                                coords = [nodes[nid] for nid in el.get("nodes", []) if nid in nodes]
                                if len(coords) >= 2:
                                    seen[el["id"]] = {"id": el["id"], "tags": tags, "coords": coords}
            except Exception:
                pass
            lon += step
        lat += step
    return list(seen.values())


def fetch_nominatim_geojson(client: httpx.Client, osm_id: str) -> Dict[str, Any]:
    r = client.get(
        "https://nominatim.openstreetmap.org/lookup",
        params={"osm_ids": osm_id, "polygon_geojson": 1, "format": "json"},
        timeout=20.0,
    )
    r.raise_for_status()
    data = r.json()
    return data[0].get("geojson", {}) if data else {}


def main() -> None:
    out: Dict[str, List[Dict[str, Any]]] = {}

    with httpx.Client(headers=HEADERS) as client:
        # 1. BHUBANESWAR
        bbsr_bb = BBOXES["bhubaneswar"]
        # Fetch Kuakhai upstream/downstream around split & bridge
        kuakhai_north = fetch_osm_map_waterways(client, 85.850, 20.315, 85.885, 20.365, {"river"})
        kuakhai_mid = fetch_osm_way(client, 77349732)
        kuakhai_south = fetch_osm_map_waterways(client, 85.875, 20.215, 85.915, 20.285, {"river"})
        kuakhai_parts = [kuakhai_mid]
        for w in kuakhai_north + kuakhai_south:
            if w["id"] not in (77349732, 77349958):
                kuakhai_parts.append(w["coords"])
        kuakhai_stitched = _stitch_ways(kuakhai_parts)
        kuakhai_clipped = []
        for line in kuakhai_stitched:
            kuakhai_clipped.extend(_clip_line_segments(line, bbsr_bb))
        # Keep significant river segments
        kuakhai_clipped = [seg for seg in kuakhai_clipped if len(seg) >= 4]

        daya_raw = fetch_osm_way(client, 77349958)
        daya_clipped = _clip_line_segments(daya_raw, bbsr_bb)

        gangua_ways = [
            fetch_osm_way(client, wid)
            for wid in (1220576182, 1535665096, 1535665094, 746487532, 1535665088)
        ]
        # Also look for Gangua ways in southern Bhubaneswar
        gangua_extra = fetch_osm_map_waterways(client, 85.825, 20.220, 85.875, 20.285, {"canal", "drain", "stream"})
        for w in gangua_extra:
            if "gangua" in (w["tags"].get("name") or "").lower():
                gangua_ways.append(w["coords"])
        gangua_stitched = _stitch_ways(gangua_ways)
        gangua_clipped = []
        for line in gangua_stitched:
            gangua_clipped.extend(_clip_line_segments(line, bbsr_bb))

        def _geom_entry(name: str, rtype: str, stage: float, lines: List[List[List[float]]]) -> Dict[str, Any]:
            if len(lines) == 1:
                return {"name": name, "type": rtype, "flood_stage_m": stage, "coords": lines[0]}
            return {"name": name, "type": rtype, "flood_stage_m": stage, "multi_coords": lines}

        out["bhubaneswar"] = [
            _geom_entry("Kuakhai River Corridor", "river", 18.4, kuakhai_clipped),
            _geom_entry("Daya River Channel", "river", 16.9, daya_clipped),
            _geom_entry("Gangua Drainage Canal", "drain", 14.2, gangua_clipped),
        ]

        # 2. DELHI & NOIDA (Yamuna R326077 + Hindon R10303405)
        yamuna_geo = fetch_nominatim_geojson(client, "R326077")
        yamuna_lines = (
            [yamuna_geo["coordinates"]]
            if yamuna_geo.get("type") == "LineString"
            else yamuna_geo.get("coordinates", [])
        )
        yamuna_stitched = _stitch_ways(yamuna_lines)

        delhi_yamuna = []
        noida_yamuna = []
        for line in yamuna_stitched:
            delhi_yamuna.extend(_clip_line_segments(line, BBOXES["delhi"]))
            noida_yamuna.extend(_clip_line_segments(line, BBOXES["noida"]))

        hindon_geo = fetch_nominatim_geojson(client, "R10303405")
        hindon_lines = (
            [hindon_geo["coordinates"]]
            if hindon_geo.get("type") == "LineString"
            else hindon_geo.get("coordinates", [])
        )
        hindon_stitched = _stitch_ways(hindon_lines)
        noida_hindon = []
        for line in hindon_stitched:
            noida_hindon.extend(_clip_line_segments(line, BBOXES["noida"]))

        out["delhi"] = [
            _geom_entry("Yamuna River Main Channel", "river", 205.33, delhi_yamuna),
        ]
        out["noida"] = [
            _geom_entry("Yamuna River Floodplain", "river", 205.3, noida_yamuna),
            _geom_entry("Hindon River Corridor", "river", 201.8, noida_hindon),
        ]

        # 3. BENGALURU (Vrishabhavathi + Bellandur-Varthur)
        vrish_parts = [
            fetch_osm_way(client, wid)
            for wid in (335169249, 335169250, 330226513, 350178537)
        ]
        for bx in (
            (77.520, 12.915, 77.545, 12.960),
            (77.530, 12.950, 77.560, 12.990),
        ):
            for w in fetch_osm_map_waterways(client, *bx, {"river", "drain", "stream"}):
                if "vrish" in (w["tags"].get("name") or "").lower() or len(w["coords"]) >= 12:
                    vrish_parts.append(w["coords"])
        vrish_stitched = _stitch_ways(vrish_parts)
        blr_bb = BBOXES["bengaluru"]
        vrish_clipped = []
        for line in vrish_stitched:
            vrish_clipped.extend(_clip_line_segments(line, blr_bb, min_pts=4))
        # Sort longest first and take top 2
        vrish_clipped.sort(key=len, reverse=True)
        vrish_clipped = vrish_clipped[:3]

        bellandur_geo = fetch_nominatim_geojson(client, "R19751547")
        bell_lines: List[List[List[float]]] = []
        # Extract southern/eastern Varthur outlet drain + Bellandur shoreline centerline
        for w in fetch_osm_map_waterways(client, 77.640, 12.925, 77.685, 12.948, {"canal", "drain", "stream", "river"}):
            bell_lines.append(w["coords"])
        if not bell_lines and bellandur_geo.get("type") == "MultiPolygon":
            outer = bellandur_geo["coordinates"][0][0]
            bell_lines.append([[round(p[0], 6), round(p[1], 6)] for p in outer[: len(outer) // 2]])
        bell_stitched = _stitch_ways(bell_lines)
        bell_clipped = []
        for line in bell_stitched:
            bell_clipped.extend(_clip_line_segments(line, blr_bb, min_pts=3))
        bell_clipped.sort(key=len, reverse=True)
        bell_clipped = bell_clipped[:3]

        out["bengaluru"] = [
            _geom_entry("Vrishabhavathi Valley Drain", "river", 810.0, vrish_clipped),
            _geom_entry("Bellandur-Varthur Lake Chain", "waterway", 872.0, bell_clipped),
        ]

    dest = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend", "app", "osm_rivers.json"))
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    for city, items in out.items():
        print(f"=== {city} ===")
        for it in items:
            if "coords" in it:
                print(f"  {it['name']}: LineString ({len(it['coords'])} pts)")
            else:
                segs = [len(s) for s in it.get("multi_coords", [])]
                print(f"  {it['name']}: MultiLineString ({len(segs)} parts, pts={segs})")


if __name__ == "__main__":
    main()
