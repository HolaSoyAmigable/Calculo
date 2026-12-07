"""Pruebas unitarias de referencia (calculadas a mano, tolerancia <= 1%) para Fase 5 (RF-06)."""

from __future__ import annotations

import numpy as np
from hydrology_engine.flow import compute_d8_flow_direction
from hydrology_engine.rational import compute_rational_method, compute_time_of_concentration
from hydrology_engine.routing import (
    SCSUnitHydrographModel,
    estimate_channel_water_depth_manning,
    route_runoff_spatial,
)
from hydrology_engine.scs_cn import adjust_cn_amc, compute_scs_cn
from hydrology_engine.synthetic_dems import make_inclined_plane_dem


def test_scs_cn_hand_calculated_reference_within_1pct() -> None:
    """Caso de referencia clásico TR-55 calculado a mano:
    CN = 80, AMC II, lambda = 0.2, P = 100 mm, A = 10 ha.
    S  = 25400/80 - 254 = 317.5 - 254 = 63.5 mm
    Ia = 0.2 * 63.5 = 12.7 mm
    Q  = (100 - 12.7)^2 / (100 - 12.7 + 63.5) = 87.3^2 / 150.8 = 7621.29 / 150.8 = 50.53906 mm
    Volumen = 50.53906 * 10 * 10 = 5053.91 m³
    Infiltración total (P - Q) = 49.46094 mm
    """
    res = compute_scs_cn(
        precipitation_mm=100.0,
        cn_ii=80.0,
        area_ha=10.0,
        amc="II",
        lambda_ratio=0.2,
    )
    assert abs(res.retention_s_mm - 63.5) / 63.5 < 0.001
    assert abs(res.initial_abstraction_mm - 12.7) / 12.7 < 0.001
    assert abs(res.runoff_mm - 50.5391) / 50.5391 < 0.001  # < 0.1% (criterio <= 1%)
    assert abs(res.runoff_volume_m3 - 5053.91) / 5053.91 < 0.001
    assert abs(res.total_infiltration_and_abstractions_mm - 49.4609) < 0.01

    # Caso P <= Ia -> Q = 0
    res_zero = compute_scs_cn(precipitation_mm=10.0, cn_ii=80.0, area_ha=10.0)
    assert res_zero.runoff_mm == 0.0
    assert res_zero.runoff_volume_m3 == 0.0


def test_scs_cn_amc_monotonicity_and_lambda_sensitivity() -> None:
    # AMC I < AMC II < AMC III en CN y en escurrimiento Q
    cn1 = adjust_cn_amc(80.0, "I")
    cn3 = adjust_cn_amc(80.0, "III")
    assert 62.0 < cn1 < 64.0  # 4.2*80 / (10 - 4.64) = 336 / 5.36 = 62.69
    assert 90.0 < cn3 < 92.0  # 23*80 / (10 + 10.4) = 1840 / 20.4 = 90.20

    r1 = compute_scs_cn(precipitation_mm=60.0, cn_ii=80.0, area_ha=15.0, amc="I")
    r2 = compute_scs_cn(precipitation_mm=60.0, cn_ii=80.0, area_ha=15.0, amc="II")
    r3 = compute_scs_cn(precipitation_mm=60.0, cn_ii=80.0, area_ha=15.0, amc="III")
    assert r1.runoff_mm < r2.runoff_mm < r3.runoff_mm

    # Menor lambda (0.05) produce menor abstracción inicial y mayor Q
    r_lam05 = compute_scs_cn(precipitation_mm=60.0, cn_ii=80.0, area_ha=15.0, lambda_ratio=0.05)
    assert r_lam05.runoff_mm > r2.runoff_mm


def test_scs_lag_matches_nrcs_imperial_formula() -> None:
    """SCS Lag NRCS en unidades originales: t_L = l^0.8 (S+1)^0.7 / (1900 Y^0.5) [h], l en ft.
    L = 500 m (1640.42 ft), Y = 2 %, CN = 80 -> S + 1 = 3.5 in -> t_L = 0.334 h -> tc = 33.38 min.
    """
    l_ft = 500.0 * 3.28084
    t_lag_hr = (l_ft**0.8) * ((1000.0 / 80.0 - 9.0) ** 0.7) / (1900.0 * (2.0**0.5))
    expected_tc = t_lag_hr / 0.6 * 60.0
    tc = compute_time_of_concentration(
        channel_length_m=500.0, channel_slope_m_m=0.02, method="scs_lag", cn=80.0
    )
    assert abs(tc - expected_tc) / expected_tc < 0.005
    assert abs(tc - 33.38) < 0.1


