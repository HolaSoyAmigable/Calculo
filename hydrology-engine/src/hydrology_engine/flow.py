"""Hidrología espacial sobre DEM: pit filling, dirección D8, acumulación y red de drenaje (RF-05).

Convención D8 (estándar ESRI / TauDEM):
    32  64  128
    16   0    1
     8   4    2
donde 0 indica salida en borde o sumidero preservado.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Any

import numpy as np
from pyproj import CRS, Transformer

from hydrology_engine.interpolation import DEMGrid
from hydrology_engine.terrain import priority_flood_fill

# (dr, dc, code, distance_factor)
D8_DIRECTIONS: tuple[tuple[int, int, int, float], ...] = (
    (0, 1, 1, 1.0),  # Este
    (1, 1, 2, math.sqrt(2.0)),  # Sureste
    (1, 0, 4, 1.0),  # Sur
    (1, -1, 8, math.sqrt(2.0)),  # Suroeste
    (0, -1, 16, 1.0),  # Oeste
    (-1, -1, 32, math.sqrt(2.0)),  # Noroeste
    (-1, 0, 64, 1.0),  # Norte
    (-1, 1, 128, math.sqrt(2.0)),  # Noreste
)

CODE_TO_OFFSET: dict[int, tuple[int, int, float]] = {
    code: (dr, dc, dist) for dr, dc, code, dist in D8_DIRECTIONS
}


@dataclass
class FlowAnalysisResult:
    conditioned_elevation: np.ndarray  # float32
    flow_direction: np.ndarray  # uint8 (0 o potencia de 2)
    flow_accumulation: np.ndarray  # int32 (número de celdas que drenan hacia cada celda)
    stream_mask: np.ndarray  # bool
    preserved_sinks_mask: np.ndarray  # bool
    stream_threshold_cells: int
    streams_geojson: dict[str, Any]
    convergences_geojson: dict[str, Any]
    outlets_geojson: dict[str, Any]
    flow_paths_3d: list[dict[str, Any]]
    cross_section: dict[str, Any]
    stats: dict[str, Any]


def preprocess_dem_hydrology(
    elevation: np.ndarray,
    *,
    preserve_depressions: bool = False,
    min_real_depression_depth_m: float = 0.25,
) -> tuple[np.ndarray, np.ndarray]:
    """Pre-procesa el DEM con Priority-Flood (pit filling y resolución de planicies).

    Si `preserve_depressions=True`, las depresiones cuya profundidad supera
    `min_real_depression_depth_m` se conservan (el punto mínimo de cada depresión real
    se marca en `preserved_sinks_mask` para actuar como zona de encharcamiento).
    """
    valid = np.isfinite(elevation)
    filled_flat, raw_depth = priority_flood_fill(elevation, epsilon=0.0)
    filled_grad, _ = priority_flood_fill(elevation, epsilon=1e-4)

    rows, cols = elevation.shape
    preserved_sinks = np.zeros((rows, cols), dtype=bool)

    if not preserve_depressions:
        return filled_grad, preserved_sinks

    # Identificar regiones conectadas de depresión con profundidad >= umbral
    deep_mask = valid & np.isfinite(raw_depth) & (raw_depth >= min_real_depression_depth_m)
    if not np.any(deep_mask):
        return filled_grad, preserved_sinks

    conditioned = filled_grad.copy()
    visited = np.zeros((rows, cols), dtype=bool)
    nbrs = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))

    # También incluir la cuenca inmediata de cualquier depresión real (raw_depth > 0.01)
    any_dep = valid & np.isfinite(raw_depth) & (raw_depth > 0.01)

    for r in range(rows):
        for c in range(cols):
            if not any_dep[r, c] or visited[r, c]:
                continue
            comp: list[tuple[int, int]] = []
            q: deque[tuple[int, int]] = deque([(r, c)])
            visited[r, c] = True
            max_d = 0.0
            while q:
                cr, cc = q.popleft()
                comp.append((cr, cc))
                d_val = float(raw_depth[cr, cc])
                if d_val > max_d:
                    max_d = d_val
                for dr, dc in nbrs:
                    nr, nc = cr + dr, cc + dc
                    if (
                        0 <= nr < rows
                        and 0 <= nc < cols
                        and any_dep[nr, nc]
                        and not visited[nr, nc]
                    ):
                        visited[nr, nc] = True
                        q.append((nr, nc))

            if max_d >= min_real_depression_depth_m:
                # Restaurar elevación original en esta depresión real y marcar su celda más baja
                min_cell = min(comp, key=lambda rc: float(elevation[rc[0], rc[1]]))
                for cr, cc in comp:
                    conditioned[cr, cc] = elevation[cr, cc]
                preserved_sinks[min_cell[0], min_cell[1]] = True

    return conditioned.astype(np.float32), preserved_sinks


def compute_d8_flow_direction(
    conditioned_elevation: np.ndarray,
    cell_size_m: float,
    *,
    sink_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Calcula la dirección de flujo D8 de máximo descenso por celda."""
    z = conditioned_elevation.astype(np.float64)
    rows, cols = z.shape
    valid = np.isfinite(z)
    fdir = np.zeros((rows, cols), dtype=np.uint8)

    best_slope = np.zeros((rows, cols), dtype=np.float64)

    for dr, dc, code, dist_factor in D8_DIRECTIONS:
        dist = cell_size_m * dist_factor
        # Slices origen y vecino
        r_src_start = max(0, -dr)
        r_src_end = rows - max(0, dr)
        c_src_start = max(0, -dc)
        c_src_end = cols - max(0, dc)

        r_dst_start = r_src_start + dr
        r_dst_end = r_src_end + dr
        c_dst_start = c_src_start + dc
        c_dst_end = c_src_end + dc

        src_z = z[r_src_start:r_src_end, c_src_start:c_src_end]
        dst_z = z[r_dst_start:r_dst_end, c_dst_start:c_dst_end]
        both_valid = (
            valid[r_src_start:r_src_end, c_src_start:c_src_end]
            & valid[r_dst_start:r_dst_end, c_dst_start:c_dst_end]
        )

        drop_slope = np.where(both_valid, (src_z - dst_z) / dist, -1.0)
        cur_best = best_slope[r_src_start:r_src_end, c_src_start:c_src_end]
        improved = drop_slope > cur_best

        best_slope[r_src_start:r_src_end, c_src_start:c_src_end] = np.where(
            improved, drop_slope, cur_best
        )
        fdir[r_src_start:r_src_end, c_src_start:c_src_end] = np.where(
            improved, code, fdir[r_src_start:r_src_end, c_src_start:c_src_end]
        )

    # Celdas inválidas o sumideros preservados no drenan hacia fuera
    fdir[~valid] = 0
    if sink_mask is not None:
        fdir[sink_mask] = 0

    return fdir


