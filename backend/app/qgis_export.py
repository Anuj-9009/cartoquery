from __future__ import annotations

import io
import json
import uuid
import zipfile
from typing import Any, Dict, List, Tuple
from xml.sax.saxutils import escape

from .models import LayerSummary, SpatialQueryResponse


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> str:
    h = hex_color.strip().lstrip("#")
    if len(h) != 6:
        return f"30,91,136,{alpha}"
    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)
    return f"{r},{g},{b},{alpha}"


def _geometry_meta(geom_type: str) -> Tuple[str, str, int]:
    """Return (QGIS geometry attribute, wkbType, geometryType int) for a GeoJSON geometry."""
    gt = geom_type.lower()
    if "polygon" in gt:
        return ("Polygon", "MultiPolygon", 2)
    if "line" in gt:
        return ("Line", "MultiLineString", 1)
    return ("Point", "Point", 0)


def _render_vector_symbol_xml(layer: LayerSummary) -> str:
    geom_attr, _, _ = _geometry_meta(layer.geometry_type)
    stroke_rgba = _hex_to_rgba(layer.color, 255)
    if geom_attr == "Polygon":
        is_grid = layer.id == "density_grid"
        fill_rgba = _hex_to_rgba(layer.color, 75 if is_grid else 45)
        line_style = "solid" if is_grid else "dash"
        return (
            '<renderer-v2 type="singleSymbol" symbollevels="0" forceraster="0" enableorderby="0">'
            "<symbols>"
            '<symbol type="fill" name="0" alpha="1" clip_to_extent="1">'
            '<layer class="SimpleFill" pass="0" enabled="1" locked="0">'
            f'<Option type="Map">'
            f'<Option type="QString" name="color" value="{fill_rgba}"/>'
            f'<Option type="QString" name="outline_color" value="{stroke_rgba}"/>'
            f'<Option type="QString" name="outline_style" value="{line_style}"/>'
            f'<Option type="QString" name="outline_width" value="0.55"/>'
            f'<Option type="QString" name="style" value="solid"/>'
            f"</Option>"
            "</layer>"
            "</symbol>"
            "</symbols>"
            "</renderer-v2>"
        )
    if geom_attr == "Line":
        return (
            '<renderer-v2 type="singleSymbol" symbollevels="0" forceraster="0" enableorderby="0">'
            "<symbols>"
            '<symbol type="line" name="0" alpha="1" clip_to_extent="1">'
            '<layer class="SimpleLine" pass="0" enabled="1" locked="0">'
            f'<Option type="Map">'
            f'<Option type="QString" name="line_color" value="{stroke_rgba}"/>'
            f'<Option type="QString" name="line_style" value="solid"/>'
            f'<Option type="QString" name="line_width" value="0.9"/>'
            f"</Option>"
            "</layer>"
            "</symbol>"
            "</symbols>"
            "</renderer-v2>"
        )
    return (
        '<renderer-v2 type="singleSymbol" symbollevels="0" forceraster="0" enableorderby="0">'
        "<symbols>"
        '<symbol type="marker" name="0" alpha="1" clip_to_extent="1">'
        '<layer class="SimpleMarker" pass="0" enabled="1" locked="0">'
        f'<Option type="Map">'
        f'<Option type="QString" name="color" value="{stroke_rgba}"/>'
        f'<Option type="QString" name="name" value="circle"/>'
        f'<Option type="QString" name="outline_color" value="246,244,239,255"/>'
        f'<Option type="QString" name="outline_width" value="0.45"/>'
        f'<Option type="QString" name="size" value="3.2"/>'
        f"</Option>"
        "</layer>"
        "</symbol>"
        "</symbols>"
        "</renderer-v2>"
    )


def _epsg4326_srs_xml() -> str:
    return (
        "<srs>"
        "<spatialrefsys>"
        "<authid>EPSG:4326</authid>"
        "<description>WGS 84</description>"
        "<projectionacronym>longlat</projectionacronym>"
        "<ellipsoidacronym>EPSG:7030</ellipsoidacronym>"
        "<geographicflag>true</geographicflag>"
        "</spatialrefsys>"
        "</srs>"
    )


