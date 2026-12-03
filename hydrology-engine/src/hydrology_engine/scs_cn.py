"""Método SCS-CN (NRCS TR-55) para lluvia efectiva, escurrimiento directo e infiltración (RF-06a).

Ecuaciones explícitas:
- Retención potencial máxima: S = (25400 / CN) - 254  [mm]
- Abstracción inicial: Ia = lambda * S  [mm]  (lambda = 0.2 por defecto, configurable ej. 0.05)
- Escurrimiento directo:
      Q = (P - Ia)^2 / (P - Ia + S)   si P > Ia
      Q = 0                           si P <= Ia
- Ajuste AMC I / III (Chow et al., 1988):
      CN_I   = (4.2 * CN_II) / (10 - 0.058 * CN_II)
      CN_III = (23 * CN_II)  / (10 + 0.13 * CN_II)
- Ajuste opcional por pendiente (Sharpley & Williams, 1990):
      CN_II_alpha = ((CN_III - CN_II) / 3) * (1 - 2 * exp(-13.86 * slope)) + CN_II
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

AMCCondition = Literal["I", "II", "III"]


@dataclass(frozen=True, slots=True)
class SCSCNResult:
    cn_input: float
    cn_adjusted: float
    amc: AMCCondition
    slope_adjusted: bool
    lambda_ratio: float
    precipitation_mm: float
    retention_s_mm: float
    initial_abstraction_mm: float
    effective_initial_abstraction_mm: float
    runoff_mm: float
    continuing_infiltration_mm: float
    total_infiltration_and_abstractions_mm: float
    runoff_coefficient: float
    runoff_volume_m3: float
    infiltration_volume_m3: float


def adjust_cn_amc(cn_ii: float, amc: AMCCondition) -> float:
    """Ajusta el Número de Curva desde AMC II hacia AMC I (seco) o AMC III (húmedo)."""
    if not (1.0 <= cn_ii <= 100.0):
        raise ValueError(f"CN debe estar en el rango [1, 100]: {cn_ii}")
    if amc == "II":
        return float(cn_ii)
    if amc == "I":
        val = (4.2 * cn_ii) / (10.0 - 0.058 * cn_ii)
        return float(max(1.0, min(100.0, val)))
    if amc == "III":
        val = (23.0 * cn_ii) / (10.0 + 0.13 * cn_ii)
        return float(max(1.0, min(100.0, val)))
    raise ValueError(f"Condición AMC inválida: '{amc}'. Usa 'I', 'II' o 'III'.")


def adjust_cn_for_slope(cn_ii: float, slope_m_m: float) -> float:
    """Ajuste opcional de CN_II por pendiente del terreno (Sharpley & Williams, 1990)."""
    if slope_m_m <= 0.0:
        return float(cn_ii)
    cn_iii = adjust_cn_amc(cn_ii, "III")
    cn_adj = ((cn_iii - cn_ii) / 3.0) * (1.0 - 2.0 * math.exp(-13.86 * slope_m_m)) + cn_ii
    return float(max(1.0, min(99.5, cn_adj)))


def compute_scs_cn(
    *,
    precipitation_mm: float,
    cn_ii: float,
    area_ha: float,
    amc: AMCCondition = "II",
    lambda_ratio: float = 0.2,
    adjust_for_slope: bool = False,
    mean_slope_m_m: float = 0.05,
) -> SCSCNResult:
    """Calcula escurrimiento directo (mm y m³) y desglose de infiltración mediante SCS-CN."""
    if precipitation_mm < 0.0:
        raise ValueError("La precipitación (mm) no puede ser negativa.")
    if not (1.0 <= cn_ii <= 100.0):
        raise ValueError(f"CN fuera de rango [1, 100]: {cn_ii}")
    if area_ha <= 0.0:
        raise ValueError("El área de la parcela (ha) debe ser positiva.")
    if not (0.0 <= lambda_ratio <= 0.5):
        raise ValueError(f"lambda_ratio debe estar entre 0 y 0.5: {lambda_ratio}")

    cn_base = adjust_cn_for_slope(cn_ii, mean_slope_m_m) if adjust_for_slope else float(cn_ii)
    cn_eff = adjust_cn_amc(cn_base, amc)

    s_mm = (25400.0 / cn_eff) - 254.0
    ia_mm = lambda_ratio * s_mm

    if precipitation_mm > ia_mm:
        runoff_mm = ((precipitation_mm - ia_mm) ** 2) / (precipitation_mm - ia_mm + s_mm)
    else:
        runoff_mm = 0.0

    ia_eff = min(precipitation_mm, ia_mm)
    continuing_infil = max(0.0, precipitation_mm - ia_eff - runoff_mm)
    total_losses = max(0.0, precipitation_mm - runoff_mm)
    runoff_coeff = (runoff_mm / precipitation_mm) if precipitation_mm > 0.0 else 0.0

    # 1 mm sobre 1 ha (10,000 m²) = 10 m³
    runoff_vol_m3 = runoff_mm * 10.0 * area_ha
    infil_vol_m3 = total_losses * 10.0 * area_ha

    return SCSCNResult(
        cn_input=round(cn_ii, 2),
        cn_adjusted=round(cn_eff, 2),
        amc=amc,
        slope_adjusted=adjust_for_slope,
        lambda_ratio=round(lambda_ratio, 3),
        precipitation_mm=round(precipitation_mm, 3),
        retention_s_mm=round(s_mm, 3),
        initial_abstraction_mm=round(ia_mm, 3),
        effective_initial_abstraction_mm=round(ia_eff, 3),
        runoff_mm=round(runoff_mm, 3),
        continuing_infiltration_mm=round(continuing_infil, 3),
        total_infiltration_and_abstractions_mm=round(total_losses, 3),
        runoff_coefficient=round(runoff_coeff, 4),
        runoff_volume_m3=round(runoff_vol_m3, 2),
        infiltration_volume_m3=round(infil_vol_m3, 2),
    )