def compute_flow_accumulation(
    flow_dir: np.ndarray,
    valid_mask: np.ndarray,
) -> np.ndarray:
    """Calcula acumulación de flujo exacta en O(N) mediante ordenamiento topológico (Kahn)."""
    rows, cols = flow_dir.shape
    in_degree = np.zeros((rows, cols), dtype=np.int32)
    acc = np.where(valid_mask, 1, 0).astype(np.int32)

    # Calcular grado de entrada (cuántos vecinos drenan hacia cada celda)
    for r in range(rows):
        for c in range(cols):
            if not valid_mask[r, c]:
                continue
            code = int(flow_dir[r, c])
            if code == 0:
                continue
            dr, dc, _ = CODE_TO_OFFSET[code]
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and valid_mask[nr, nc]:
                in_degree[nr, nc] += 1

    # Inicializar cola con cabeceras (in_degree == 0)
    queue: deque[tuple[int, int]] = deque()
    for r in range(rows):
        for c in range(cols):
            if valid_mask[r, c] and in_degree[r, c] == 0:
                queue.append((r, c))

    while queue:
        r, c = queue.popleft()
        code = int(flow_dir[r, c])
        if code == 0:
            continue
        dr, dc, _ = CODE_TO_OFFSET[code]
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and valid_mask[nr, nc]:
            acc[nr, nc] += acc[r, c]
            in_degree[nr, nc] -= 1
            if in_degree[nr, nc] == 0:
                queue.append((nr, nc))

    return acc


