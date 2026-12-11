from __future__ import annotations

import base64
import json
import os
import subprocess
import threading
from typing import Any, Dict, List, Optional

from .models import SpatialQueryResponse
from .spatial_engine import compute_buffers, compute_density_grid

QGIS_PYTHON = "/Applications/QGIS-LTR.app/Contents/MacOS/python"
QGIS_PROJ_DATA = "/Applications/QGIS-LTR.app/Contents/Resources/qgis/proj"
QGIS_PY_LIB = "/Applications/QGIS-LTR.app/Contents/Resources/qgis/python"
QGIS_PY_PLUGINS = "/Applications/QGIS-LTR.app/Contents/Resources/qgis/python/plugins"
WORKER_SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "qgis_worker.py"))


def is_qgis_installed() -> bool:
    if os.getenv("CARTOQUERY_DISABLE_QGIS") == "1":
        return False
    return os.path.isfile(QGIS_PYTHON) and os.path.isfile(WORKER_SCRIPT)


class EmbeddedQgisEngine:
    """Thread-safe persistent subprocess bridge to headless QGIS 3.44 Processing."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._version: Optional[str] = None
        self._failed: bool = False

    def _ensure_started(self) -> bool:
        if not is_qgis_installed() or self._failed:
            return False
        if self._proc is not None and self._proc.poll() is None:
            return True

        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["PROJ_DATA"] = QGIS_PROJ_DATA
        env["PROJ_LIB"] = QGIS_PROJ_DATA
        env["PYTHONPATH"] = f"{QGIS_PY_LIB}:{QGIS_PY_PLUGINS}"

        try:
            proc = subprocess.Popen(
                [QGIS_PYTHON, WORKER_SCRIPT],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                env=env,
                bufsize=1,
            )
            assert proc.stdout is not None
            ready_line = proc.stdout.readline()
            if not ready_line:
                proc.kill()
                self._failed = True
                return False
            info = json.loads(ready_line)
            if not info.get("ready"):
                proc.kill()
                self._failed = True
                return False
            self._proc = proc
            self._version = str(info.get("version", "3.44"))
            return True
        except Exception:
            self._failed = True
            return False

    def call(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._ensure_started():
                return None
            assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
            try:
                self._proc.stdin.write(json.dumps(payload) + "\n")
                self._proc.stdin.flush()
                line = self._proc.stdout.readline()
                if not line:
                    self._proc.kill()
                    self._proc = None
                    return None
                data = json.loads(line)
                if data.get("ok"):
                    return data
                return None
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
                self._proc = None
                return None

    def info(self) -> Dict[str, Any]:
        if not is_qgis_installed():
            return {"available": False, "version": None, "label": "Python Geodesic"}
        with self._lock:
            ok = self._ensure_started()
        if ok and self._version:
            short_ver = ".".join(self._version.split(".")[:2])
            return {"available": True, "version": self._version, "label": f"QGIS {short_ver} Embedded"}
        return {"available": False, "version": None, "label": "Python Geodesic"}


_engine = EmbeddedQgisEngine()


def warmup_qgis_engine() -> Dict[str, Any]:
    return _engine.info()


def get_engine_info() -> Dict[str, Any]:
    return _engine.info()


def _label_from_res(res: Dict[str, Any]) -> str:
    short_ver = ".".join(str(res.get("version", "3.44")).split(".")[:2])
    return f"QGIS {short_ver} Embedded"


def compute_buffers_embedded(
    features: List[Dict[str, Any]],
    radius_m: int,
    layer_id: str,
    label: str,
    color: str,
    dissolve: bool = True,
    bbox: Optional[List[float]] = None,
) -> tuple[List[Dict[str, Any]], str]:
    res = _engine.call(
        {
            "cmd": "buffer",
            "features": features,
            "radius_m": radius_m,
            "layer_id": layer_id,
            "label": label,
            "color": color,
            "dissolve": dissolve,
            "bbox": bbox,
        }
    )
    if res and res.get("features"):
        return res["features"], _label_from_res(res)
    return compute_buffers(features, radius_m=radius_m, layer_id=layer_id, label=label, color=color), "Python Geodesic"


def compute_voronoi_embedded(
    features: List[Dict[str, Any]],
    bbox: List[float],
    boundary_geojson: Optional[Dict[str, Any]] = None,
    layer_id: str = "voronoi_catchments",
    label: str = "Voronoi Service Catchments",
    color: str = "#1D6B52",
) -> tuple[List[Dict[str, Any]], str]:
    res = _engine.call(
        {
            "cmd": "voronoi",
            "features": features,
            "bbox": bbox,
            "boundary_geojson": boundary_geojson,
            "layer_id": layer_id,
            "label": label,
            "color": color,
        }
    )
    if res and res.get("features"):
        return res["features"], _label_from_res(res)
    return [], "Python Geodesic"


def compute_hex_grid_embedded(
    features: List[Dict[str, Any]],
    bbox: List[float],
    layer_id: str = "hex_grid",
    label: str = "Hexbin Spatial Density (QGIS)",
) -> tuple[List[Dict[str, Any]], str]:
    res = _engine.call(
        {
            "cmd": "hex_grid",
            "features": features,
            "bbox": bbox,
            "layer_id": layer_id,
            "label": label,
        }
    )
    if res and res.get("features"):
        return res["features"], _label_from_res(res)
    return compute_density_grid(features, bbox, layer_id=layer_id), "Python Geodesic"


def compute_hub_lines_embedded(
    target_features: List[Dict[str, Any]],
    reference_features: List[Dict[str, Any]],
    bbox: List[float],
    layer_id: str = "hub_lines",
    label: str = "Nearest-Facility Hub Lines",
    color: str = "#D47A2A",
) -> tuple[List[Dict[str, Any]], str]:
    res = _engine.call(
        {
            "cmd": "hub_lines",
            "target_features": target_features,
            "reference_features": reference_features,
            "bbox": bbox,
            "layer_id": layer_id,
            "label": label,
            "color": color,
        }
    )
    if res and res.get("features"):
        return res["features"], _label_from_res(res)
    return [], "Python Geodesic"


def compute_clip_embedded(
    features: List[Dict[str, Any]],
    boundary_geojson: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if not boundary_geojson:
        return features
    res = _engine.call({"cmd": "clip", "features": features, "boundary_geojson": boundary_geojson})
    if res and isinstance(res.get("features"), list):
        return res["features"]
    return features


def compute_isochrone_embedded(
    features: List[Dict[str, Any]],
    roads: List[Dict[str, Any]],
    bbox: List[float],
    travel_minutes: int = 10,
    travel_mode: str = "walk",
    layer_id: str = "isochrone",
    color: str = "#1E5B88",
) -> tuple[List[Dict[str, Any]], str]:
    label = f"{travel_minutes}-min {travel_mode.title()} Isochrone"
    res = _engine.call(
        {
            "cmd": "isochrone",
            "features": features,
            "roads": roads,
            "bbox": bbox,
            "travel_minutes": travel_minutes,
            "travel_mode": travel_mode,
            "layer_id": layer_id,
            "label": label,
            "color": color,
        }
    )
    if res and res.get("features"):
        return res["features"], _label_from_res(res)
    speed_kmh = 5.0 if travel_mode == "walk" else 30.0
    radius_m = int((speed_kmh * 1000.0 / 60.0) * travel_minutes * 0.78)
    return compute_buffers(features, radius_m=radius_m, layer_id=layer_id, label=label, color=color), "Python Geodesic"


def compute_terrain_flood_embedded(
    dem_info: Dict[str, Any],
    river_features: List[Dict[str, Any]],
    target_features: List[Dict[str, Any]],
    bbox: List[float],
    flood_rise_m: float = 3.0,
    max_distance_m: float = 3500.0,
) -> Optional[Dict[str, Any]]:
    res = _engine.call(
        {
            "cmd": "terrain_flood",
            "dem_info": dem_info,
            "river_features": river_features,
            "target_features": target_features,
            "bbox": bbox,
            "flood_rise_m": flood_rise_m,
            "max_distance_m": max_distance_m,
        }
    )
    if res and res.get("ok"):
        res["engine_label"] = _label_from_res(res)
        return res
    return None


def render_qgis_png(resp: SpatialQueryResponse) -> Optional[bytes]:
    features_by_layer: Dict[str, List[Dict[str, Any]]] = {}
    for feat in resp.geojson.get("features", []):
        lid = feat.get("properties", {}).get("layer_id")
        if lid:
            features_by_layer.setdefault(str(lid), []).append(feat)

    res = _engine.call(
        {
            "cmd": "render_png",
            "width": 1600,
            "height": 1000,
            "bbox": resp.plan.bbox,
            "title": resp.plan.cartographic_title,
            "subtitle": resp.plan.cartographic_subtitle,
            "city_label": f"{resp.analytics['city']} ({resp.analytics['region']})",
            "layers": [l.model_dump() for l in resp.layers],
            "features_by_layer": features_by_layer,
            "analytics": resp.analytics,
        }
    )
    if res and res.get("png_b64"):
        return base64.b64decode(res["png_b64"])
    return None
