from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Dict, Optional
import httpx

from .atlas_data import CITIES
from .spatial_cache import disk_cache

_NOMINATIM_LOCK = asyncio.Lock()
_LAST_NOMINATIM_TS = 0.0
_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_USER_AGENT = "CartoQuery/1.0 (local-geospatial-studio)"


def compute_utm_epsg(lat: float, lon: float) -> str:
    """Compute the exact local WGS84 UTM EPSG code for any coordinate on Earth."""
    zone = int((lon + 180.0) // 6.0) + 1
    zone = max(1, min(60, zone))
    base = 32600 if lat >= 0.0 else 32700
    return f"EPSG:{base + zone}"


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return s[:40] or "global_place"


def _match_curated_city(place_query: str) -> Optional[str]:
    low = place_query.strip().lower()
    if not low:
        return None
    for key, info in CITIES.items():
        if low == key or low == info["name"].lower():
            return key
        for alias in info["aliases"]:
            if re.search(r"\b" + re.escape(alias) + r"\b", low):
                return key
    return None


def _clamp_bbox(
    bbox: list[float],
    center: list[float],
    max_span: float = 0.34,
    half: float = 0.16,
) -> tuple[list[float], bool]:
    s, w, n, e = bbox
    lat_span = abs(n - s)
    lon_span = abs(e - w)
    clat, clon = center
    clamped = False
    if lat_span < 0.04:
        s, n = clat - 0.06, clat + 0.06
        clamped = True
    elif lat_span > max_span:
        s, n = clat - half, clat + half
        clamped = True
    if lon_span < 0.04:
        w, e = clon - 0.06, clon + 0.06
        clamped = True
    elif lon_span > max_span:
        w, e = clon - half, clon + half
        clamped = True
    return [round(s, 5), round(w, 5), round(n, 5), round(e, 5)], clamped


async def resolve_place(place_query: str) -> Dict[str, Any]:
    """Resolve any global place name to bbox, center, local UTM EPSG, and optional admin boundary."""
    raw = (place_query or "").strip()
    curated_key = _match_curated_city(raw)
    if curated_key:
        info = CITIES[curated_key]
        lat, lon = info["center"]
        return {
            "city_key": curated_key,
            "name": info["name"],
            "region": info["region"],
            "center": info["center"],
            "bbox": info["bbox"],
            "zoom": info["zoom"],
            "utm_epsg": compute_utm_epsg(lat, lon),
            "is_curated": True,
            "bbox_clamped": False,
            "boundary_geojson": None,
        }

    norm = re.sub(r"\s+", " ", raw.lower())
    if not norm:
        return await resolve_place("bhubaneswar")

    cache_key = f"v3:{norm}"
    cached = disk_cache.get_geocode(cache_key)
    if cached is not None:
        return cached

    global _LAST_NOMINATIM_TS
    try:
        async with _NOMINATIM_LOCK:
            wait = 1.05 - (time.monotonic() - _LAST_NOMINATIM_TS)
            if wait > 0:
                await asyncio.sleep(wait)
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    _NOMINATIM_URL,
                    params={
                        "q": raw,
                        "format": "json",
                        "polygon_geojson": 1,
                        "limit": 1,
                        "addressdetails": 1,
                    },
                    headers={"User-Agent": _USER_AGENT},
                )
            _LAST_NOMINATIM_TS = time.monotonic()

        if resp.status_code == 200:
            items = resp.json()
            if items:
                it = items[0]
                lat = round(float(it["lat"]), 5)
                lon = round(float(it["lon"]), 5)
                bb_raw = it.get("boundingbox", [])
                if len(bb_raw) == 4:
                    # Nominatim returns [south, north, west, east]
                    raw_bbox = [float(bb_raw[0]), float(bb_raw[2]), float(bb_raw[1]), float(bb_raw[3])]
                else:
                    raw_bbox = [lat - 0.08, lon - 0.08, lat + 0.08, lon + 0.08]

                bbox, clamped = _clamp_bbox(raw_bbox, [lat, lon])
                display = str(it.get("display_name", raw))
                parts = [p.strip() for p in display.split(",") if p.strip()]
                short_name = parts[0] if parts else raw.title()
                region = ", ".join(parts[1:3]) if len(parts) > 1 else "Global"

                gj = it.get("geojson")
                boundary = gj if isinstance(gj, dict) and gj.get("type") in ("Polygon", "MultiPolygon") else None

                span = max(abs(bbox[2] - bbox[0]), abs(bbox[3] - bbox[1]))
                resolved = {
                    "city_key": _slugify(short_name),
                    "name": short_name,
                    "region": region,
                    "center": [lat, lon],
                    "bbox": bbox,
                    "zoom": 11 if span > 0.25 else 12,
                    "utm_epsg": compute_utm_epsg(lat, lon),
                    "is_curated": False,
                    "bbox_clamped": clamped,
                    "boundary_geojson": boundary,
                }
                disk_cache.set_geocode(cache_key, resolved)
                return resolved
    except Exception:
        pass

    # Safe fallback to Bhubaneswar if offline & unknown place
    return await resolve_place("bhubaneswar")
