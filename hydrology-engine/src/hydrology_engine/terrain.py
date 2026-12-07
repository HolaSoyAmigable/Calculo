"""Análisis topográfico: pendientes (Horn 3×3), depresiones (Priority-Flood) y malla 3D."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from pyproj import CRS, Transformer

from hydrology_engine.interpolation import DEMGrid


@dataclass(frozen=True, slots=True)
class GeoElevationPoint:
    lat: float
    lon: float
    elevation_m: float
    row: int
    col: int


@dataclass
class TerrainAnalysis:
    elevation: np.ndarray
    filled_elevation: np.ndarray
    slope_deg: np.ndarray
    slope_pct: np.ndarray
    depression_depth_m: np.ndarray
    min_point: GeoElevationPoint
    max_point: GeoElevationPoint
    stats: dict[str, Any]


def compute_slope(elevation: np.ndarray, cell_size_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Calcula pendiente en grados y porcentaje mediante el operador de Horn (3×3).

    Para celdas en borde o junto a NaN, rellena localmente el vecindario con el valor central
    para evitar perder el perímetro del terreno.
    """
    if cell_size_m <= 0:
        raise ValueError("cell_size_m debe ser positivo.")

    z = elevation.astype(np.float64)
    valid = np.isfinite(z)
    rows, cols = z.shape

    padded = np.pad(z, pad_width=1, mode="edge")
    # Reemplazar NaNs en vecinos con el valor de la celda central correspondiente
    center = z

    def _nbr(dr: int, dc: int) -> np.ndarray:
        slice_arr = padded[1 + dr : 1 + dr + rows, 1 + dc : 1 + dc + cols]
        return np.where(np.isfinite(slice_arr), slice_arr, center)

    z1 = _nbr(-1, -1)
    z2 = _nbr(-1, 0)
    z3 = _nbr(-1, 1)
    z4 = _nbr(0, -1)
    z6 = _nbr(0, 1)
    z7 = _nbr(1, -1)
    z8 = _nbr(1, 0)
    z9 = _nbr(1, 1)

    dz_dx = ((z3 + 2.0 * z6 + z9) - (z1 + 2.0 * z4 + z7)) / (8.0 * cell_size_m)
    dz_dy = ((z7 + 2.0 * z8 + z9) - (z1 + 2.0 * z2 + z3)) / (8.0 * cell_size_m)

    rise_run = np.sqrt(dz_dx * dz_dx + dz_dy * dz_dy)
    slope_deg = np.degrees(np.arctan(rise_run))
    slope_pct = rise_run * 100.0

    slope_deg = np.where(valid, slope_deg, np.nan).astype(np.float32)
    slope_pct = np.where(valid, slope_pct, np.nan).astype(np.float32)
    return slope_deg, slope_pct


_F32_INF = np.float32(np.inf)


def _next_float32_above(base_z: float, target_z: float) -> float:
    """Redondea target_z a float32 garantizando que quede estrictamente sobre base_z."""
    candidate = np.float32(target_z)
    base32 = np.float32(base_z)
    if candidate <= base32:
        candidate = np.nextafter(base32, _F32_INF)
    return float(candidate)


