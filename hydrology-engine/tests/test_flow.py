"""Pruebas unitarias de hidrología espacial (D8, acumulación, pit filling) en DEMs sintéticos."""

from __future__ import annotations

import numpy as np
from hydrology_engine.flow import (
    analyze_flow_network,
    compute_d8_flow_direction,
    compute_flow_accumulation,
)
from hydrology_engine.synthetic_dems import (
    make_bowl_dem,
    make_inclined_plane_dem,
    make_v_valley_dem,
)


def test_d8_and_accumulation_exact_on_inclined_plane() -> None:
    # Plano inclinado exacto hacia el sur (código D8 = 4)
    dem = make_inclined_plane_dem(rows=20, cols=15, cell_size_m=10.0, slope_pct=8.0)
    valid = np.isfinite(dem.elevation)
    fdir = compute_d8_flow_direction(dem.elevation, dem.resolution_m)
    facc = compute_flow_accumulation(fdir, valid)

    # Todas las filas menos la última drenan exactamente al Sur (código 4)
    assert np.all(fdir[:-1, :] == 4)
    # La última fila es borde de salida (código 0)
    assert np.all(fdir[-1, :] == 0)

    # Acumulación exacta en la fila r debe ser r + 1 en todas las columnas
    for r in range(20):
        assert np.all(facc[r, :] == r + 1)


def test_bowl_dem_pit_filling_vs_preserve_depressions() -> None:
    dem = make_bowl_dem(rows=25, cols=25, cell_size_m=10.0, rim_elev_m=1900.0, depth_m=4.0)

    # 1. Conservando depresiones reales: el flujo converge al sumidero central (12, 12)
    res_keep = analyze_flow_network(
        dem,
        preserve_depressions=True,
        min_real_depression_depth_m=0.5,
        stream_threshold_cells=10,
    )
    assert res_keep.stats["preserved_sinks_count"] == 1
    assert res_keep.flow_direction[12, 12] == 0
    assert res_keep.flow_accumulation[12, 12] > 200

    # 2. Pit filling completo: se rellena la depresión y el flujo drena hacia el borde
    res_fill = analyze_flow_network(
        dem,
        preserve_depressions=False,
        stream_threshold_cells=10,
    )
    assert res_fill.stats["preserved_sinks_count"] == 0
    assert res_fill.flow_direction[12, 12] != 0


def test_v_valley_converges_to_central_channel() -> None:
    dem = make_v_valley_dem(rows=31, cols=31, cell_size_m=10.0)
    res = analyze_flow_network(dem, preserve_depressions=False, stream_threshold_cells=25)

    # La columna central (col=15) concentra el flujo hacia el sur (fila 30)
    assert res.flow_accumulation[30, 15] == np.max(res.flow_accumulation)
    assert res.flow_accumulation[30, 15] > 500
    assert res.stats["main_channel_length_m"] >= 200.0
    assert 2.0 <= res.stats["main_channel_slope_pct"] <= 5.0
    assert len(res.streams_geojson["features"]) >= 1
    assert len(res.outlets_geojson["features"]) >= 1
    assert len(res.cross_section["elevations_m"]) >= 5
