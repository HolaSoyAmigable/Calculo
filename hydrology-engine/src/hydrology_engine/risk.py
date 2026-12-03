"""Zonas susceptibles a inundación y erosión hídrica (RF-08).

- Susceptibilidad a inundación: índice multicriterio normalizado [0, 1] basado en
  TWI (Topographic Wetness Index), profundidad de encharcamiento/depresión,
  volumen acumulado de escurrimiento y baja pendiente relativa.
- Erosión hídrica: índice semicuantitativo relativo tipo LS-factor (Moore & Burch / RUSLE
  simplificado) ponderado por factor de cobertura vegetal C. Claramente etiquetado como
  índice relativo (no tasa absoluta de pérdida de suelo en t/ha/año).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

DEFAULT_CLASS_THRESHOLDS: tuple[float, float, float, float] = (0.20, 0.40, 0.60, 0.80)

RISK_CLASS_LABELS: tuple[tuple[int, str, str], ...] = (
    (1, "muy_baja", "Muy baja"),
    (2, "baja", "Baja"),
    (3, "media", "Media"),
    (4, "alta", "Alta"),
    (5, "muy_alta", "Muy alta"),
)


@dataclass
class RiskMapResult:
    kind: str  # "flood_risk" | "erosion_index"
    is_relative_index: bool
    index_grid: np.ndarray  # float32 [0..1], NaN fuera
    class_grid: np.ndarray  # uint8 1..5, 0 fuera
    thresholds: list[float]
    class_stats: list[dict[str, Any]]
    total_area_ha: float
    high_risk_area_ha: float
    high_risk_pct: float
    attention_alerts: list[str]


def _robust_normalize(arr: np.ndarray, valid: np.ndarray, p_high: float = 98.0) -> np.ndarray:
    out = np.zeros_like(arr, dtype=np.float32)
    if not np.any(valid):
        return out
    vals = arr[valid].astype(np.float64)
    lo = float(np.percentile(vals, 2.0))
    hi = float(np.percentile(vals, p_high))
    if hi <= lo + 1e-9:
        hi = float(np.max(vals))
        lo = float(np.min(vals))
    span = hi - lo
    if span <= 1e-9:
        return out
    norm = np.clip((arr - lo) / span, 0.0, 1.0)
    out[valid] = norm[valid].astype(np.float32)
    return out


def classify_index(
    index_grid: np.ndarray,
    valid: np.ndarray,
    thresholds: tuple[float, float, float, float] | list[float] = DEFAULT_CLASS_THRESHOLDS,
) -> tuple[np.ndarray, list[float]]:
    """Clasifica un índice normalizado [0, 1] en 5 clases (1=Muy baja .. 5=Muy alta)."""
    t = sorted(float(v) for v in thresholds)
    if len(t) != 4 or not (0.0 < t[0] < t[1] < t[2] < t[3] < 1.0):
        raise ValueError(
            "Los umbrales deben ser 4 valores crecientes estrictamente entre 0 y 1 "
            "(ej. [0.2, 0.4, 0.6, 0.8])."
        )

    cls = np.zeros(index_grid.shape, dtype=np.uint8)
    cls[valid] = 1
    cls[valid & (index_grid >= t[0])] = 2
    cls[valid & (index_grid >= t[1])] = 3
    cls[valid & (index_grid >= t[2])] = 4
    cls[valid & (index_grid >= t[3])] = 5
    return cls, [round(v, 3) for v in t]


def _compute_class_stats(
    class_grid: np.ndarray,
    valid: np.ndarray,
    cell_size_m: float,
) -> tuple[list[dict[str, Any]], float, float, float]:
    total_cells = int(np.sum(valid))
    cell_area_m2 = cell_size_m * cell_size_m
    total_area_ha = (total_cells * cell_area_m2) / 10_000.0

    stats: list[dict[str, Any]] = []
    high_cells = 0
    for code, key, label in RISK_CLASS_LABELS:
        cnt = int(np.sum(class_grid == code))
        area_ha = (cnt * cell_area_m2) / 10_000.0
        pct = (cnt / total_cells * 100.0) if total_cells > 0 else 0.0
        if code >= 4:
            high_cells += cnt
        stats.append(
            {
                "class_code": code,
                "key": key,
                "label": label,
                "cells": cnt,
                "area_m2": round(cnt * cell_area_m2, 2),
                "area_ha": round(area_ha, 4),
                "percentage": round(pct, 2),
            }
        )

    high_ha = (high_cells * cell_area_m2) / 10_000.0
    high_pct = (high_cells / total_cells * 100.0) if total_cells > 0 else 0.0
    return stats, round(total_area_ha, 4), round(high_ha, 4), round(high_pct, 2)


def compute_flood_susceptibility(
    *,
    slope_deg: np.ndarray,
    flow_accumulation: np.ndarray,
    accumulated_volume_m3: np.ndarray,
    ponding_depth_m: np.ndarray,
    cell_size_m: float,
    thresholds: list[float] | tuple[float, float, float, float] = DEFAULT_CLASS_THRESHOLDS,
) -> RiskMapResult:
    """Calcula el mapa de susceptibilidad a inundación / encharcamiento en 5 clases."""
    valid = np.isfinite(slope_deg) & (flow_accumulation > 0)
    if not np.any(valid):
        raise ValueError("No hay celdas válidas para evaluar susceptibilidad a inundación.")

    # 1. Topographic Wetness Index: TWI = ln(a / (tan(beta) + 0.005))
    tan_beta = np.tan(np.radians(np.where(valid, np.maximum(0.0, slope_deg), 0.0)))
    specific_area = np.where(valid, flow_accumulation.astype(np.float64) * cell_size_m, 1.0)
    twi = np.log(np.maximum(specific_area, 1.0) / (tan_beta + 0.005))
    twi_norm = _robust_normalize(twi, valid)

    # 2. Volumen acumulado de escurrimiento (escala logarítmica)
    vol_clean = np.where(
        valid & np.isfinite(accumulated_volume_m3),
        np.maximum(0.0, accumulated_volume_m3),
        0.0,
    )
    vol_log = np.log1p(vol_clean)
    vol_norm = _robust_normalize(vol_log, valid)

    # 3. Profundidad de encharcamiento en depresiones
    pond_clean = np.where(
        valid & np.isfinite(ponding_depth_m), np.maximum(0.0, ponding_depth_m), 0.0
    )
    pond_norm = np.where(valid, np.clip(pond_clean / 0.35, 0.0, 1.0), 0.0).astype(np.float32)

    # 4. Baja pendiente relativa (zonas planas acumulan agua)
    slope_norm = _robust_normalize(np.where(valid, slope_deg, 0.0), valid)
    flatness = np.where(valid, 1.0 - slope_norm, 0.0).astype(np.float32)

    # Índice compuesto [0, 1]
    has_ponding = bool(np.any(pond_clean > 0.02))
    if has_ponding:
        raw_index = 0.35 * twi_norm + 0.30 * vol_norm + 0.25 * pond_norm + 0.10 * flatness
    else:
        raw_index = 0.45 * twi_norm + 0.40 * vol_norm + 0.15 * flatness

    index_grid = np.where(valid, np.clip(raw_index, 0.0, 1.0), np.nan).astype(np.float32)
    class_grid, clean_thresh = classify_index(index_grid, valid, thresholds)
    class_stats, total_ha, high_ha, high_pct = _compute_class_stats(class_grid, valid, cell_size_m)

    alerts: list[str] = []
    very_high = class_stats[4]
    if very_high["area_ha"] > 0:
        alerts.append(
            f"Zona de susceptibilidad MUY ALTA a inundación/encharcamiento: "
            f"{very_high['area_ha']:.2f} ha ({very_high['percentage']:.1f}% de la parcela)."
        )
    if high_pct >= 15.0:
        alerts.append(
            f"Atención prioritaria: {high_ha:.2f} ha ({high_pct:.1f}%) presentan susceptibilidad "
            "alta o muy alta; se recomienda drenaje parcelario o nivelación en zonas bajas."
        )
    elif high_ha > 0:
        alerts.append(
            f"Acumulación localizada en cauces y bajos: {high_ha:.2f} ha ({high_pct:.1f}%) "
            "con susceptibilidad alta o muy alta."
        )
    else:
        alerts.append(
            "Bajo el escenario simulado no se detectan zonas extensas de inundación crítica."
        )

    return RiskMapResult(
        kind="flood_risk",
        is_relative_index=False,
        index_grid=index_grid,
        class_grid=class_grid,
        thresholds=clean_thresh,
        class_stats=class_stats,
        total_area_ha=total_ha,
        high_risk_area_ha=high_ha,
        high_risk_pct=high_pct,
        attention_alerts=alerts,
    )


def compute_erosion_index(
    *,
    slope_deg: np.ndarray,
    flow_accumulation: np.ndarray,
    cell_size_m: float,
    vegetation_cover_pct: float = 65.0,
    thresholds: list[float] | tuple[float, float, float, float] = DEFAULT_CLASS_THRESHOLDS,
) -> RiskMapResult:
    """Calcula el índice relativo de susceptibilidad a erosión (LS-factor / RUSLE simplificado).

    NOTA: Es un índice semicuantitativo relativo [0..1] para priorización espacial, NO una tasa
    absoluta de pérdida de suelo en t/ha/año.
    """
    valid = np.isfinite(slope_deg) & (flow_accumulation > 0)
    if not np.any(valid):
        raise ValueError("No hay celdas válidas para evaluar el índice de erosión.")

    # Factor topográfico LS (Moore & Burch): LS = (As / 22.13)^0.4 * (sin(beta) / 0.0896)^1.3
    as_area = np.where(valid, flow_accumulation.astype(np.float64) * cell_size_m, 0.0)
    sin_beta = np.sin(np.radians(np.where(valid, np.maximum(0.0, slope_deg), 0.0)))
    ls_factor = np.power(as_area / 22.13, 0.4) * np.power(sin_beta / 0.0896, 1.3)

    # Factor de cobertura vegetal C simplificado: 0% cobertura -> C=1.0; 100% cobertura -> C=0.12
    cov_clamped = max(0.0, min(100.0, float(vegetation_cover_pct)))
    c_factor = 1.0 - 0.88 * (cov_clamped / 100.0)

    # Índice ponderado con referencia fija de escala (LS*C >= 4.0 -> índice cercano a 1.0)
    # para conservar sensibilidad real al cambiar cobertura vegetal o pendiente
    ls_c = ls_factor * c_factor
    raw_idx = np.where(valid, np.clip(np.log1p(ls_c) / math.log1p(4.5), 0.0, 1.0), np.nan)
    index_grid = raw_idx.astype(np.float32)

    class_grid, clean_thresh = classify_index(index_grid, valid, thresholds)
    class_stats, total_ha, high_ha, high_pct = _compute_class_stats(class_grid, valid, cell_size_m)

    alerts: list[str] = [
        "ÍNDICE RELATIVO (LS-RUSLE simplificado): prioriza sectores con mayor energía erosiva "
        f"(C={c_factor:.2f} para {cov_clamped:.0f}% de cobertura vegetal)."
    ]
    if high_pct >= 15.0:
        alerts.append(
            f"Riesgo erosivo relevante en laderas/cauces: {high_ha:.2f} ha ({high_pct:.1f}%) "
            "en clase alta o muy alta; considerar surcos en contorno, rastrojo o terrazas."
        )
    elif high_ha > 0:
        alerts.append(
            f"Erosión potencial concentrada en {high_ha:.2f} ha ({high_pct:.1f}%) "
            "de mayor pendiente."
        )

    return RiskMapResult(
        kind="erosion_index",
        is_relative_index=True,
        index_grid=index_grid,
        class_grid=class_grid,
        thresholds=clean_thresh,
        class_stats=class_stats,
        total_area_ha=total_ha,
        high_risk_area_ha=high_ha,
        high_risk_pct=high_pct,
        attention_alerts=alerts,
    )