def priority_flood_fill(
    elevation: np.ndarray,
    *,
    epsilon: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Relleno de depresiones Priority-Flood (Barnes et al., 2014).

    Args:
        elevation: matriz 2D con NaN fuera del dominio.
        epsilon: incremento mínimo opcional para resolver planicies (>0 en hidrología D8).

    Returns:
        (filled_elevation, depression_depth_m)

    El resultado se entrega en float32. Con epsilon > 0, cada celda elevada queda estrictamente
    por encima de la celda desde la que se alcanzó *en float32*: entre 1024 y 2048 m la
    resolución de float32 es ~1.2e-4 m, mayor que un epsilon típico (1e-4), y sumar epsilon
    sin más produciría planicies sin dirección de flujo D8 al convertir a float32.
    """
    # Trabajar sobre valores representables en float32 para que la salida conserve el orden
    z = elevation.astype(np.float32).astype(np.float64)
    rows, cols = z.shape
    valid = np.isfinite(z)
    filled = np.full((rows, cols), np.nan, dtype=np.float64)
    closed = np.zeros((rows, cols), dtype=bool)
    heap: list[tuple[float, int, int]] = []

    neighbors = (
        (-1, -1),
        (-1, 0),
        (-1, 1),
        (0, -1),
        (0, 1),
        (1, -1),
        (1, 0),
        (1, 1),
    )

    # Sembrar celdas válidas que tocan el borde del raster o una celda NaN (frontera del polígono)
    for r in range(rows):
        for c in range(cols):
            if not valid[r, c]:
                closed[r, c] = True
                continue
            is_boundary = r == 0 or r == rows - 1 or c == 0 or c == cols - 1
            if not is_boundary:
                for dr, dc in neighbors:
                    if not valid[r + dr, c + dc]:
                        is_boundary = True
                        break
            if is_boundary:
                elev_val = float(z[r, c])
                filled[r, c] = elev_val
                closed[r, c] = True
                heapq.heappush(heap, (elev_val, r, c))

    while heap:
        curr_z, r, c = heapq.heappop(heap)
        for dr, dc in neighbors:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and not closed[nr, nc]:
                closed[nr, nc] = True
                nbr_z = float(z[nr, nc])
                min_allowed = curr_z + epsilon
                if nbr_z < min_allowed:
                    new_z = min_allowed
                    if epsilon > 0.0:
                        new_z = _next_float32_above(curr_z, new_z)
                else:
                    new_z = nbr_z
                filled[nr, nc] = new_z
                heapq.heappush(heap, (new_z, nr, nc))

    depth = np.where(valid, np.maximum(0.0, filled - z), np.nan)
    return filled.astype(np.float32), depth.astype(np.float32)


def _cell_to_wgs84(dem: DEMGrid, row: int, col: int) -> tuple[float, float]:
    x = float(dem.transform.c + (col + 0.5) * dem.transform.a)
    y = float(dem.transform.f + (row + 0.5) * dem.transform.e)
    transformer = Transformer.from_crs(
        CRS.from_string(dem.crs_epsg), CRS.from_string("EPSG:4326"), always_xy=True
    )
    lon, lat = transformer.transform(x, y)
    return round(float(lat), 6), round(float(lon), 6)


def analyze_terrain(dem: DEMGrid) -> TerrainAnalysis:
    """Ejecuta análisis topográfico completo: min/max, pendientes Horn y depresiones."""
    elev = dem.elevation
    valid_mask = np.isfinite(elev)
    if not np.any(valid_mask):
        raise ValueError("El DEM no contiene elevaciones válidas.")

    slope_deg, slope_pct = compute_slope(elev, dem.resolution_m)
    filled_elev, depression_depth = priority_flood_fill(elev, epsilon=0.0)

    # Puntos mínimo y máximo
    valid_elev_min = np.where(valid_mask, elev, np.inf)
    valid_elev_max = np.where(valid_mask, elev, -np.inf)
    min_flat = int(np.argmin(valid_elev_min))
    max_flat = int(np.argmax(valid_elev_max))
    min_r, min_c = divmod(min_flat, elev.shape[1])
    max_r, max_c = divmod(max_flat, elev.shape[1])

    min_lat, min_lon = _cell_to_wgs84(dem, min_r, min_c)
    max_lat, max_lon = _cell_to_wgs84(dem, max_r, max_c)

    min_pt = GeoElevationPoint(
        lat=min_lat,
        lon=min_lon,
        elevation_m=round(float(elev[min_r, min_c]), 2),
        row=min_r,
        col=min_c,
    )
    max_pt = GeoElevationPoint(
        lat=max_lat,
        lon=max_lon,
        elevation_m=round(float(elev[max_r, max_c]), 2),
        row=max_r,
        col=max_c,
    )

    cell_area_m2 = dem.resolution_m * dem.resolution_m
    dep_cells = np.isfinite(depression_depth) & (depression_depth > 0.01)
    dep_count = int(np.sum(dep_cells))
    dep_area_m2 = float(dep_count * cell_area_m2)
    dep_volume_m3 = float(np.nansum(np.where(dep_cells, depression_depth, 0.0)) * cell_area_m2)
    dep_max_m = float(np.nanmax(depression_depth)) if dep_count > 0 else 0.0

    valid_vals = elev[valid_mask]
    valid_sdeg = slope_deg[valid_mask]
    valid_spct = slope_pct[valid_mask]

    stats: dict[str, Any] = {
        "rows": int(elev.shape[0]),
        "cols": int(elev.shape[1]),
        "valid_cells": int(np.sum(valid_mask)),
        "resolution_m": dem.resolution_m,
        "elevation_min_m": round(float(np.min(valid_vals)), 2),
        "elevation_max_m": round(float(np.max(valid_vals)), 2),
        "elevation_mean_m": round(float(np.mean(valid_vals)), 2),
        "relief_m": round(float(np.max(valid_vals) - np.min(valid_vals)), 2),
        "min_point": {
            "lat": min_pt.lat,
            "lon": min_pt.lon,
            "elevation_m": min_pt.elevation_m,
            "row": min_pt.row,
            "col": min_pt.col,
        },
        "max_point": {
            "lat": max_pt.lat,
            "lon": max_pt.lon,
            "elevation_m": max_pt.elevation_m,
            "row": max_pt.row,
            "col": max_pt.col,
        },
        "slope_deg_mean": round(float(np.mean(valid_sdeg)), 2),
        "slope_deg_max": round(float(np.max(valid_sdeg)), 2),
        "slope_pct_mean": round(float(np.mean(valid_spct)), 2),
        "slope_pct_max": round(float(np.max(valid_spct)), 2),
        "depression_cells": dep_count,
        "depression_area_m2": round(dep_area_m2, 2),
        "depression_area_ha": round(dep_area_m2 / 10_000.0, 4),
        "depression_max_depth_m": round(dep_max_m, 3),
        "depression_volume_m3": round(dep_volume_m3, 2),
        "warnings": dem.warnings,
    }

    return TerrainAnalysis(
        elevation=elev,
        filled_elevation=filled_elev,
        slope_deg=slope_deg,
        slope_pct=slope_pct,
        depression_depth_m=depression_depth,
        min_point=min_pt,
        max_point=max_pt,
        stats=stats,
    )


def build_mesh_payload(
    dem: DEMGrid,
    analysis: TerrainAnalysis,
    *,
    max_dim: int = 128,
) -> dict[str, Any]:
    """Prepara una malla 3D submuestreada de forma uniforme para visualización en Three.js."""
    rows, cols = dem.shape
    step = max(1, int(math.ceil(max(rows, cols) / max_dim)))

    elev_sub = analysis.elevation[::step, ::step]
    sdeg_sub = analysis.slope_deg[::step, ::step]
    spct_sub = analysis.slope_pct[::step, ::step]
    dep_sub = analysis.depression_depth_m[::step, ::step]

    ny, nx = elev_sub.shape
    minx, miny, maxx, maxy = dem.bounds_utm
    width_m = round(maxx - minx, 2)
    height_m = round(maxy - miny, 2)

    def _to_list(arr: np.ndarray, ndigits: int = 3) -> list[float | None]:
        flat = arr.ravel()
        return [round(float(v), ndigits) if np.isfinite(v) else None for v in flat]

    return {
        "nx": int(nx),
        "ny": int(ny),
        "step": int(step),
        "width_m": width_m,
        "height_m": height_m,
        "resolution_m": round(dem.resolution_m * step, 2),
        "elevation_min_m": analysis.stats["elevation_min_m"],
        "elevation_max_m": analysis.stats["elevation_max_m"],
        "slope_deg_max": analysis.stats["slope_deg_max"],
        "slope_pct_max": analysis.stats["slope_pct_max"],
        "depression_max_depth_m": analysis.stats["depression_max_depth_m"],
        "min_cell": {
            "row": min(ny - 1, analysis.min_point.row // step),
            "col": min(nx - 1, analysis.min_point.col // step),
            "elevation_m": analysis.min_point.elevation_m,
            "lat": analysis.min_point.lat,
            "lon": analysis.min_point.lon,
        },
        "max_cell": {
            "row": min(ny - 1, analysis.max_point.row // step),
            "col": min(nx - 1, analysis.max_point.col // step),
            "elevation_m": analysis.max_point.elevation_m,
            "lat": analysis.max_point.lat,
            "lon": analysis.max_point.lon,
        },
        "elevations": _to_list(elev_sub, 2),
        "slope_deg": _to_list(sdeg_sub, 2),
        "slope_pct": _to_list(spct_sub, 2),
        "depression_depth_m": _to_list(dep_sub, 3),
    }