def test_rational_method_and_kirpich_reference() -> None:
    """Caso calculado a mano:
    C = 0.55, i = 45 mm/h, A = 18 ha -> Q = 0.55 * 45 * 18 / 360 = 1.2375 m³/s.
    Kirpich: L = 500 m, S = 0.04 -> tc = 0.0195 * 500^0.77 * 0.04^-0.385 = 8.03 min.
    """
    tc = compute_time_of_concentration(channel_length_m=500.0, channel_slope_m_m=0.04)
    expected_tc = 0.0195 * (500.0**0.77) * (0.04**-0.385)
    assert abs(tc - expected_tc) / expected_tc < 0.005

    res = compute_rational_method(
        runoff_coefficient_c=0.55,
        intensity_mm_h=45.0,
        area_ha=18.0,
        storm_duration_min=60.0,
        channel_length_m=500.0,
        channel_slope_m_m=0.04,
    )
    assert abs(res.peak_discharge_m3_s - 1.2375) / 1.2375 < 0.001
    assert res.is_applicable is True
    assert len(res.warnings) == 0

    # Validar advertencias cuando A > max_area_ha y duración < t_c
    res_warn = compute_rational_method(
        runoff_coefficient_c=0.55,
        intensity_mm_h=45.0,
        area_ha=120.0,
        storm_duration_min=5.0,
        channel_length_m=500.0,
        channel_slope_m_m=0.04,
        max_area_ha=80.0,
    )
    assert res_warn.is_applicable is False
    assert res_warn.area_valid is False
    assert res_warn.duration_valid is False
    assert len(res_warn.warnings) == 2


def test_scs_unit_hydrograph_mass_conservation_and_spatial_routing() -> None:
    model = SCSUnitHydrographModel()
    scs = compute_scs_cn(precipitation_mm=65.0, cn_ii=82.0, area_ha=18.0)

    for dist in ("uniform", "alternating_blocks", "scs_type_ii"):
        uh = model.compute_hydrograph(
            total_depth_mm=65.0,
            duration_min=90.0,
            area_ha=18.0,
            cn_ii=82.0,
            tc_min=15.0,
            distribution=dist,  # type: ignore[arg-type]
        )
        assert uh.peak_discharge_m3_s > 0
        # Conservación de volumen total <= 1% respecto a SCS-CN
        assert abs(uh.total_runoff_volume_m3 - scs.runoff_volume_m3) / scs.runoff_volume_m3 < 0.01

    # Enrutamiento espacial sobre plano inclinado
    dem = make_inclined_plane_dem(rows=10, cols=10, cell_size_m=10.0)
    valid = np.isfinite(dem.elevation)
    fdir = compute_d8_flow_direction(dem.elevation, dem.resolution_m)
    routed = route_runoff_spatial(
        flow_direction=fdir,
        valid_mask=valid,
        depression_depth_m=np.zeros_like(dem.elevation),
        runoff_mm=25.0,
        cell_size_m=10.0,
        outlet_peak_discharge_m3_s=0.5,
    )
    # Cada columna de 10 celdas de 100 m² recibe 25 mm -> 10 * 100 * 0.025 = 25.0 m³ en el borde sur
    assert abs(routed.stats["max_accumulated_volume_m3"] - 25.0) < 0.01

    # Sección en V (talud 10H:1V): solución analítica Manning Q=1.2 m³/s -> h ≈ 0.295 m
    cs = estimate_channel_water_depth_manning(
        distances_m=[-20.0, -10.0, 0.0, 10.0, 20.0],
        elevations_m=[1890.0, 1889.0, 1888.0, 1889.0, 1890.0],
        discharge_m3_s=1.2,
        slope_m_m=0.03,
    )
    assert abs(cs["water_depth_m"] - 0.295) < 0.01
    assert cs["water_level_m"] > 1888.2
    assert cs["velocity_m_s"] > 0.5
