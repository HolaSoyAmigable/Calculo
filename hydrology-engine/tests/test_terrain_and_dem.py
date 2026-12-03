"""Pruebas unitarias del motor de terreno: interpolación, GeoTIFF, pendientes y depresiones."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from hydrology_engine.interpolation import (
    interpolate_dem_from_points,
    load_dem_geotiff,
    save_dem_geotiff,
)
from hydrology_engine.synthetic_dems import (
    make_bowl_dem,
    make_inclined_plane_dem,
    make_v_valley_dem,
)
from hydrology_engine.terrain import analyze_terrain, build_mesh_payload, compute_slope
from shapely.geometry import Polygon


def test_slope_exact_on_inclined_plane() -> None:
    dem = make_inclined_plane_dem(rows=30, cols=30, cell_size_m=10.0, slope_pct=10.0)
    slope_deg, slope_pct = compute_slope(dem.elevation, dem.resolution_m)

    # Celdas interiores deben reproducir exactamente 10.0 % y atan(0.10) en grados
    interior_pct = slope_pct[2:-2, 2:-2]
    interior_deg = slope_deg[2:-2, 2:-2]
    expected_deg = math.degrees(math.atan(0.10))

    assert np.allclose(interior_pct, 10.0, atol=1e-3)
    assert np.allclose(interior_deg, expected_deg, atol=1e-3)


def test_depression_detection_on_bowl_dem() -> None:
    dem = make_bowl_dem(rows=31, cols=31, cell_size_m=10.0, rim_elev_m=1900.0, depth_m=4.5)
    analysis = analyze_terrain(dem)

    assert analysis.stats["depression_cells"] > 100
    assert abs(analysis.stats["depression_max_depth_m"] - 4.5) < 0.05
    assert analysis.stats["depression_volume_m3"] > 1000.0
    # Punto mínimo debe estar en el centro del cuenco
    assert analysis.min_point.row == 15
    assert analysis.min_point.col == 15


def test_v_valley_min_max_and_mesh() -> None:
    dem = make_v_valley_dem(rows=40, cols=40, cell_size_m=10.0)
    analysis = analyze_terrain(dem)

    assert analysis.max_point.elevation_m > analysis.min_point.elevation_m
    assert analysis.stats["depression_cells"] == 0

    mesh = build_mesh_payload(dem, analysis, max_dim=20)
    assert mesh["nx"] <= 20
    assert mesh["ny"] <= 20
    assert len(mesh["elevations"]) == mesh["nx"] * mesh["ny"]


@pytest.mark.parametrize("method", ["idw", "tin", "kriging"])
def test_interpolation_methods_and_geotiff_roundtrip(method: str, tmp_path: Path) -> None:
    # Parcela sintética en Querétaro (~200 m x 200 m)
    poly = Polygon(
        [
            (-100.3420, 20.6620),
            (-100.3400, 20.6620),
            (-100.3400, 20.6638),
            (-100.3420, 20.6638),
            (-100.3420, 20.6620),
        ]
    )

    # Malla 5x5 sobre superficie plana conocida: elevación crece linealmente hacia el norte
    pts: list[tuple[float, float, float]] = []
    for iy in range(5):
        for ix in range(5):
            lon = -100.3420 + 0.0020 * (ix / 4.0)
            lat = 20.6620 + 0.0018 * (iy / 4.0)
            elev = 1880.0 + 10.0 * (iy / 4.0)
            pts.append((lon, lat, elev))

    dem = interpolate_dem_from_points(
        pts,
        poly,
        method=method,  # type: ignore[arg-type]
        resolution_m=10.0,
    )
    assert dem.crs_epsg == "EPSG:32614"
    analysis = analyze_terrain(dem)
    assert 1879.5 <= analysis.stats["elevation_min_m"] <= 1883.0
    assert 1887.0 <= analysis.stats["elevation_max_m"] <= 1890.5

    # Guardar y recargar GeoTIFF
    tif_path = tmp_path / f"dem_{method}.tif"
    save_dem_geotiff(dem, tif_path)
    reloaded = load_dem_geotiff(tif_path)
    assert reloaded.crs_epsg == "EPSG:32614"
    assert reloaded.shape == dem.shape
    assert np.allclose(
        np.nan_to_num(reloaded.elevation, nan=-1.0),
        np.nan_to_num(dem.elevation, nan=-1.0),
        atol=1e-3,
    )


def test_tin_handles_collinear_points_without_qhull_error() -> None:
    poly = Polygon(
        [
            (-100.3420, 20.6620),
            (-100.3400, 20.6620),
            (-100.3400, 20.6638),
            (-100.3420, 20.6638),
            (-100.3420, 20.6620),
        ]
    )
    # 5 puntos estrictamente colineales (misma latitud) que provocaban QhullError en TIN
    collinear_pts = [
        (-100.3420 + i * 0.0005, 20.6629, 1885.0 + i * 1.5) for i in range(5)
    ]
    dem = interpolate_dem_from_points(collinear_pts, poly, method="tin", resolution_m=20.0)
    assert np.any(np.isfinite(dem.elevation))
    assert float(np.nanmin(dem.elevation)) >= 1884.0
    assert float(np.nanmax(dem.elevation)) <= 1892.0