def _cell_center_utm(dem: DEMGrid, r: int, c: int) -> tuple[float, float]:
    x = float(dem.transform.c + (c + 0.5) * dem.transform.a)
    y = float(dem.transform.f + (r + 0.5) * dem.transform.e)
    return x, y


def _extract_cross_section(
    dem: DEMGrid,
    elevation: np.ndarray,
    outlet_rc: tuple[int, int],
    upstream_rc: tuple[int, int] | None,
    half_width_cells: int = 8,
) -> dict[str, Any]:
    """Extrae el perfil transversal perpendicular al cauce principal en el punto de control."""
    rows, cols = elevation.shape
    r0, c0 = outlet_rc

    # Vector unitario de dirección del flujo en la salida
    if upstream_rc is not None:
        dr = r0 - upstream_rc[0]
        dc = c0 - upstream_rc[1]
    else:
        dr, dc = 1, 0
    norm = math.hypot(dr, dc) or 1.0
    # Vector perpendicular en rejilla (fila, col)
    perp_r = -dc / norm
    perp_c = dr / norm

    distances_m: list[float] = []
    elevations_m: list[float] = []
    for k in range(-half_width_cells, half_width_cells + 1):
        rr = int(round(r0 + k * perp_r))
        cc = int(round(c0 + k * perp_c))
        if 0 <= rr < rows and 0 <= cc < cols and np.isfinite(elevation[rr, cc]):
            distances_m.append(round(k * dem.resolution_m, 2))
            elevations_m.append(round(float(elevation[rr, cc]), 3))

    return {
        "center_row": r0,
        "center_col": c0,
        "distances_m": distances_m,
        "elevations_m": elevations_m,
        "bottom_elevation_m": min(elevations_m) if elevations_m else None,
        "bank_elevation_m": max(elevations_m) if elevations_m else None,
    }


