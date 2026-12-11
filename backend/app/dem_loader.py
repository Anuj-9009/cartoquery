from __future__ import annotations

import asyncio
import math
import os
from typing import Dict, List, Optional, Tuple
import httpx

DEM_CACHE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "data", "dem_tiles")
)
TERRARIUM_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def _latlon_to_tile(lat: float, lon: float, z: int) -> Tuple[int, int]:
    lat_rad = math.radians(max(-85.0511, min(85.0511, lat)))
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def _tile_bounds_merc(x: int, y: int, z: int) -> Tuple[float, float, float, float]:
    """Return (xmin, ymin, xmax, ymax) in EPSG:3857 meters for tile (z, x, y)."""
    origin = 20037508.342789244
    tile_span = (2.0 * origin) / (2 ** z)
    xmin = -origin + x * tile_span
    xmax = xmin + tile_span
    ymax = origin - y * tile_span
    ymin = ymax - tile_span
    return xmin, ymin, xmax, ymax


async def fetch_dem_tiles_for_bbox(
    bbox: List[float],
    zoom: int = 12,
    max_tiles: int = 16,
) -> Optional[Dict[str, object]]:
    """Fetch & disk-cache AWS Terrarium 30m DEM PNG tiles covering bbox."""
    os.makedirs(DEM_CACHE_DIR, exist_ok=True)
    s, w, n, e = bbox

    # Drop zoom level if bbox is wide so we stay within max_tiles
    z = zoom
    while z >= 9:
        x_min, y_min = _latlon_to_tile(n, w, z)
        x_max, y_max = _latlon_to_tile(s, e, z)
        count = (x_max - x_min + 1) * (y_max - y_min + 1)
        if count <= max_tiles:
            break
        z -= 1

    coords: List[Tuple[int, int]] = [
        (tx, ty) for ty in range(y_min, y_max + 1) for tx in range(x_min, x_max + 1)
    ]

    async def _download_one(client: httpx.AsyncClient, tx: int, ty: int) -> Optional[str]:
        fpath = os.path.join(DEM_CACHE_DIR, f"{z}_{tx}_{ty}.png")
        if os.path.isfile(fpath) and os.path.getsize(fpath) > 200:
            return fpath
        try:
            resp = await client.get(TERRARIUM_URL.format(z=z, x=tx, y=ty))
            if resp.status_code == 200 and len(resp.content) > 200:
                with open(fpath, "wb") as fh:
                    fh.write(resp.content)
                return fpath
        except Exception:
            return None
        return None

    headers = {"User-Agent": "CartoQuery/2.0 (dem-hydrology)"}
    async with httpx.AsyncClient(timeout=8.0, headers=headers) as client:
        paths = await asyncio.gather(*(_download_one(client, tx, ty) for tx, ty in coords))

    tile_entries = []
    for (tx, ty), path in zip(coords, paths):
        if path:
            tile_entries.append({"x": tx, "y": ty, "path": path})

    if not tile_entries:
        return None

    xmin, _, _, ymax = _tile_bounds_merc(x_min, y_min, z)
    _, ymin, xmax, _ = _tile_bounds_merc(x_max, y_max, z)

    return {
        "zoom": z,
        "x_min": x_min,
        "x_max": x_max,
        "y_min": y_min,
        "y_max": y_max,
        "merc_bounds": [xmin, ymin, xmax, ymax],
        "tiles": tile_entries,
    }
