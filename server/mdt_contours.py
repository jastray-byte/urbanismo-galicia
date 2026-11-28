"""Descarga del MDT 2m (IDEG PNOA) y generación adaptativa de curvas de nivel para parcelas."""

from __future__ import annotations

import io
import math
from collections import defaultdict
from typing import Any

import httpx
from PIL import Image

IDEG_MDT2_EXPORT_URL = (
    "https://ideg.xunta.gal/servizos/rest/services/Elevacions/Mdt2_PNOA09_10/ImageServer/exportImage"
)

CANDIDATE_STEPS_M = [0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0]
MASTER_STEP_MAP = {
    0.25: 1.0,
    0.5: 2.0,
    1.0: 5.0,
    2.0: 10.0,
    5.0: 20.0,
    10.0: 50.0,
    20.0: 100.0,
}


def _point_in_ring(x: float, y: float, ring: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(ring)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi
        ):
            inside = not inside
        j = i
    return inside


def _point_in_parcel(
    x: float,
    y: float,
    exteriors: list[list[tuple[float, float]]],
    interiors: list[list[tuple[float, float]]],
) -> bool:
    if not any(_point_in_ring(x, y, r) for r in exteriors):
        return False
    if any(_point_in_ring(x, y, r) for r in interiors):
        return False
    return True


def _choose_equidistance(delta_z: float) -> tuple[float, float, str]:
    """Selecciona equidistancia óptima buscando ~4-12 curvas útiles dentro de la parcela."""
    if delta_z < 0.30:
        return (
            0.0,
            0.0,
            "Terreno sensiblemente llano (desnivel < 0,30 m en MDT 2m): se omiten curvas para evitar ruido y se anotan cotas puntuales.",
        )
    for step in CANDIDATE_STEPS_M:
        if delta_z / step <= 12.0:
            master = MASTER_STEP_MAP.get(step, step * 5.0)
            return (
                step,
                master,
                f"Equidistancia automática {step:g} m (maestras cada {master:g} m) ajustada al desnivel de {delta_z:.2f} m.",
            )
    return (
        20.0,
        100.0,
        f"Equidistancia automática 20 m (maestras cada 100 m) para fuerte desnivel ({delta_z:.2f} m).",
    )


def _bilinear_sample(
    grid: list[list[float]],
    xmin: float,
    ymax: float,
    dx: float,
    dy: float,
    x: float,
    y: float,
) -> float | None:
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    if rows < 2 or cols < 2:
        return None
    fx = (x - xmin) / dx - 0.5
    fy = (ymax - y) / dy - 0.5
    c0 = max(0, min(cols - 2, int(math.floor(fx))))
    r0 = max(0, min(rows - 2, int(math.floor(fy))))
    tx = max(0.0, min(1.0, fx - c0))
    ty = max(0.0, min(1.0, fy - r0))

    z00 = grid[r0][c0]
    z10 = grid[r0][c0 + 1]
    z01 = grid[r0 + 1][c0]
    z11 = grid[r0 + 1][c0 + 1]
    if min(z00, z10, z01, z11) < -100.0:
        return None
    z_top = z00 * (1.0 - tx) + z10 * tx
    z_bot = z01 * (1.0 - tx) + z11 * tx
    return round(z_top * (1.0 - ty) + z_bot * ty, 2)


