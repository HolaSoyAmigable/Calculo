"""Servicio de simulación hidrológica completa: SCS-CN, Racional, Enrutamiento e Hidrograma."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from hydrology_engine import (
    ENGINE_DISPLAY_NAME,
    SCSUnitHydrographModel,
    compute_rational_method,
    compute_scs_cn,
    estimate_channel_water_depth_manning,
    load_dem_geotiff,
    priority_flood_fill,
    route_runoff_spatial,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import DEM, Parcel, RainfallEvent, Simulation, SimulationResult
from app.schemas.simulation import SimulationCreate
from app.services.agronomy_service import compute_parcel_agronomy
from app.services.dem_service import _apply_colormap
from app.services.hydrology_service import load_dem_hydrology, process_dem_hydrology

# Escenarios predefinidos (lámina mm, duración min, etiqueta)
SCENARIO_PRESETS: dict[str, tuple[float, float, str]] = {
    "low": (20.0, 60.0, "Escenario Baja intensidad (20 mm / 60 min)"),
    "medium": (50.0, 90.0, "Escenario Media intensidad (50 mm / 90 min)"),
    "high": (90.0, 120.0, "Escenario Alta intensidad (90 mm / 120 min)"),
}

# Rango de CN admitido por la fórmula SCS Lag (hydrology_engine.rational)
SCS_LAG_CN_MIN = 30.0
SCS_LAG_CN_MAX = 99.0

# Láminas sintéticas de referencia por periodo de retorno (zona Bajío, 90 min)
RETURN_PERIOD_DEPTHS_MM: dict[int, float] = {
    2: 32.0,
    5: 48.0,
    10: 60.0,
    25: 78.0,
    50: 92.0,
    100: 108.0,
}

# Escala accesible Azul -> Cian -> Amarillo -> Naranja -> Magenta para volumen acumulado
RUNOFF_STOPS = np.array(
    [
        [15, 23, 42],
        [14, 165, 233],
        [52, 211, 153],
        [250, 204, 21],
        [249, 115, 22],
        [217, 70, 239],
    ],
    dtype=np.float32,
)

PONDING_STOPS = np.array(
    [
        [125, 211, 252],
        [14, 165, 233],
        [37, 99, 235],
        [30, 58, 138],
    ],
    dtype=np.float32,
)


def _sim_dir(sim_id: uuid.UUID) -> Path:
    settings = get_settings()
    folder = Path(settings.storage_dir) / "simulations" / str(sim_id)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _save_float_tif(path: Path, arr: np.ndarray, crs_epsg: str, transform: Any) -> None:
    rows, cols = arr.shape
    clean = np.where(np.isfinite(arr), arr, -9999.0).astype(np.float32)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=rows,
        width=cols,
        count=1,
        dtype="float32",
        crs=crs_epsg,
        transform=transform,
        nodata=-9999.0,
        compress="deflate",
    ) as dst:
        dst.write(clean, 1)


def _resolve_storm_inputs(
    db: Session, payload: SimulationCreate
) -> tuple[float, float, float, str, list[str]]:
    """Devuelve (depth_mm, duration_min, intensity_mm_h, label, warnings)."""
    warnings: list[str] = []

    if payload.scenario_type in SCENARIO_PRESETS:
        depth, dur, default_label = SCENARIO_PRESETS[payload.scenario_type]
        if payload.precipitation_mm is not None:
            depth = payload.precipitation_mm
        if payload.duration_min is not None:
            dur = payload.duration_min
        intensity = payload.intensity_mm_h or round(depth / (dur / 60.0), 2)
        return depth, dur, intensity, default_label, warnings

    if payload.scenario_type == "return_period":
        rp = payload.return_period_years or 10
        # Interpolar suavemente si no está en la tabla exacta
        rps = sorted(RETURN_PERIOD_DEPTHS_MM.keys())
        depths = [RETURN_PERIOD_DEPTHS_MM[k] for k in rps]
        depth = float(np.interp(rp, rps, depths))
        dur = payload.duration_min or 90.0
        intensity = payload.intensity_mm_h or round(depth / (dur / 60.0), 2)
        warnings.append(
            f"Lluvia sintética de referencia para periodo de retorno T={rp} años "
            "(calibrar con curvas IDF locales para diseño definitivo)."
        )
        return round(depth, 2), dur, intensity, f"Periodo de retorno T={rp} años", warnings

    if payload.scenario_type == "recorded_event":
        if payload.rainfall_event_id is None:
            raise ValueError("Debes seleccionar un rainfall_event_id para escenario registrado.")
        ev = db.get(RainfallEvent, payload.rainfall_event_id)
        if ev is None:
            raise ValueError("Evento de precipitación no encontrado.")
        return (
            ev.total_depth_mm,
            ev.duration_min,
            ev.intensity_mm_h,
            ev.name or f"Evento {ev.start_time.strftime('%Y-%m-%d')}",
            warnings,
        )

    # custom
    if payload.precipitation_mm is None:
        raise ValueError("En escenario personalizado debes indicar precipitation_mm.")
    dur = payload.duration_min or 60.0
    intensity = payload.intensity_mm_h or round(payload.precipitation_mm / (dur / 60.0), 2)
    return (
        payload.precipitation_mm,
        dur,
        intensity,
        f"Personalizado ({payload.precipitation_mm:.1f} mm / {dur:.0f} min)",
        warnings,
    )


def run_hydrological_simulation(
    db: Session,
    *,
    parcel: Parcel,
    dem: DEM,
    payload: SimulationCreate,
    user_id: uuid.UUID | None,
) -> Simulation:
    """Ejecuta el pipeline completo de simulación RF-06 y persiste resultados."""
    depth_mm, duration_min, intensity_mm_h, default_name, extra_warnings = _resolve_storm_inputs(
        db, payload
    )

    # 1. Asegurar hidrología espacial (D8 y cauce principal) en el DEM
    dem_folder = Path(dem.file_path).parent
    if (
        dem.hydrology_path is None
        or not Path(dem.hydrology_path).exists()
        or not (dem_folder / "flow_dir.tif").exists()
        or not (dem_folder / "flow_acc.tif").exists()
    ):
        hydro_net = process_dem_hydrology(db, dem=dem, preserve_depressions=False)
    else:
        hydro_net = load_dem_hydrology(dem)

    # 2. Determinar CN compuesto (o override explícito)
    dom_hsg, practice_key, composite_cn, agro_warnings = compute_parcel_agronomy(db, parcel)
    cn_used = float(payload.cn_override) if payload.cn_override is not None else composite_cn

    # 3. Método SCS-CN
    mean_slope_m_m = float(dem.stats_json.get("slope_pct_mean", 5.0)) / 100.0
    scs_res = compute_scs_cn(
        precipitation_mm=depth_mm,
        cn_ii=cn_used,
        area_ha=parcel.area_ha,
        amc=payload.amc_condition,
        lambda_ratio=payload.lambda_ratio,
        adjust_for_slope=payload.adjust_cn_for_slope,
        mean_slope_m_m=mean_slope_m_m,
    )

    # 4. Método Racional + tiempo de concentración
    ch_len = max(25.0, float(hydro_net["stats"].get("main_channel_length_m", 100.0)))
    ch_slope = max(0.002, float(hydro_net["stats"].get("main_channel_slope_m_m", 0.02)))
    c_val = (
        float(payload.runoff_c_override)
        if payload.runoff_c_override is not None
        else max(0.15, min(0.95, scs_res.runoff_coefficient if scs_res.runoff_mm > 0 else 0.25))
    )
    # SCS Lag solo es válido para CN en [30, 99]; el ajuste AMC I/III puede sacar al CN de ese
    # rango (p. ej. CN 50 en AMC I -> 29.6), así que se acota en lugar de abortar la simulación.
    cn_for_tc = min(SCS_LAG_CN_MAX, max(SCS_LAG_CN_MIN, scs_res.cn_adjusted))
    if payload.tc_method == "scs_lag" and cn_for_tc != scs_res.cn_adjusted:
        extra_warnings.append(
            f"El CN ajustado ({scs_res.cn_adjusted:.1f}) está fuera del rango de la fórmula "
            f"SCS Lag [{SCS_LAG_CN_MIN:.0f}, {SCS_LAG_CN_MAX:.0f}]; se usó CN={cn_for_tc:.0f} "
            "para el tiempo de concentración."
        )
    rational_res = compute_rational_method(
        runoff_coefficient_c=c_val,
        intensity_mm_h=intensity_mm_h,
        area_ha=parcel.area_ha,
        storm_duration_min=duration_min,
        channel_length_m=ch_len,
        channel_slope_m_m=ch_slope,
        tc_method=payload.tc_method,
        cn=cn_for_tc,
        max_area_ha=payload.rational_max_area_ha,
    )

    # 5. Hidrograma Unitario Sintético SCS + Hietograma
    uh_model = SCSUnitHydrographModel()
    hydrograph = uh_model.compute_hydrograph(
        total_depth_mm=depth_mm,
        duration_min=duration_min,
        area_ha=parcel.area_ha,
        cn_ii=scs_res.cn_adjusted,
        tc_min=rational_res.tc_min,
        amc="II",  # ya ajustado en scs_res.cn_adjusted
        lambda_ratio=payload.lambda_ratio,
        distribution=payload.distribution_type,
    )

    # 6. Enrutamiento espacial de Q sobre la red D8
    dem_grid = load_dem_geotiff(dem.file_path)
    dem_folder = Path(dem.file_path).parent
    with rasterio.open(dem_folder / "flow_dir.tif") as src_fdir:
        fdir = src_fdir.read(1)
    _, dep_depth = priority_flood_fill(dem_grid.elevation, epsilon=0.0)
    valid_mask = np.isfinite(dem_grid.elevation)

    if scs_res.runoff_mm <= 0.0 and payload.runoff_c_override is None:
        # Sin escurrimiento SCS-CN no hay caudal que enrutar ni tirante en el cauce; el Racional
        # con C mínimo (0.15-0.25) solo queda como dato informativo en summary_metrics.
        effective_peak_q = 0.0
    else:
        effective_peak_q = max(
            hydrograph.peak_discharge_m3_s, rational_res.peak_discharge_m3_s * 0.5
        )
    routed = route_runoff_spatial(
        flow_direction=fdir,
        valid_mask=valid_mask,
        depression_depth_m=dep_depth,
        runoff_mm=scs_res.runoff_mm,
        cell_size_m=dem_grid.resolution_m,
        outlet_peak_discharge_m3_s=effective_peak_q,
    )

    # 7. Sección transversal + tirante estimado (para tarjeta Validación #N)
    raw_cs = hydro_net.get("cross_section", {})
    manning = estimate_channel_water_depth_manning(
        distances_m=list(raw_cs.get("distances_m", [])),
        elevations_m=list(raw_cs.get("elevations_m", [])),
        discharge_m3_s=effective_peak_q,
        slope_m_m=ch_slope,
        manning_n=payload.manning_n,
    )
    cross_section_payload = {
        **raw_cs,
        **manning,
        "data_origin": "estimated",
    }

    # 8. Persistir rasters y overlays PNG de simulación
    sim_id = uuid.uuid4()
    sim_folder = _sim_dir(sim_id)
    runoff_tif = sim_folder / "runoff_volume.tif"
    runoff_png = sim_folder / "runoff_volume.png"
    ponding_tif = sim_folder / "ponding_depth.tif"
    ponding_png = sim_folder / "ponding_depth.png"

    _save_float_tif(runoff_tif, routed.accumulated_volume_m3, dem_grid.crs_epsg, dem_grid.transform)
    log_vol = np.where(
        np.isfinite(routed.accumulated_volume_m3),
        np.log1p(np.maximum(0.0, routed.accumulated_volume_m3)),
        np.nan,
    )
    _apply_colormap(log_vol, RUNOFF_STOPS, alpha_val=220).save(runoff_png)

    _save_float_tif(ponding_tif, routed.ponding_depth_m, dem_grid.crs_epsg, dem_grid.transform)
    _apply_colormap(
        routed.ponding_depth_m,
        PONDING_STOPS,
        vmin=0.02,
        vmax=max(0.4, float(routed.stats["ponding_max_depth_m"])),
        transparent_below=0.02,
        alpha_val=230,
    ).save(ponding_png)

    # Número secuencial "Validación #N" por parcela
    prev_max = (
        db.scalar(
            select(func.max(Simulation.validation_number)).where(Simulation.parcel_id == parcel.id)
        )
        or 0
    )
    validation_num = int(prev_max) + 1

    all_warnings = extra_warnings + agro_warnings + rational_res.warnings

    summary_metrics: dict[str, Any] = {
        "area_ha": parcel.area_ha,
        "dominant_hsg": dom_hsg,
        "practice_key": practice_key,
        "scs_cn": asdict(scs_res),
        "rational": asdict(rational_res),
        "routing": routed.stats,
        "hydrograph_peak_m3_s": hydrograph.peak_discharge_m3_s,
        "hydrograph_time_to_peak_min": hydrograph.time_to_peak_min,
        "water_depth_m": manning["water_depth_m"],
        "velocity_m_s": manning["velocity_m_s"],
        "main_channel_length_m": ch_len,
        "main_channel_slope_pct": round(ch_slope * 100.0, 2),
    }

    now = datetime.now(UTC)
    sim = Simulation(
        id=sim_id,
        parcel_id=parcel.id,
        dem_id=dem.id,
        rainfall_event_id=payload.rainfall_event_id,
        created_by=user_id,
        validation_number=validation_num,
        name=((payload.name or "").strip() or default_name)[:180],
        scenario_type=payload.scenario_type,
        agricultural_period=payload.agricultural_period,
        amc_condition=payload.amc_condition,
        lambda_ratio=payload.lambda_ratio,
        tc_method=payload.tc_method,
        distribution_type=payload.distribution_type,
        parameters_json={
            "precipitation_mm": depth_mm,
            "duration_min": duration_min,
            "intensity_mm_h": intensity_mm_h,
            "cn_input": cn_used,
            "cn_adjusted": scs_res.cn_adjusted,
            "amc_condition": payload.amc_condition,
            "lambda_ratio": payload.lambda_ratio,
            "adjust_cn_for_slope": payload.adjust_cn_for_slope,
            "tc_method": payload.tc_method,
            "distribution_type": payload.distribution_type,
            "manning_n": payload.manning_n,
        },
        summary_metrics=summary_metrics,
        hydrograph_json=asdict(hydrograph),
        cross_section_json=cross_section_payload,
        warnings_json=all_warnings,
        engine_version=ENGINE_DISPLAY_NAME,
        status="completed",
        data_origin="estimated",
        completed_at=now,
    )
    db.add(sim)
    db.flush()

    db.add(
        SimulationResult(
            simulation_id=sim.id,
            layer_type="runoff_volume",
            file_path=str(runoff_tif),
            preview_png_path=str(runoff_png),
            stats_json=routed.stats,
            data_origin="estimated",
        )
    )
    db.add(
        SimulationResult(
            simulation_id=sim.id,
            layer_type="ponding_depth",
            file_path=str(ponding_tif),
            preview_png_path=str(ponding_png),
            stats_json={
                "ponding_area_ha": routed.stats["ponding_area_ha"],
                "ponding_volume_m3": routed.stats["ponding_volume_m3"],
                "ponding_max_depth_m": routed.stats["ponding_max_depth_m"],
            },
            data_origin="estimated",
        )
    )
    db.flush()
    return sim


def get_simulation_overlay_path(db: Session, sim: Simulation, layer: str) -> Path:
    res = db.scalar(
        select(SimulationResult).where(
            SimulationResult.simulation_id == sim.id,
            SimulationResult.layer_type == layer,
        )
    )
    if res is None or not res.preview_png_path or not Path(res.preview_png_path).exists():
        raise FileNotFoundError(f"Capa '{layer}' no disponible para la simulación {sim.id}")
    return Path(res.preview_png_path)
