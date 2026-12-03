"""Pruebas unitarias para susceptibilidad a inundación y erosión hídrica (RF-08)."""

from __future__ import annotations

import numpy as np
from hydrology_engine.flow import compute_d8_flow_direction, compute_flow_accumulation
from hydrology_engine.risk import compute_erosion_index, compute_flood_susceptibility
from hydrology_engine.routing import route_runoff_spatial
from hydrology_engine.synthetic_dems import make_inclined_plane_dem, make_v_valley_dem
from hydrology_engine.terrain import compute_slope, priority_flood_fill


def test_flood_susceptibility_5_classes_sum_100_percent() -> None:
    dem = make_v_valley_dem(rows=31, cols=31, cell_size_m=10.0)
    valid = np.isfinite(dem.elevation)
    slope_deg, _ = compute_slope(dem.elevation, dem.resolution_m)
    _, dep = priority_flood_fill(dem.elevation, epsilon=0.0)
    fdir = compute_d8_flow_direction(dem.elevation, dem.resolution_m)
    facc = compute_flow_accumulation(fdir, valid)
    routed = route_runoff_spatial(
        flow_direction=fdir,
        valid_mask=valid,
        depression_depth_m=dep,
        runoff_mm=45.0,
        cell_size_m=dem.resolution_m,
        outlet_peak_discharge_m3_s=1.2,
    )

    flood = compute_flood_susceptibility(
        slope_deg=slope_deg,
        flow_accumulation=facc,
        accumulated_volume_m3=routed.accumulated_volume_m3,
        ponding_depth_m=routed.ponding_depth_m,
        cell_size_m=dem.resolution_m,
    )
    assert len(flood.class_stats) == 5
    total_pct = sum(c["percentage"] for c in flood.class_stats)
    assert abs(total_pct - 100.0) < 0.2
    # El cauce central al sur (30, 15) debe superar en susceptibilidad a las zonas altas laterales
    assert flood.index_grid[30, 15] > flood.index_grid[0, 0]


def test_erosion_index_sensitive_to_vegetation_cover_and_slope() -> None:
    gentle = make_inclined_plane_dem(rows=20, cols=20, cell_size_m=10.0, slope_pct=2.0)
    steep = make_inclined_plane_dem(rows=20, cols=20, cell_size_m=10.0, slope_pct=15.0)

    def _run_erosion(dem_grid, cover_pct: float):
        valid = np.isfinite(dem_grid.elevation)
        s_deg, _ = compute_slope(dem_grid.elevation, dem_grid.resolution_m)
        fdir = compute_d8_flow_direction(dem_grid.elevation, dem_grid.resolution_m)
        facc = compute_flow_accumulation(fdir, valid)
        return compute_erosion_index(
            slope_deg=s_deg,
            flow_accumulation=facc,
            cell_size_m=dem_grid.resolution_m,
            vegetation_cover_pct=cover_pct,
        )

    er_gentle_veg = _run_erosion(gentle, 85.0)
    er_steep_veg = _run_erosion(steep, 85.0)
    er_steep_bare = _run_erosion(steep, 5.0)

    assert er_steep_bare.is_relative_index is True
    assert float(np.nanmean(er_steep_veg.index_grid)) > float(np.nanmean(er_gentle_veg.index_grid))
    assert float(np.nanmean(er_steep_bare.index_grid)) > float(np.nanmean(er_steep_veg.index_grid))
    assert abs(sum(c["percentage"] for c in er_steep_bare.class_stats) - 100.0) < 0.2
