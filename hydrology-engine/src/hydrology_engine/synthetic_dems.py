"""Generadores de DEMs sintéticos deterministas para pruebas y demostración académica.

Todos los DEMs producidos por este módulo son SINTÉTICOS y se etiquetan explícitamente como demo.
"""

from __future__ import annotations

import numpy as np
from rasterio.transform import from_origin

from hydrology_engine.interpolation import DEMGrid, _bounds_utm_to_wgs84


def make_inclined_plane_dem(
    rows: int = 40,
    cols: int = 40,
    cell_size_m: float = 10.0,
    slope_pct: float = 10.0,
    base_elev_m: float = 1800.0,
    crs_epsg: str = "EPSG:32614",
) -> DEMGrid:
    """Plano inclinado exacto hacia el sur (fila mayor = menor elevación)."""
    slope_ratio = slope_pct / 100.0
    # Fila 0 es norte (más alta), fila rows-1 es sur (más baja)
    y_dist = (rows - 1 - np.arange(rows, dtype=np.float32)) * cell_size_m
    elev = base_elev_m + np.repeat((y_dist * slope_ratio)[:, np.newaxis], cols, axis=1)

    minx, maxy = 360000.0, 2285000.0
    transform = from_origin(minx, maxy, cell_size_m, cell_size_m)
    bounds_utm = (minx, maxy - rows * cell_size_m, minx + cols * cell_size_m, maxy)
    return DEMGrid(
        elevation=elev.astype(np.float32),
        transform=transform,
        crs_epsg=crs_epsg,
        resolution_m=cell_size_m,
        bounds_utm=bounds_utm,
        bounds_wgs84=_bounds_utm_to_wgs84(bounds_utm, crs_epsg),
    )


def make_bowl_dem(
    rows: int = 41,
    cols: int = 41,
    cell_size_m: float = 10.0,
    rim_elev_m: float = 1900.0,
    depth_m: float = 5.0,
    crs_epsg: str = "EPSG:32614",
) -> DEMGrid:
    """Cuenco parabólico con depresión cerrada en el centro (ideal para pruebas de pit filling)."""
    cy, cx = (rows - 1) / 2.0, (cols - 1) / 2.0
    yy, xx = np.mgrid[0:rows, 0:cols]
    r_norm = np.sqrt(((yy - cy) / cy) ** 2 + ((xx - cx) / cx) ** 2)
    elev = rim_elev_m - depth_m * np.maximum(0.0, 1.0 - r_norm**2)

    minx, maxy = 360000.0, 2285000.0
    transform = from_origin(minx, maxy, cell_size_m, cell_size_m)
    bounds_utm = (minx, maxy - rows * cell_size_m, minx + cols * cell_size_m, maxy)
    return DEMGrid(
        elevation=elev.astype(np.float32),
        transform=transform,
        crs_epsg=crs_epsg,
        resolution_m=cell_size_m,
        bounds_utm=bounds_utm,
        bounds_wgs84=_bounds_utm_to_wgs84(bounds_utm, crs_epsg),
    )


def make_v_valley_dem(
    rows: int = 50,
    cols: int = 50,
    cell_size_m: float = 10.0,
    base_elev_m: float = 1880.0,
    crs_epsg: str = "EPSG:32614",
) -> DEMGrid:
    """Valle en V con drenaje principal norte->sur por la columna central."""
    yy, xx = np.mgrid[0:rows, 0:cols]
    center_col = (cols - 1) / 2.0
    # Pendiente longitudinal norte->sur (3%) + laderas laterales (8%)
    long_slope = (rows - 1 - yy) * cell_size_m * 0.03
    side_slope = np.abs(xx - center_col) * cell_size_m * 0.08
    elev = base_elev_m + long_slope + side_slope

    minx, maxy = 360000.0, 2285000.0
    transform = from_origin(minx, maxy, cell_size_m, cell_size_m)
    bounds_utm = (minx, maxy - rows * cell_size_m, minx + cols * cell_size_m, maxy)
    return DEMGrid(
        elevation=elev.astype(np.float32),
        transform=transform,
        crs_epsg=crs_epsg,
        resolution_m=cell_size_m,
        bounds_utm=bounds_utm,
        bounds_wgs84=_bounds_utm_to_wgs84(bounds_utm, crs_epsg),
    )
