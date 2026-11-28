"""Conversión de GML INSPIRE de Catastro (CP/BU) a DXF EPSG:25829 para AutoCAD."""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import ezdxf
from ezdxf import zoom

logging.getLogger("ezdxf").setLevel(logging.ERROR)


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _parse_poslist(poslist_text: str) -> list[tuple[float, float]]:
    nums = [float(v) for v in (poslist_text or "").strip().split()]
    if len(nums) < 6 or len(nums) % 2 != 0:
        return []
    pts: list[tuple[float, float]] = []
    for i in range(0, len(nums), 2):
        x, y = nums[i], nums[i + 1]
        # Guardia de ejes para Galicia ETRS89 UTM Huso 29N (EPSG:25829)
        if x > 4_000_000 and y < 1_000_000:
            x, y = y, x
        pts.append((round(x, 3), round(y, 3)))
    return pts


def parse_inspire_parcel_gml(gml_bytes: bytes) -> dict[str, Any]:
    """Extrae anillos exteriores/interiores y superficie de un GML INSPIRE CadastralParcel."""
    root = ET.fromstring(gml_bytes)
    exteriors: list[list[tuple[float, float]]] = []
    interiors: list[list[tuple[float, float]]] = []
    area_m2: float | None = None
    ref_cat = ""

    for el in root.iter():
        tag = _strip_ns(el.tag)
        if tag == "areaValue" and el.text:
            try:
                area_m2 = float(el.text.strip())
            except ValueError:
                pass
        elif tag == "nationalCadastralReference" and el.text and not ref_cat:
            ref_cat = el.text.strip()
        elif tag == "exterior":
            for sub in el.iter():
                if _strip_ns(sub.tag) == "posList" and sub.text:
                    pts = _parse_poslist(sub.text)
                    if pts:
                        exteriors.append(pts)
        elif tag == "interior":
            for sub in el.iter():
                if _strip_ns(sub.tag) == "posList" and sub.text:
                    pts = _parse_poslist(sub.text)
                    if pts:
                        interiors.append(pts)

    return {
        "ref_cat": ref_cat,
        "area_m2": area_m2,
        "exteriors": exteriors,
        "interiors": interiors,
    }


def parse_inspire_buildings_gml(gml_bytes: bytes) -> list[list[tuple[float, float]]]:
    """Extrae contornos exteriores de edificios desde un GML INSPIRE Building (wfsBU)."""
    root = ET.fromstring(gml_bytes)
    polygons: list[list[tuple[float, float]]] = []
    for el in root.iter():
        if _strip_ns(el.tag) == "exterior":
            for sub in el.iter():
                if _strip_ns(sub.tag) == "posList" and sub.text:
                    pts = _parse_poslist(sub.text)
                    if pts:
                        polygons.append(pts)
    return polygons


def build_parcel_dxf(
    output_path: Path,
    rc_parcela: str,
    parcel_geom: dict[str, Any],
    building_rings: list[list[tuple[float, float]]] | None = None,
    incluir_vertices: bool = False,
) -> dict[str, Any]:
    """Genera un archivo DXF R2010 en metros (EPSG:25829) listo para AutoCAD."""
    exteriors: list[list[tuple[float, float]]] = parcel_geom.get("exteriors") or []
    interiors: list[list[tuple[float, float]]] = parcel_geom.get("interiors") or []
    if not exteriors:
        raise ValueError(
            f"El GML de Catastro para '{rc_parcela}' no contiene geometría de parcela."
        )

    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    doc.header["$INSUNITS"] = 6  # Metros

    # Capas estándar limpias para AutoCAD
    doc.layers.add("CATASTRO_PARCELA", color=1, lineweight=35)      # Rojo
    doc.layers.add("CATASTRO_EDIFICACION", color=3, lineweight=25)  # Verde
    doc.layers.add("CATASTRO_TEXTO", color=7)                       # Blanco/Negro
    if incluir_vertices:
        doc.layers.add("CATASTRO_VERTICES", color=5)                # Azul

    msp = doc.modelspace()

    total_vertices = 0
    all_pts: list[tuple[float, float]] = []

    for ring in exteriors:
        pts_open = ring[:-1] if len(ring) > 3 and ring[0] == ring[-1] else ring
        msp.add_lwpolyline(pts_open, close=True, dxfattribs={"layer": "CATASTRO_PARCELA"})
        total_vertices += len(pts_open)
        all_pts.extend(pts_open)
        if incluir_vertices:
            for idx, (vx, vy) in enumerate(pts_open, start=1):
                msp.add_point((vx, vy), dxfattribs={"layer": "CATASTRO_VERTICES"})
                msp.add_text(
                    f"V{idx}",
                    height=0.6,
                    dxfattribs={"layer": "CATASTRO_VERTICES", "insert": (vx + 0.3, vy + 0.3)},
                )

    for ring in interiors:
        pts_open = ring[:-1] if len(ring) > 3 and ring[0] == ring[-1] else ring
        msp.add_lwpolyline(pts_open, close=True, dxfattribs={"layer": "CATASTRO_PARCELA"})
        all_pts.extend(pts_open)

    buildings_count = 0
    for b_ring in building_rings or []:
        pts_open = b_ring[:-1] if len(b_ring) > 3 and b_ring[0] == b_ring[-1] else b_ring
        msp.add_lwpolyline(
            pts_open, close=True, dxfattribs={"layer": "CATASTRO_EDIFICACION"}
        )
        buildings_count += 1

    # Rótulo centrado en el bounding box de la parcela
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    cx = sum(xs) / len(xs)
    cy = sum(ys) / len(ys)
    span = max(max(xs) - min(xs), max(ys) - min(ys), 20.0)
    text_h = round(max(1.0, min(4.0, span * 0.025)), 2)

    area_val = parcel_geom.get("area_m2")
    area_txt = f"{int(round(area_val))} m2" if area_val is not None else ""
    label = f"RC: {rc_parcela}"
    if area_txt:
        label += f"\\PSup. GML: {area_txt}"
    label += "\\PSRS: EPSG:25829"

    mtext = msp.add_mtext(
        label,
        dxfattribs={
            "layer": "CATASTRO_TEXTO",
            "char_height": text_h,
            "attachment_point": 5,  # MiddleCenter
        },
    )
    mtext.set_location((cx, cy))

    zoom.extents(msp)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(output_path))

    return {
        "dxf_path": str(output_path),
        "rc_parcela": rc_parcela,
        "area_gml_m2": area_val,
        "vertices_parcela": total_vertices,
        "edificaciones_incluidas": buildings_count,
        "srs": "EPSG:25829",
    }
