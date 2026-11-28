"""Servidor MCP para consulta urbanística y territorial de Galicia.

Integra en tiempo real:
- Sede Electrónica del Catastro (OVC: Consulta_CPMRC, Consulta_RCCOOR, Consulta_DNPRC)
- Plan Básico Autonómico (PBA) y Ordenación del Territorio vía IDEG ArcGIS REST (MapServer/identify)
- SIOTUGA (Planeamiento Municipal de Galicia) vía OGC WMS 1.3.0 (GetCapabilities + GetFeatureInfo GML)
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

try:
    from pyproj import Transformer
except ImportError:
    Transformer = None  # type: ignore[assignment]

mcp = MCPServer("urbanismo-galicia-ogc")

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
IDEG_PBA_BASE = "https://ideg.xunta.gal/servizos/rest/services"
SIOTUGA_BASE = "https://siotuga.xunta.gal/siotuga"
CATASTRO_COORD_BASE = (
    "https://ovc.catastro.meh.es/ovcservweb/ovcswlocalizacionrc/ovccoordenadas.asmx"
)
CATASTRO_CALLE_BASE = (
    "https://ovc.catastro.meh.es/ovcservweb/ovcswlocalizacionrc/ovccallejero.asmx"
)

PBA_ORDENACION_SERVICES: list[str] = [
    "PBA/ModeloAsentamento",
    "PBA/EntidadesPoboacion_PBA",
    "PBA/OrdenacionTerritorio_POL",
    "PBA/OrdenacionTerritorio_PEOSE",
    "PBA/OrdenacionTerritorio_PIA_PRS",
    "PBA/OrdenacionTerritorio_PLS",
    "PBA/OrdenacionTerritorio_PTI_PTE",
    "PBA/LimAdmin_DemarcacionsHidrograficas",
]

PBA_SECTORIAL_SERVICES: list[str] = [
    "PBA/Afeccions_PatrimonioCultural",
    "PBA/Afeccions_Augas",
    "PBA/Afeccions_Costas",
    "PBA/Afeccions_Transporte",
    "PBA/Afeccions_Aeroportos",
    "PBA/Afeccions_Defensa",
    "PBA/Afeccions_Enerxia",
    "PBA/Afeccions_Forestal",
    "PBA/Afeccions_MedioAmbiente_CN",
    "PBA/Afeccions_MontesVecinais",
    "PBA/Afeccions_Paisaxe_CP",
    "PBA/Afeccions_Portos",
    "PBA/Afeccions_Telecomunicacions",
    "PBA/Afeccions_Agropecuaria_Faixas",
    "PBA/Afeccions_ConcentracionsParcelarias",
    "PBA/Afeccions_DepuracionAugas",
    "PBA/Afeccions_outras_Acustica",
    "PBA/Afeccions_outras_Aeroportos",
    "PBA/Afeccions_outras_AreasIncendiadas",
    "PBA/Afeccions_outras_Augas",
    "PBA/Afeccions_outras_ConcentracionsParcelarias",
    "PBA/Afeccions_outras_ConcesionsMineiras",
    "PBA/Afeccions_outras_Costas",
    "PBA/Afeccions_outras_Forestal_Faixas",
    "PBA/Afeccions_outras_MedioAmbiente_CN",
    "PBA/Afeccions_outras_Portos",
    "PBA/Afeccions_outras_Riscos",
    "PBA/Afeccions_outras_Riscos_DEV",
]

PBA_BASICO_SERVICES: list[str] = [
    "PBA/ModeloAsentamento",
    "PBA/OrdenacionTerritorio_POL",
    "PBA/OrdenacionTerritorio_PEOSE",
    "PBA/OrdenacionTerritorio_PIA_PRS",
    "PBA/OrdenacionTerritorio_PLS",
    "PBA/OrdenacionTerritorio_PTI_PTE",
    "PBA/Afeccions_PatrimonioCultural",
    "PBA/Afeccions_Augas",
    "PBA/Afeccions_Costas",
    "PBA/Afeccions_Transporte",
    "PBA/Afeccions_Forestal",
    "PBA/Afeccions_MedioAmbiente_CN",
    "PBA/Afeccions_Paisaxe_CP",
    "PBA/Afeccions_outras_Riscos",
    "PBA/Afeccions_outras_Riscos_DEV",
]

# Caché en memoria de capacidades WMS por codine para evitar descargas repetidas
_SIOTUGA_CAPABILITIES_CACHE: dict[str, dict[str, Any]] = {}


def _clean_rc(rc: str) -> str:
    return re.sub(r"\s+", "", rc or "").upper()


def _transform_coords(x: float, y: float, src_srs: str, dst_srs: str) -> tuple[float, float]:
    src = src_srs.upper().strip()
    dst = dst_srs.upper().strip()
    if src == dst:
        return x, y
    if Transformer is None:
        raise RuntimeError(
            "pyproj no está instalado en el entorno del servidor MCP para transformar coordenadas."
        )
    transformer = Transformer.from_crs(src, dst, always_xy=True)
    nx, ny = transformer.transform(x, y)
    return float(nx), float(ny)


def _normalize_xy_to_25829(
    x: float, y: float, srs: str
) -> tuple[float, float, list[str]]:
    notes: list[str] = []
    norm_srs = (srs or "EPSG:25829").upper().strip()
    if norm_srs in {"4326", "EPSG:4326", "WGS84"}:
        norm_srs = "EPSG:4326"
        # Si alguien pasa (lat, lon) invertidos para Galicia (lat ~41.8..43.8, lon ~-9.3..-6.7)
        if x > 0 and y < 0:
            x, y = y, x
            notes.append(
                "Coordenadas EPSG:4326 detectadas en orden (lat, lon); intercambiadas a (lon, lat)."
            )
    elif norm_srs in {"25829", "EPSG:25829"}:
        norm_srs = "EPSG:25829"
    elif norm_srs in {"25830", "EPSG:25830"}:
        norm_srs = "EPSG:25830"
    x29, y29 = _transform_coords(x, y, norm_srs, "EPSG:25829")
    return round(x29, 2), round(y29, 2), notes


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


async def _catastro_coords_from_rc(
    client: httpx.AsyncClient, rc: str, srs: str = "EPSG:25829"
) -> dict[str, Any]:
    rc14 = _clean_rc(rc)[:14]
    if len(rc14) < 14:
        raise ValueError("La Referencia Catastral debe tener al menos 14 caracteres.")
    url = f"{CATASTRO_COORD_BASE}/Consulta_CPMRC"
    resp = await client.get(
        url,
        params={"Provincia": "", "Municipio": "", "SRS": srs, "RC": rc14},
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    err = root.find(".//{http://www.catastro.meh.es/}des")
    if err is not None and err.text:
        raise ValueError(f"Catastro OVC error: {err.text.strip()}")
    xcen = root.find(".//{http://www.catastro.meh.es/}xcen")
    ycen = root.find(".//{http://www.catastro.meh.es/}ycen")
    ldt = root.find(".//{http://www.catastro.meh.es/}ldt")
    if xcen is None or ycen is None or not xcen.text or not ycen.text:
        raise ValueError(f"Catastro no devolvió coordenadas para la RC {rc14}.")
    return {
        "rc_parcela": rc14,
        "x": float(xcen.text),
        "y": float(ycen.text),
        "srs": srs,
        "direccion_catastral": ldt.text.strip() if ldt is not None and ldt.text else "",
    }


async def _catastro_rc_from_coords(
    client: httpx.AsyncClient, x: float, y: float, srs: str = "EPSG:25829"
) -> dict[str, Any]:
    url = f"{CATASTRO_COORD_BASE}/Consulta_RCCOOR"
    resp = await client.get(
        url,
        params={
            "SRS": srs,
            "Coordenada_X": str(x),
            "Coordenada_Y": str(y),
        },
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    err = root.find(".//{http://www.catastro.meh.es/}des")
    if err is not None and err.text:
        return {"error": err.text.strip()}
    pc1 = root.find(".//{http://www.catastro.meh.es/}pc1")
    pc2 = root.find(".//{http://www.catastro.meh.es/}pc2")
    ldt = root.find(".//{http://www.catastro.meh.es/}ldt")
    if pc1 is None or pc2 is None or not pc1.text or not pc2.text:
        return {"error": "No se encontró parcela catastral en esas coordenadas."}
    return {
        "rc_parcela": f"{pc1.text.strip()}{pc2.text.strip()}",
        "direccion_catastral": ldt.text.strip() if ldt is not None and ldt.text else "",
    }


async def _catastro_datos_no_protegidos(
    client: httpx.AsyncClient, rc: str
) -> dict[str, Any]:
    rc_clean = _clean_rc(rc)
    url = f"{CATASTRO_CALLE_BASE}/Consulta_DNPRC"
    resp = await client.get(
        url, params={"Provincia": "", "Municipio": "", "RC": rc_clean}
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = "{http://www.catastro.meh.es/}"
    err = root.find(f".//{ns}des")
    if err is not None and err.text:
        return {"error": err.text.strip()}

    inmuebles: list[dict[str, Any]] = []
    for bi in root.findall(f".//{ns}bi"):
        rc_el = bi.find(f".//{ns}rc")
        rc_full = ""
        if rc_el is not None:
            rc_full = "".join(
                (rc_el.findtext(f"{ns}{k}") or "").strip()
                for k in ("pc1", "pc2", "car", "cc1", "cc2")
            )
        uso = (bi.findtext(f".//{ns}luso") or "").strip()
        sup = (bi.findtext(f".//{ns}sfc") or "").strip()
        ant = (bi.findtext(f".//{ns}ant") or "").strip()
        ldt = (bi.findtext(f".//{ns}ldt") or "").strip()
        inmuebles.append(
            {
                "rc": rc_full,
                "uso": uso,
                "superficie_m2": sup,
                "ano_construccion": ant,
                "localizacion": ldt,
            }
        )

    if not inmuebles:
        for rcdnp in root.findall(f".//{ns}rcdnp"):
            rc_el = rcdnp.find(f"{ns}rc")
            rc_full = ""
            if rc_el is not None:
                rc_full = "".join(
                    (rc_el.findtext(f"{ns}{k}") or "").strip()
                    for k in ("pc1", "pc2", "car", "cc1", "cc2")
                )
            loint = rcdnp.find(f".//{ns}loint")
            planta_puerta = ""
            if loint is not None:
                es = (loint.findtext(f"{ns}es") or "").strip()
                pt = (loint.findtext(f"{ns}pt") or "").strip()
                pu = (loint.findtext(f"{ns}pu") or "").strip()
                planta_puerta = f"Es:{es} Pt:{pt} Pu:{pu}".strip()
            dp = (rcdnp.findtext(f".//{ns}dp") or "").strip()
            inmuebles.append(
                {
                    "rc": rc_full,
                    "planta_puerta": planta_puerta,
                    "codigo_postal": dp,
                }
            )

    return {
        "rc_consultada": rc_clean,
        "total_bienes": len(inmuebles),
        "bienes": inmuebles[:25],
        "truncado": len(inmuebles) > 25,
    }


async def _identify_ideg_service(
    client: httpx.AsyncClient, service_name: str, x29: float, y29: float, tol: int = 5
) -> dict[str, Any]:
    extent = f"{x29 - 50},{y29 - 50},{x29 + 50},{y29 + 50}"
    url = f"{IDEG_PBA_BASE}/{service_name}/MapServer/identify"
    params = {
        "f": "json",
        "geometry": f"{x29},{y29}",
        "geometryType": "esriGeometryPoint",
        "sr": "25829",
        "layers": "all",
        "tolerance": str(tol),
        "mapExtent": extent,
        "imageDisplay": "400,400,96",
        "returnGeometry": "false",
    }
    try:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            return {"service": service_name, "error": str(data["error"]), "hits": []}
        hits: list[dict[str, Any]] = []
        seen: set[tuple[Any, str, str]] = set()
        for item in data.get("results", []):
            attrs = dict(item.get("attributes") or {})
            attrs.pop("SHAPE", None)
            attrs.pop("Shape", None)
            attrs.pop("OBJECTID", None)
            key = (
                item.get("layerId"),
                str(item.get("value", "")),
                json.dumps(attrs, sort_keys=True, ensure_ascii=False),
            )
            if key in seen:
                continue
            seen.add(key)
            hits.append(
                {
                    "layer_id": item.get("layerId"),
                    "layer_name": item.get("layerName"),
                    "value": item.get("value"),
                    "attributes": attrs,
                }
            )
        return {"service": service_name, "hits": hits}
    except Exception as exc:
        return {"service": service_name, "error": str(exc), "hits": []}


async def _resolve_concello_galicia(
    client: httpx.AsyncClient, x29: float, y29: float
) -> dict[str, Any]:
    res = await _identify_ideg_service(client, "PBA/ModeloAsentamento", x29, y29, tol=2)
    for hit in res.get("hits", []):
        attrs = hit.get("attributes") or {}
        cod = str(attrs.get("CODCONC") or attrs.get("CODIGOINE") or "").strip()
        if cod:
            return {
                "codine": cod,
                "concello": attrs.get("CONCELLO") or attrs.get("NOMECONCEL") or "",
                "provincia": attrs.get("PROVINCIA") or "",
                "comarca": attrs.get("COMARCA") or "",
                "asentamiento_pba": attrs.get("ASENTDOT") or "",
            }
    return {}


async def _get_siotuga_capabilities(
    client: httpx.AsyncClient, codine: str
) -> dict[str, Any]:
    cod = re.sub(r"\D", "", codine or "").zfill(5)
    if cod in _SIOTUGA_CAPABILITIES_CACHE:
        return _SIOTUGA_CAPABILITIES_CACHE[cod]

    wms_url = f"{SIOTUGA_BASE}/ws"
    resp = await client.get(
        wms_url,
        params={
            "codine": cod,
            "SERVICE": "WMS",
            "VERSION": "1.3.0",
            "REQUEST": "GetCapabilities",
        },
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"wms": "http://www.opengis.net/wms"}

    vectoriales: list[dict[str, str]] = []
    raster: list[dict[str, str]] = []
    for lyr in root.findall(".//wms:Layer", ns):
        name_el = lyr.find("wms:Name", ns)
        title_el = lyr.find("wms:Title", ns)
        if name_el is None or not name_el.text:
            continue
        name = name_el.text.strip()
        if name == "SIOTUGA":
            continue
        queryable = lyr.attrib.get("queryable", "0") == "1"
        info = {
            "name": name,
            "title": title_el.text.strip() if title_el is not None and title_el.text else name,
            "queryable": str(queryable),
            **_parse_siotuga_layer_name(name),
        }
        if "_TILEINDEX_" in name or "_PORD_" in name:
            raster.append(info)
        elif queryable:
            vectoriales.append(info)

    result = {
        "codine": cod,
        "wms_capabilities_url": f"{wms_url}?codine={cod}&SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities",
        "capas_vectoriales": vectoriales,
        "capas_raster": raster,
    }
    _SIOTUGA_CAPABILITIES_CACHE[cod] = result
    return result


def _parse_siotuga_layer_name(name: str) -> dict[str, str]:
    # Ejemplo: _15030_PXOM_201302_AD_3CLAS_27775 o _15030_MP_202405_AD_1DEL_28655
    m = re.match(
        r"^_(\d{5})_(.+?)_(\d{6})_([A-Z]+)_([^_]+?)(?:_(\d+))?$", name
    )
    if not m:
        return {}
    tipo_map = {
        "3CLAS": "Clasificación de suelo",
        "1DEL": "Delimitación / Ámbito",
        "2ORD": "Ordenación",
        "PORD_02CL": "Plano de ordenación (ráster)",
    }
    tipo_raw = m.group(5)
    return {
        "instrumento": m.group(2),
        "fecha_aprobacion": m.group(3),
        "fase": m.group(4),
        "tipo_capa": tipo_map.get(tipo_raw, tipo_raw),
        "iddoc": m.group(6) or "",
    }


async def _query_siotuga_layer(
    client: httpx.AsyncClient, codine: str, layer_name: str, x29: float, y29: float
) -> dict[str, Any]:
    bbox = f"{x29 - 50},{y29 - 50},{x29 + 50},{y29 + 50}"
    url = f"{SIOTUGA_BASE}/ws"
    params = {
        "codine": codine,
        "SERVICE": "WMS",
        "VERSION": "1.3.0",
        "REQUEST": "GetFeatureInfo",
        "LAYERS": layer_name,
        "QUERY_LAYERS": layer_name,
        "CRS": "EPSG:25829",
        "BBOX": bbox,
        "WIDTH": "101",
        "HEIGHT": "101",
        "I": "50",
        "J": "50",
        "INFO_FORMAT": "application/vnd.ogc.gml",
        "FEATURE_COUNT": "10",
    }
    try:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        features: list[dict[str, str]] = []
        for lyr_node in root:
            if not _strip_ns(lyr_node.tag).endswith("_layer"):
                continue
            for feat_node in lyr_node:
                if not _strip_ns(feat_node.tag).endswith("_feature"):
                    continue
                attrs: dict[str, str] = {}
                for child in feat_node:
                    tag = _strip_ns(child.tag)
                    if tag in {"boundedBy", "Box", "coordinates", "gid"}:
                        continue
                    val = (child.text or "").strip()
                    if val:
                        attrs[tag] = val
                if attrs:
                    features.append(attrs)
        return {
            "layer": layer_name,
            "meta": _parse_siotuga_layer_name(layer_name),
            "features": features,
        }
    except Exception as exc:
        return {"layer": layer_name, "error": str(exc), "features": []}


async def _resolve_location(
    client: httpx.AsyncClient,
    referencia_catastral: str,
    x: float | None,
    y: float | None,
    srs: str,
) -> dict[str, Any]:
    rc = _clean_rc(referencia_catastral)
    notes: list[str] = []
    catastro_info: dict[str, Any] = {}

    if rc:
        coord_data = await _catastro_coords_from_rc(client, rc, "EPSG:25829")
        x29, y29 = coord_data["x"], coord_data["y"]
        catastro_info = coord_data
        try:
            dnprc = await _catastro_datos_no_protegidos(client, rc)
            catastro_info["datos_inmuebles"] = dnprc
        except Exception as exc:
            catastro_info["datos_inmuebles_error"] = str(exc)
    elif x is not None and y is not None:
        x29, y29, coord_notes = _normalize_xy_to_25829(x, y, srs)
        notes.extend(coord_notes)
        catastro_info = await _catastro_rc_from_coords(client, x29, y29, "EPSG:25829")
        catastro_info["x"] = x29
        catastro_info["y"] = y29
        catastro_info["srs"] = "EPSG:25829"
    else:
        raise ValueError(
            "Debes indicar una `referencia_catastral` o unas coordenadas (`x`, `y`)."
        )

    lon, lat = (None, None)
    try:
        lon, lat = _transform_coords(x29, y29, "EPSG:25829", "EPSG:4326")
        lon, lat = round(lon, 6), round(lat, 6)
    except Exception:
        pass

    concello_info = await _resolve_concello_galicia(client, x29, y29)
    return {
        "x_25829": x29,
        "y_25829": y29,
        "lon_4326": lon,
        "lat_4326": lat,
        "notas_coordenadas": notes,
        "catastro": catastro_info,
        "concello_galicia": concello_info,
    }


@mcp.tool()
async def localizar_parcela_catastro(
    referencia_catastral: str = "",
    x: float | None = None,
    y: float | None = None,
    srs: str = "EPSG:25829",
) -> str:
    """Localiza una parcela en Catastro (OVC) y obtiene sus coordenadas EPSG:25829/EPSG:4326,
    datos catastrales no protegidos y código INE del concello gallego.

    Usa este paso cuando dispongas de Referencia Catastral o coordenadas (UTM ETRS89 huso 29
    o WGS84 EPSG:4326) y necesites resolver el municipio (`codine`) y las coordenadas oficiales.
    """
    async with httpx.AsyncClient(headers=HEADERS, timeout=15.0, follow_redirects=True) as client:
        loc = await _resolve_location(client, referencia_catastral, x, y, srs)
    return json.dumps(loc, indent=2, ensure_ascii=False)


@mcp.tool()
async def consultar_pba_afecciones(
    referencia_catastral: str = "",
    x: float | None = None,
    y: float | None = None,
    srs: str = "EPSG:25829",
    grupo: str = "todas",
    tolerancia_m: int = 5,
) -> str:
    """Consulta las capas oficiales del Plan Básico Autonómico (PBA) y Ordenación del Territorio
    en la IDEG (ideg.xunta.gal) mediante ArcGIS REST `identify` sobre un punto o Referencia Catastral.

    Parámetros:
    - referencia_catastral: RC de 14 o 20 caracteres (opcional si se indican x, y).
    - x, y: Coordenadas en el sistema indicado en `srs` (en EPSG:4326: x=longitud, y=latitud).
    - srs: 'EPSG:25829' (por defecto, UTM ETRS89 huso 29N) o 'EPSG:4326' / 'EPSG:25830'.
    - grupo: 'todas' (completo), 'basico' (asentamientos, ordenación, patrimonio, aguas, costas, transporte, riesgos),
      'ordenacion' (asentamientos y POL/PEOSE/PIA/PLS/PTI) o 'sectorial' (todas las afecciones sectoriales).
    - tolerancia_m: Tolerancia de búsqueda en píxeles/entorno (por defecto 5).
    """
    grupo_norm = (grupo or "todas").lower().strip()
    if grupo_norm == "basico":
        services = PBA_BASICO_SERVICES
    elif grupo_norm == "ordenacion":
        services = PBA_ORDENACION_SERVICES
    elif grupo_norm == "sectorial":
        services = PBA_SECTORIAL_SERVICES
    else:
        services = PBA_ORDENACION_SERVICES + PBA_SECTORIAL_SERVICES

    async with httpx.AsyncClient(headers=HEADERS, timeout=15.0, follow_redirects=True) as client:
        loc = await _resolve_location(client, referencia_catastral, x, y, srs)
        x29, y29 = loc["x_25829"], loc["y_25829"]
        results = await asyncio.gather(
            *[
                _identify_ideg_service(client, svc, x29, y29, tol=tolerancia_m)
                for svc in services
            ]
        )

    afecciones_activas = [r for r in results if r.get("hits")]
    errores = [
        {"service": r["service"], "error": r["error"]}
        for r in results
        if r.get("error")
    ]
    payload = {
        "ubicacion": {
            "x_25829": x29,
            "y_25829": y29,
            "lon_4326": loc["lon_4326"],
            "lat_4326": loc["lat_4326"],
            "rc_parcela": loc["catastro"].get("rc_parcela", ""),
            "direccion_catastral": loc["catastro"].get("direccion_catastral", ""),
            "concello": loc["concello_galicia"],
        },
        "grupo_consultado": grupo_norm,
        "servicios_consultados": len(services),
        "afecciones_detectadas": afecciones_activas,
        "servicios_sin_afeccion": len(services) - len(afecciones_activas) - len(errores),
        "errores": errores,
        "visor_oficial": "https://mapas.xunta.gal/visores/pba/",
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


@mcp.tool()
async def listar_capas_siotuga_concello(
    codine: str = "", nombre_concello: str = ""
) -> str:
    """Lista los instrumentos de planeamiento urbanístico y capas WMS disponibles en SIOTUGA
    para un concello gallego (por código INE de 5 dígitos, ej. '15030', o por nombre).
    """
    async with httpx.AsyncClient(headers=HEADERS, timeout=15.0, follow_redirects=True) as client:
        coincidencias: list[dict[str, Any]] = []
        cod = re.sub(r"\D", "", codine or "")
        if not cod and nombre_concello:
            resp = await client.get(
                f"{SIOTUGA_BASE}/v2/assets/siotuga/php/mapSearchConcellos.php",
                params={"term": nombre_concello.strip()},
            )
            resp.raise_for_status()
            coincidencias = resp.json()
            if not coincidencias:
                return json.dumps(
                    {
                        "error": f"No se encontró ningún concello para '{nombre_concello}'.",
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            cod = str(coincidencias[0]["codconc"])
        if not cod:
            raise ValueError("Debes indicar `codine` (ej. '15030') o `nombre_concello`.")

        caps = await _get_siotuga_capabilities(client, cod)
        if coincidencias:
            caps["concellos_encontrados"] = coincidencias
        caps["portal_siotuga"] = f"{SIOTUGA_BASE}/inventario"
    return json.dumps(caps, indent=2, ensure_ascii=False)


@mcp.tool()
async def consultar_siotuga_planeamiento(
    referencia_catastral: str = "",
    x: float | None = None,
    y: float | None = None,
    srs: str = "EPSG:25829",
    codine: str = "",
    capas: list[str] | None = None,
) -> str:
    """Consulta el planeamiento urbanístico municipal en SIOTUGA (WMS 1.3.0 GetFeatureInfo GML)
    para una parcela o coordenada en Galicia.

    Resuelve automáticamente la Referencia Catastral, coordenadas EPSG:25829 y código INE
    del concello si no se indican, descarga las capas vectoriales del planeamiento municipal
    y devuelve la clasificación del suelo (`cla_ley`, `cat_ley`, `cat_plan`, instrumento, etc.).
    """
    async with httpx.AsyncClient(headers=HEADERS, timeout=15.0, follow_redirects=True) as client:
        loc = await _resolve_location(client, referencia_catastral, x, y, srs)
        x29, y29 = loc["x_25829"], loc["y_25829"]
        cod = re.sub(r"\D", "", codine or "") or str(
            loc["concello_galicia"].get("codine") or ""
        )
        if not cod:
            return json.dumps(
                {
                    "error": "No se pudo determinar el código INE del concello para consultar SIOTUGA.",
                    "ubicacion": loc,
                },
                indent=2,
                ensure_ascii=False,
            )

        caps = await _get_siotuga_capabilities(client, cod)
        target_layers = (
            capas
            if capas
            else [c["name"] for c in caps.get("capas_vectoriales", [])]
        )

        if not target_layers:
            return json.dumps(
                {
                    "ubicacion": loc,
                    "codine": cod,
                    "mensaje": "SIOTUGA no expone capas vectoriales consultables para este concello (puede carecer de PXOM incorporado o regirse por el PBA).",
                    "wms_capabilities_url": caps["wms_capabilities_url"],
                },
                indent=2,
                ensure_ascii=False,
            )

        queries = await asyncio.gather(
            *[
                _query_siotuga_layer(client, cod, lyr, x29, y29)
                for lyr in target_layers
            ]
        )

    resultados = [q for q in queries if q.get("features")]
    errores = [q for q in queries if q.get("error")]
    payload = {
        "ubicacion": {
            "x_25829": x29,
            "y_25829": y29,
            "lon_4326": loc["lon_4326"],
            "lat_4326": loc["lat_4326"],
            "rc_parcela": loc["catastro"].get("rc_parcela", ""),
            "direccion_catastral": loc["catastro"].get("direccion_catastral", ""),
            "concello": loc["concello_galicia"],
        },
        "codine": cod,
        "capas_consultadas": len(target_layers),
        "planeamiento_detectado": resultados,
        "errores": errores,
        "wms_capabilities_url": caps["wms_capabilities_url"],
        "visor_siotuga": f"{SIOTUGA_BASE}/carto",
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


@mcp.tool()
async def ficha_urbanistica_completa(
    referencia_catastral: str = "",
    x: float | None = None,
    y: float | None = None,
    srs: str = "EPSG:25829",
    grupo_pba: str = "todas",
) -> str:
    """Genera una ficha urbanística preliminar completa en Galicia combinando:
    1) Catastro (localización, coordenadas EPSG:25829/4326 y datos básicos no protegidos)
    2) SIOTUGA (planeamiento municipal vigente/modificaciones puntuales y clasificación del suelo)
    3) Plan Básico Autonómico - PBA (asentamientos, ordenación territorial y afecciones sectoriales).
    """
    grupo_norm = (grupo_pba or "todas").lower().strip()
    if grupo_norm == "basico":
        pba_services = PBA_BASICO_SERVICES
    elif grupo_norm == "ordenacion":
        pba_services = PBA_ORDENACION_SERVICES
    elif grupo_norm == "sectorial":
        pba_services = PBA_SECTORIAL_SERVICES
    else:
        pba_services = PBA_ORDENACION_SERVICES + PBA_SECTORIAL_SERVICES

    async with httpx.AsyncClient(headers=HEADERS, timeout=15.0, follow_redirects=True) as client:
        loc = await _resolve_location(client, referencia_catastral, x, y, srs)
        x29, y29 = loc["x_25829"], loc["y_25829"]
        cod = str(loc["concello_galicia"].get("codine") or "")

        pba_task = asyncio.gather(
            *[_identify_ideg_service(client, svc, x29, y29, tol=5) for svc in pba_services]
        )

        async def _run_siotuga() -> dict[str, Any]:
            if not cod:
                return {"error": "No se pudo resolver el codine del concello."}
            caps = await _get_siotuga_capabilities(client, cod)
            lyrs = [c["name"] for c in caps.get("capas_vectoriales", [])]
            if not lyrs:
                return {
                    "codine": cod,
                    "mensaje": "Sin capas vectoriales consultables en SIOTUGA (revisar PBA).",
                    "wms_capabilities_url": caps["wms_capabilities_url"],
                    "planeamiento_detectado": [],
                }
            res = await asyncio.gather(
                *[_query_siotuga_layer(client, cod, lyr, x29, y29) for lyr in lyrs]
            )
            return {
                "codine": cod,
                "capas_consultadas": len(lyrs),
                "planeamiento_detectado": [q for q in res if q.get("features")],
                "errores": [q for q in res if q.get("error")],
                "wms_capabilities_url": caps["wms_capabilities_url"],
            }

        pba_results, siotuga_result = await asyncio.gather(pba_task, _run_siotuga())

    afecciones_pba = [r for r in pba_results if r.get("hits")]
    errores_pba = [
        {"service": r["service"], "error": r["error"]}
        for r in pba_results
        if r.get("error")
    ]

    ficha = {
        "resumen_localizacion": loc,
        "siotuga_planeamiento_municipal": siotuga_result,
        "pba_afecciones": {
            "grupo": grupo_norm,
            "servicios_consultados": len(pba_services),
            "afecciones_detectadas": afecciones_pba,
            "errores": errores_pba,
        },
        "enlaces_oficiales": {
            "visor_pba": "https://mapas.xunta.gal/visores/pba/",
            "visor_siotuga": f"{SIOTUGA_BASE}/carto",
            "sede_catastro": "https://www1.sedecatastro.gob.es/",
        },
        "aviso_tecnico": (
            "Consulta orientativa basada en el centroide catastral o coordenada puntual "
            "sobre los servicios públicos IDEG/PBA y SIOTUGA. Para parcelas extensas o bordes "
            "de afección, verificar la geometría completa de parcela en los visores oficiales "
            "y en los documentos normativos vigentes del PXOM/PBA."
        ),
    }
    return json.dumps(ficha, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="stdio")