def _rdp_simplify(pts: list[tuple[float, float]], eps: float = 0.12) -> list[tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    x1, y1 = pts[0]
    x2, y2 = pts[-1]
    dx = x2 - x1
    dy = y2 - y1
    denom = math.hypot(dx, dy)
    max_d = -1.0
    idx = 0
    for i in range(1, len(pts) - 1):
        px, py = pts[i]
        if denom == 0.0:
            d = math.hypot(px - x1, py - y1)
        else:
            d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / denom
        if d > max_d:
            max_d = d
            idx = i
    if max_d > eps:
        left = _rdp_simplify(pts[: idx + 1], eps)
        right = _rdp_simplify(pts[idx:], eps)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def _marching_squares_level(
    grid: list[list[float]],
    xmin: float,
    ymax: float,
    dx: float,
    dy: float,
    level: float,
) -> list[tuple[list[tuple[float, float]], bool]]:
    """Extrae polilíneas continuas (abiertas o cerradas) para una cota `level`."""
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []

    def interp(p1: tuple[float, float], z1: float, p2: tuple[float, float], z2: float) -> tuple[float, float]:
        dz = z2 - z1
        t = 0.5 if abs(dz) < 1e-9 else (level - z1) / dz
        t = max(0.0, min(1.0, t))
        return (
            round(p1[0] + t * (p2[0] - p1[0]), 3),
            round(p1[1] + t * (p2[1] - p1[1]), 3),
        )

    for r in range(rows - 1):
        y_top = ymax - (r + 0.5) * dy
        y_bot = ymax - (r + 1.5) * dy
        for c in range(cols - 1):
            z0 = grid[r][c]       # top-left
            z1 = grid[r][c + 1]   # top-right
            z2 = grid[r + 1][c + 1]  # bottom-right
            z3 = grid[r + 1][c]   # bottom-left
            if min(z0, z1, z2, z3) < -100.0:
                continue

            b0 = z0 >= level
            b1 = z1 >= level
            b2 = z2 >= level
            b3 = z3 >= level
            case = (8 if b0 else 0) | (4 if b1 else 0) | (2 if b2 else 0) | (1 if b3 else 0)
            if case == 0 or case == 15:
                continue

            x_left = xmin + (c + 0.5) * dx
            x_right = xmin + (c + 1.5) * dx
            p0 = (x_left, y_top)
            p1 = (x_right, y_top)
            p2 = (x_right, y_bot)
            p3 = (x_left, y_bot)

            # Puntos sobre aristas: 0=top(p0-p1), 1=right(p1-p2), 2=bottom(p3-p2), 3=left(p0-p3)
            edges: dict[int, tuple[float, float]] = {}
            if b0 != b1:
                edges[0] = interp(p0, z0, p1, z1)
            if b1 != b2:
                edges[1] = interp(p1, z1, p2, z2)
            if b3 != b2:
                edges[2] = interp(p3, z3, p2, z2)
            if b0 != b3:
                edges[3] = interp(p0, z0, p3, z3)

            if case in (1, 14):
                segments.append((edges[3], edges[2]))
            elif case in (2, 13):
                segments.append((edges[2], edges[1]))
            elif case in (3, 12):
                segments.append((edges[3], edges[1]))
            elif case in (4, 11):
                segments.append((edges[0], edges[1]))
            elif case in (6, 9):
                segments.append((edges[0], edges[2]))
            elif case in (7, 8):
                segments.append((edges[3], edges[0]))
            elif case == 5:
                center = 0.25 * (z0 + z1 + z2 + z3)
                if center >= level:
                    segments.append((edges[3], edges[0]))
                    segments.append((edges[2], edges[1]))
                else:
                    segments.append((edges[3], edges[2]))
                    segments.append((edges[0], edges[1]))
            elif case == 10:
                center = 0.25 * (z0 + z1 + z2 + z3)
                if center >= level:
                    segments.append((edges[0], edges[1]))
                    segments.append((edges[3], edges[2]))
                else:
                    segments.append((edges[3], edges[0]))
                    segments.append((edges[2], edges[1]))

    if not segments:
        return []

    # Encadenar segmentos en polilíneas continuas
    adj: dict[tuple[float, float], list[int]] = defaultdict(list)
    for idx, (a, b) in enumerate(segments):
        if a == b:
            continue
        adj[a].append(idx)
        adj[b].append(idx)

    used = [False] * len(segments)
    polylines: list[tuple[list[tuple[float, float]], bool]] = []

    def trace_from(start_idx: int) -> list[tuple[float, float]]:
        used[start_idx] = True
        a, b = segments[start_idx]
        chain = [a, b]
        # Extender hacia adelante
        while True:
            cur = chain[-1]
            nxt_idx = next((i for i in adj[cur] if not used[i]), None)
            if nxt_idx is None:
                break
            used[nxt_idx] = True
            sa, sb = segments[nxt_idx]
            chain.append(sb if sa == cur else sa)
        # Extender hacia atrás
        while True:
            cur = chain[0]
            nxt_idx = next((i for i in adj[cur] if not used[i]), None)
            if nxt_idx is None:
                break
            used[nxt_idx] = True
            sa, sb = segments[nxt_idx]
            chain.insert(0, sb if sa == cur else sa)
        return chain

    # Primero cadenas abiertas (grado impar) para no partirlas
    for pt, idxs in list(adj.items()):
        if len(idxs) % 2 == 1:
            for i in idxs:
                if not used[i]:
                    chain = trace_from(i)
                    closed = chain[0] == chain[-1] and len(chain) >= 4
                    simp = _rdp_simplify(chain[:-1] if closed else chain)
                    if len(simp) >= (3 if closed else 2):
                        polylines.append((simp, closed))

    # Luego anillos cerrados restantes
    for i in range(len(segments)):
        if not used[i] and segments[i][0] != segments[i][1]:
            chain = trace_from(i)
            closed = chain[0] == chain[-1] and len(chain) >= 4
            simp = _rdp_simplify(chain[:-1] if closed else chain)
            if len(simp) >= (3 if closed else 2):
                polylines.append((simp, closed))

    return polylines


async def fetch_parcel_mdt_contours(
    client: httpx.AsyncClient,
    exteriors: list[list[tuple[float, float]]],
    interiors: list[list[tuple[float, float]]] | None = None,
    equidistancia_m: float = 0.0,
) -> dict[str, Any]:
    """Descarga el MDT 2m (IDEG PNOA) de la parcela y calcula estadísticas + curvas adaptativas."""
    interiors = interiors or []
    all_pts = [p for r in exteriors for p in r]
    if not all_pts:
        return {"disponible": False, "motivo": "Geometría de parcela vacía."}

    minx = min(p[0] for p in all_pts)
    maxx = max(p[0] for p in all_pts)
    miny = min(p[1] for p in all_pts)
    maxy = max(p[1] for p in all_pts)

    span = max(maxx - minx, maxy - miny, 20.0)
    margin = max(14.0, min(40.0, 0.15 * span))
    xmin = math.floor(minx - margin)
    xmax = math.ceil(maxx + margin)
    ymin = math.floor(miny - margin)
    ymax = math.ceil(maxy + margin)

    step = 2.0
    if (xmax - xmin) / step > 300 or (ymax - ymin) / step > 300:
        step = max((xmax - xmin) / 300.0, (ymax - ymin) / 300.0)
    w = max(8, int(round((xmax - xmin) / step)))
    h = max(8, int(round((ymax - ymin) / step)))
    dx = (xmax - xmin) / w
    dy = (ymax - ymin) / h

    resp = await client.get(
        IDEG_MDT2_EXPORT_URL,
        params={
            "bbox": f"{xmin},{ymin},{xmax},{ymax}",
            "bboxSR": "25829",
            "imageSR": "25829",
            "size": f"{w},{h}",
            "format": "tiff",
            "pixelType": "F32",
            "f": "image",
        },
    )
    resp.raise_for_status()
    img = Image.open(io.BytesIO(resp.content))
    flat = list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())
    if len(flat) != w * h:
        return {"disponible": False, "motivo": "Dimensiones inesperadas en raster MDT."}

    grid: list[list[float]] = [
        [float(flat[r * w + c]) for c in range(w)] for r in range(h)
    ]

    # Estadísticas estrictamente dentro de la parcela
    inside_pts: list[tuple[float, float, float]] = []
    slopes_pct: list[float] = []
    for r in range(h):
        py = ymax - (r + 0.5) * dy
        for c in range(w):
            z = grid[r][c]
            if z < -100.0:
                continue
            px = xmin + (c + 0.5) * dx
            if _point_in_parcel(px, py, exteriors, interiors):
                inside_pts.append((px, py, z))
                if r + 1 < h and c + 1 < w:
                    zx = grid[r][c + 1]
                    zy = grid[r + 1][c]
                    if zx > -100.0 and zy > -100.0:
                        gx = (zx - z) / dx
                        gy = (zy - z) / dy
                        slopes_pct.append(math.hypot(gx, gy) * 100.0)

    if not inside_pts:
        # Parcela más estrecha que una celda de 2 m: muestrear vértices
        for vx, vy in all_pts:
            zv = _bilinear_sample(grid, xmin, ymax, dx, dy, vx, vy)
            if zv is not None:
                inside_pts.append((vx, vy, zv))

    if not inside_pts:
        return {"disponible": False, "motivo": "Sin datos válidos de MDT en la parcela."}

    min_pt = min(inside_pts, key=lambda t: t[2])
    max_pt = max(inside_pts, key=lambda t: t[2])
    z_min = round(min_pt[2], 2)
    z_max = round(max_pt[2], 2)
    delta_z = round(z_max - z_min, 2)
    pend_media = round(sum(slopes_pct) / len(slopes_pct), 1) if slopes_pct else None
    pend_max = round(max(slopes_pct), 1) if slopes_pct else None

    # Cotas en vértices del contorno exterior principal
    ext0 = exteriors[0]
    ext_open = ext0[:-1] if len(ext0) > 3 and ext0[0] == ext0[-1] else ext0
    vertex_elevs: list[tuple[float, float, float]] = []
    for vx, vy in ext_open:
        zv = _bilinear_sample(grid, xmin, ymax, dx, dy, vx, vy)
        if zv is not None:
            vertex_elevs.append((vx, vy, zv))

    # Equidistancia automática o manual
    if equidistancia_m and equidistancia_m > 0:
        eq = float(equidistancia_m)
        master_eq = MASTER_STEP_MAP.get(eq, eq * 5.0)
        criterio = f"Equidistancia manual solicitada: {eq:g} m (maestras cada {master_eq:g} m)."
    else:
        eq, master_eq, criterio = _choose_equidistance(delta_z)

    contours: list[dict[str, Any]] = []
    if eq > 0:
        valid_grid = [z for row in grid for z in row if z > -100.0]
        gmin = min(valid_grid)
        gmax = max(valid_grid)
        start_k = math.ceil(gmin / eq)
        end_k = math.floor(gmax / eq)
        # Limitar número máximo de niveles por seguridad
        if end_k - start_k > 80:
            start_k = math.ceil(z_min / eq) - 2
            end_k = math.floor(z_max / eq) + 2

        for k in range(start_k, end_k + 1):
            lvl = round(k * eq, 3)
            ratio = lvl / master_eq if master_eq > 0 else 0.0
            is_master = master_eq > 0 and abs(ratio - round(ratio)) < 1e-4
            polys = _marching_squares_level(grid, xmin, ymax, dx, dy, lvl)
            for pts, closed in polys:
                seg_len = sum(
                    math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
                    for i in range(len(pts) - 1)
                )
                if closed and len(pts) > 2:
                    seg_len += math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
                if seg_len < 4.0:
                    continue
                contours.append(
                    {
                        "elevation": lvl,
                        "is_master": is_master,
                        "points": pts,
                        "closed": closed,
                    }
                )

    return {
        "disponible": True,
        "fuente": "IDEG Elevacions/Mdt2_PNOA09_10 (malla 2 m, orientativo)",
        "resolucion_m": round(dx, 2),
        "z_min_m": z_min,
        "z_max_m": z_max,
        "desnivel_m": delta_z,
        "punto_z_min": (round(min_pt[0], 2), round(min_pt[1], 2), z_min),
        "punto_z_max": (round(max_pt[0], 2), round(max_pt[1], 2), z_max),
        "pendiente_media_pct": pend_media,
        "pendiente_max_pct": pend_max,
        "equidistancia_m": eq,
        "equidistancia_maestra_m": master_eq,
        "criterio_curvas": criterio,
        "total_curvas": len(contours),
        "curvas": contours,
        "cotas_vertices": vertex_elevs,
        "aviso_topografico": (
            "Altimetría orientativa extraída del MDT PNOA 2 m (IDEG). "
            "No sustituye a un levantamiento topográfico para replanteo, deslinde o proyecto de ejecución."
        ),
    }