def analyze_flow_network(
    dem: DEMGrid,
    *,
    preserve_depressions: bool = False,
    min_real_depression_depth_m: float = 0.25,
    stream_threshold_cells: int | None = None,
) -> FlowAnalysisResult:
    """Ejecuta el pipeline completo de hidrología espacial (RF-05) sobre un DEMGrid."""
    elev = dem.elevation
    valid = np.isfinite(elev)
    valid_count = int(np.sum(valid))
    if valid_count < 9:
        raise ValueError(
            "El DEM es demasiado pequeño para calcular dirección y acumulación de flujo."
        )

    conditioned, preserved_sinks = preprocess_dem_hydrology(
        elev,
        preserve_depressions=preserve_depressions,
        min_real_depression_depth_m=min_real_depression_depth_m,
    )
    fdir = compute_d8_flow_direction(conditioned, dem.resolution_m, sink_mask=preserved_sinks)
    facc = compute_flow_accumulation(fdir, valid)

    # Umbral de cauces por defecto: ~2.5% de celdas válidas (mínimo 8, máximo 150)
    if stream_threshold_cells is None:
        threshold = max(8, min(150, int(round(valid_count * 0.025))))
    else:
        threshold = max(2, int(stream_threshold_cells))

    stream_mask = valid & (facc >= threshold)
    # Si el umbral fue muy alto y no hubo cauces, bajar al percentil 95 de acumulación
    if not np.any(stream_mask):
        fallback_thresh = max(2, int(np.percentile(facc[valid], 95)))
        threshold = fallback_thresh
        stream_mask = valid & (facc >= threshold)

    rows, cols = elev.shape
    cell_area_m2 = dem.resolution_m * dem.resolution_m

    # Contar cuántos vecinos DE CAUCE drenan hacia cada celda de cauce
    stream_in_deg = np.zeros((rows, cols), dtype=np.int32)
    upstream_stream_best: dict[tuple[int, int], tuple[int, int]] = {}
    for r in range(rows):
        for c in range(cols):
            if not stream_mask[r, c]:
                continue
            code = int(fdir[r, c])
            if code == 0:
                continue
            dr, dc, _ = CODE_TO_OFFSET[code]
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and stream_mask[nr, nc]:
                stream_in_deg[nr, nc] += 1
                prev = upstream_stream_best.get((nr, nc))
                if prev is None or facc[r, c] > facc[prev[0], prev[1]]:
                    upstream_stream_best[(nr, nc)] = (r, c)

    # Convergencias (>= 2 afluentes de cauce) y salidas/puntos de concentración
    convergences: list[tuple[int, int]] = []
    outlets: list[tuple[int, int]] = []
    headwaters: list[tuple[int, int]] = []

    for r in range(rows):
        for c in range(cols):
            if not stream_mask[r, c]:
                continue
            if stream_in_deg[r, c] == 0:
                headwaters.append((r, c))
            if stream_in_deg[r, c] >= 2:
                convergences.append((r, c))

            code = int(fdir[r, c])
            if code == 0:
                outlets.append((r, c))
            else:
                dr, dc, _ = CODE_TO_OFFSET[code]
                nr, nc = r + dr, c + dc
                if not (0 <= nr < rows and 0 <= nc < cols and stream_mask[nr, nc]):
                    outlets.append((r, c))

    outlets.sort(key=lambda rc: int(facc[rc[0], rc[1]]), reverse=True)
    main_outlet = outlets[0] if outlets else divmod(int(np.argmax(facc)), cols)

    # Trazar cauce principal aguas arriba desde la salida principal siguiendo el afluente mayor
    main_channel_cells: list[tuple[int, int]] = [main_outlet]
    curr = main_outlet
    visited_main = {curr}
    while curr in upstream_stream_best:
        nxt = upstream_stream_best[curr]
        if nxt in visited_main:
            break
        visited_main.add(nxt)
        main_channel_cells.append(nxt)
        curr = nxt
    main_channel_cells.reverse()  # cabecera -> salida

    # Longitud y pendiente media del cauce principal
    main_length_m = 0.0
    for i in range(len(main_channel_cells) - 1):
        r1, c1 = main_channel_cells[i]
        r2, c2 = main_channel_cells[i + 1]
        main_length_m += math.hypot(r2 - r1, c2 - c1) * dem.resolution_m
    if len(main_channel_cells) >= 2 and main_length_m > 0:
        z_head = float(elev[main_channel_cells[0]])
        z_out = float(elev[main_channel_cells[-1]])
        main_slope = max(0.001, (z_head - z_out) / main_length_m)
    else:
        main_slope = 0.01

    # Trazar segmentos de red de drenaje desde cada cabecera hasta la siguiente convergencia/salida
    raw_paths: list[tuple[list[tuple[int, int]], bool]] = []
    if len(main_channel_cells) >= 2:
        raw_paths.append((main_channel_cells, True))

    traced_edges: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    for i in range(len(main_channel_cells) - 1):
        traced_edges.add((main_channel_cells[i], main_channel_cells[i + 1]))

    for hw in headwaters:
        path = [hw]
        cr, cc = hw
        seen = {hw}
        while True:
            code = int(fdir[cr, cc])
            if code == 0:
                break
            dr, dc, _ = CODE_TO_OFFSET[code]
            nr, nc = cr + dr, cc + dc
            if not (0 <= nr < rows and 0 <= nc < cols and stream_mask[nr, nc]):
                break
            edge = ((cr, cc), (nr, nc))
            if edge in traced_edges or (nr, nc) in seen:
                if (nr, nc) not in seen:
                    path.append((nr, nc))
                break
            traced_edges.add(edge)
            seen.add((nr, nc))
            path.append((nr, nc))
            cr, cc = nr, nc
        if len(path) >= 2:
            raw_paths.append((path, False))

    # Conversor UTM -> WGS84 para GeoJSON
    to_wgs = Transformer.from_crs(
        CRS.from_string(dem.crs_epsg), CRS.from_string("EPSG:4326"), always_xy=True
    )

    def _rc_to_lonlat(r: int, c: int) -> tuple[float, float]:
        x, y = _cell_center_utm(dem, r, c)
        lon, lat = to_wgs.transform(x, y)
        return round(float(lon), 6), round(float(lat), 6)

    # Construir GeoJSON de rutas y polilíneas 3D (normalizadas en fracción [0..1] + elevación)
    stream_features: list[dict[str, Any]] = []
    flow_paths_3d: list[dict[str, Any]] = []
    for idx, (path_cells, is_main) in enumerate(raw_paths):
        coords_2d = [list(_rc_to_lonlat(r, c)) for r, c in path_cells]
        max_acc = max(int(facc[r, c]) for r, c in path_cells)
        seg_len = sum(
            math.hypot(
                path_cells[i + 1][0] - path_cells[i][0], path_cells[i + 1][1] - path_cells[i][1]
            )
            * dem.resolution_m
            for i in range(len(path_cells) - 1)
        )
        stream_features.append(
            {
                "type": "Feature",
                "properties": {
                    "id": idx + 1,
                    "is_main_channel": is_main,
                    "max_accumulation_cells": max_acc,
                    "drainage_area_ha": round((max_acc * cell_area_m2) / 10_000.0, 4),
                    "length_m": round(seg_len, 2),
                },
                "geometry": {"type": "LineString", "coordinates": coords_2d},
            }
        )
        # Coordenadas normalizadas (u=col/(cols-1), v=row/(rows-1), elev_m) para Three.js
        pts_3d = [
            {
                "u": round(c / max(1, cols - 1), 5),
                "v": round(r / max(1, rows - 1), 5),
                "elevation_m": round(float(elev[r, c]), 2),
            }
            for r, c in path_cells
        ]
        flow_paths_3d.append({"is_main_channel": is_main, "points": pts_3d})

    conv_features = [
        {
            "type": "Feature",
            "properties": {
                "kind": "convergence",
                "tributaries": int(stream_in_deg[r, c]),
                "accumulation_cells": int(facc[r, c]),
                "drainage_area_ha": round((int(facc[r, c]) * cell_area_m2) / 10_000.0, 4),
                "elevation_m": round(float(elev[r, c]), 2),
            },
            "geometry": {"type": "Point", "coordinates": list(_rc_to_lonlat(r, c))},
        }
        for r, c in convergences[:50]
    ]

    outlet_features = [
        {
            "type": "Feature",
            "properties": {
                "kind": "concentration_point",
                "is_primary": (r, c) == main_outlet,
                "is_preserved_sink": bool(preserved_sinks[r, c]),
                "accumulation_cells": int(facc[r, c]),
                "drainage_area_ha": round((int(facc[r, c]) * cell_area_m2) / 10_000.0, 4),
                "elevation_m": round(float(elev[r, c]), 2),
                "u": round(c / max(1, cols - 1), 5),
                "v": round(r / max(1, rows - 1), 5),
            },
            "geometry": {"type": "Point", "coordinates": list(_rc_to_lonlat(r, c))},
        }
        for r, c in outlets[:15]
    ]

    upstream_of_outlet = main_channel_cells[-2] if len(main_channel_cells) >= 2 else None
    cross_section = _extract_cross_section(dem, elev, main_outlet, upstream_of_outlet)

    max_acc_cells = int(np.max(facc))
    stats = {
        "pit_filled": True,
        "preserve_depressions": preserve_depressions,
        "min_real_depression_depth_m": min_real_depression_depth_m,
        "preserved_sinks_count": int(np.sum(preserved_sinks)),
        "stream_threshold_cells": threshold,
        "stream_cells_count": int(np.sum(stream_mask)),
        "stream_segments_count": len(stream_features),
        "convergences_count": len(convergences),
        "outlets_count": len(outlets),
        "max_accumulation_cells": max_acc_cells,
        "max_drainage_area_ha": round((max_acc_cells * cell_area_m2) / 10_000.0, 4),
        "main_channel_length_m": round(main_length_m, 2),
        "main_channel_slope_m_m": round(main_slope, 5),
        "main_channel_slope_pct": round(main_slope * 100.0, 2),
    }

    return FlowAnalysisResult(
        conditioned_elevation=conditioned,
        flow_direction=fdir,
        flow_accumulation=facc,
        stream_mask=stream_mask,
        preserved_sinks_mask=preserved_sinks,
        stream_threshold_cells=threshold,
        streams_geojson={"type": "FeatureCollection", "features": stream_features},
        convergences_geojson={"type": "FeatureCollection", "features": conv_features},
        outlets_geojson={"type": "FeatureCollection", "features": outlet_features},
        flow_paths_3d=flow_paths_3d,
        cross_section=cross_section,
        stats=stats,
    )