def build_qgis_project_zip(resp: SpatialQueryResponse) -> bytes:
    """Package computed GeoJSON layers + styled .qgs project + A4 Print Layout into a ZIP archive."""
    features_by_layer: Dict[str, List[Dict[str, Any]]] = {}
    for feat in resp.geojson.get("features", []):
        lid = feat.get("properties", {}).get("layer_id")
        if lid:
            features_by_layer.setdefault(str(lid), []).append(feat)

    active_layers = [l for l in resp.layers if features_by_layer.get(l.id)]

    # Order tree top-to-bottom: Points, LineStrings, Polygons, then OSM basemap
    def _sort_rank(layer: LayerSummary) -> int:
        g = layer.geometry_type.lower()
        if "point" in g:
            return 0
        if "line" in g:
            return 1
        return 2

    ordered_layers = sorted(active_layers, key=_sort_rank)

    south, west, north, east = resp.plan.bbox
    pad_lat = (north - south) * 0.08
    pad_lon = (east - west) * 0.08
    xmin, ymin, xmax, ymax = west - pad_lon, south - pad_lat, east + pad_lon, north + pad_lat

    qgis_layer_entries: List[Tuple[str, LayerSummary, str]] = []
    for layer in ordered_layers:
        qid = f"{layer.id}_{uuid.uuid4().hex[:8]}"
        rel_path = f"./layers/{layer.id}.geojson"
        qgis_layer_entries.append((qid, layer, rel_path))

    osm_id = f"openstreetmap_{uuid.uuid4().hex[:8]}"
    title_esc = escape(resp.plan.cartographic_title)
    subtitle_esc = escape(resp.plan.cartographic_subtitle)
    city_slug = escape(resp.plan.city)

    tree_layers_xml = "\n    ".join(
        f'<layer-tree-layer id="{qid}" name="{escape(layer.label)}" checked="Qt::Checked" expanded="1" source="{escape(rel_path)}" providerKey="ogr"/>'
        for qid, layer, rel_path in qgis_layer_entries
    )
    tree_osm_xml = (
        f'<layer-tree-layer id="{osm_id}" name="OpenStreetMap" checked="Qt::Checked" expanded="1" '
        f'source="type=xyz&amp;url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png&amp;zmax=19&amp;zmin=0" providerKey="wms"/>'
    )

    vector_layers_xml: List[str] = []
    for qid, layer, rel_path in qgis_layer_entries:
        geom_attr, wkb_type, _ = _geometry_meta(layer.geometry_type)
        renderer_xml = _render_vector_symbol_xml(layer)
        vector_layers_xml.append(
            f'<maplayer type="vector" geometry="{geom_attr}" wkbType="{wkb_type}" simplifyDrawingHints="1" readOnly="0">'
            f"<id>{qid}</id>"
            f"<datasource>{escape(rel_path)}</datasource>"
            f"<layername>{escape(layer.label)}</layername>"
            f"{_epsg4326_srs_xml()}"
            f'<provider encoding="UTF-8">ogr</provider>'
            f"{renderer_xml}"
            f"</maplayer>"
        )

    osm_layer_xml = (
        f'<maplayer type="raster" autoRefreshEnabled="0">'
        f"<id>{osm_id}</id>"
        f"<datasource>type=xyz&amp;url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png&amp;zmax=19&amp;zmin=0</datasource>"
        f"<layername>OpenStreetMap</layername>"
        f"<srs><spatialrefsys><authid>EPSG:3857</authid></spatialrefsys></srs>"
        f"<provider>wms</provider>"
        f"</maplayer>"
    )

    layout_xml = f"""<Layouts>
  <Layout name="CartoQuery Archival Plate" units="mm" worldFileMap="{{0}}">
    <PageCollection>
      <LayoutItem type="65638" position="0,0,mm" size="297,210,mm" frame="false" background="true">
        <FrameColor red="20" green="20" blue="19" alpha="255"/>
        <BackgroundColor red="246" green="244" blue="239" alpha="255"/>
      </LayoutItem>
    </PageCollection>
    <LayoutItem type="65639" id="Map 1" position="12,26,mm" size="273,168,mm" frame="true" background="true" followPreset="false">
      <Extent xmin="{xmin:.6f}" ymin="{ymin:.6f}" xmax="{xmax:.6f}" ymax="{ymax:.6f}"/>
      <crs>{_epsg4326_srs_xml()}</crs>
    </LayoutItem>
    <LayoutItem type="65641" id="Title" position="12,8,mm" size="210,12,mm" labelText="{title_esc}" frame="false" background="false"/>
    <LayoutItem type="65641" id="Subtitle" position="12,17,mm" size="273,8,mm" labelText="{subtitle_esc}" frame="false" background="false"/>
  </Layout>
</Layouts>"""

    qgs_xml = f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis projectname="CartoQuery_{city_slug}" version="3.44.0-Solothurn">
  <title>{title_esc}</title>
  <projectCrs>
    <spatialrefsys>
      <authid>EPSG:4326</authid>
      <description>WGS 84</description>
      <projectionacronym>longlat</projectionacronym>
      <ellipsoidacronym>EPSG:7030</ellipsoidacronym>
      <geographicflag>true</geographicflag>
    </spatialrefsys>
  </projectCrs>
  <mapcanvas name="theMapCanvas" annotationsVisible="1">
    <units>degrees</units>
    <extent>
      <xmin>{xmin:.6f}</xmin>
      <ymin>{ymin:.6f}</ymin>
      <xmax>{xmax:.6f}</xmax>
      <ymax>{ymax:.6f}</ymax>
    </extent>
    <destinationsrs>
      <spatialrefsys>
        <authid>EPSG:4326</authid>
      </spatialrefsys>
    </destinationsrs>
  </mapcanvas>
  <layer-tree-group>
    {tree_layers_xml}
    {tree_osm_xml}
  </layer-tree-group>
  <projectlayers>
    {''.join(vector_layers_xml)}
    {osm_layer_xml}
  </projectlayers>
  {layout_xml}
</qgis>
"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for layer in active_layers:
            fc = {"type": "FeatureCollection", "features": features_by_layer[layer.id]}
            zf.writestr(f"layers/{layer.id}.geojson", json.dumps(fc, indent=2))
        zf.writestr(f"cartoquery_{resp.plan.city}.qgs", qgs_xml.encode("utf-8"))
        zf.writestr(
            "README_QGIS.txt",
            (
                f"CartoQuery QGIS Export ({resp.plan.cartographic_title})\n"
                f"-----------------------------------------------------\n"
                f"1. Unzip this archive into a folder.\n"
                f"2. Double-click cartoquery_{resp.plan.city}.qgs (or open it in QGIS via Project -> Open).\n"
                f"3. All computed GeoJSON layers in ./layers/ load pre-styled with OpenStreetMap basemap.\n"
            ),
        )
    return buf.getvalue()
