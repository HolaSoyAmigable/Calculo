"""Método Racional (Q = C·i·A / 360) y tiempo de concentración Kirpich / SCS Lag (RF-06b).

Validaciones obligatorias:
- Solo aplicable a cuencas pequeñas (área máxima configurable, 80 ha por defecto).
- La duración de la lluvia debe ser >= tiempo de concentración (t_c).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

TCMethod = Literal["kirpich", "scs_lag"]

# Coeficiente de la fórmula SCS Lag para L en metros: (1 m = 3.28084 ft)^0.8 / 1900
_SCS_LAG_COEF_SI = (3.28084**0.8) / 1900.0


@dataclass(frozen=True, slots=True)
class RationalResult:
    peak_discharge_m3_s: float
    runoff_coefficient_c: float
    intensity_mm_h: float
    area_ha: float
    tc_method: TCMethod
    tc_min: float
    storm_duration_min: float
    max_recommended_area_ha: float
    area_valid: bool
    duration_valid: bool
    is_applicable: bool
    warnings: list[str] = field(default_factory=list)


def compute_time_of_concentration(
    *,
    channel_length_m: float,
    channel_slope_m_m: float,
    method: TCMethod = "kirpich",
    cn: float = 80.0,
) -> float:
    """Calcula el tiempo de concentración t_c en minutos.

    - Kirpich (1940): t_c = 0.0195 * L^0.77 * S^(-0.385)  [min], L en m, S en m/m.
    - SCS Lag (NRCS): t_L = L_ft^0.8 * ((1000/CN) - 9)^0.7 / (1900 * Y^0.5)  [h], L_ft en pies.
                      Con L en metros: t_L = 0.001362 * L^0.8 * ((1000/CN) - 9)^0.7 * Y^(-0.5),
                      ya que 3.28084^0.8 / 1900 = 0.0013617.
                      t_c = (t_L / 0.6) * 60  [min], con Y = pendiente en %.
    """
    if channel_length_m <= 0.0:
        raise ValueError("La longitud del cauce principal debe ser mayor a 0 m.")
    if channel_slope_m_m <= 0.0:
        raise ValueError("La pendiente del cauce principal debe ser mayor a 0 m/m.")

    if method == "kirpich":
        tc_min = 0.0195 * (channel_length_m**0.77) * (channel_slope_m_m**-0.385)
        return round(float(tc_min), 2)

    if method == "scs_lag":
        if not (30.0 <= cn <= 99.0):
            raise ValueError(f"CN fuera de rango [30, 99] para SCS Lag: {cn}")
        slope_pct = channel_slope_m_m * 100.0
        s_factor = max(0.1, (1000.0 / cn) - 9.0)
        # Fórmula SCS Lag (NRCS) convertida a L en m (Y en %) -> horas
        t_lag_hr = _SCS_LAG_COEF_SI * (channel_length_m**0.8) * (s_factor**0.7) * (slope_pct**-0.5)
        tc_min = (t_lag_hr / 0.6) * 60.0
        return round(float(tc_min), 2)

    raise ValueError(f"Método de tiempo de concentración no soportado: '{method}'.")


def compute_rational_method(
    *,
    runoff_coefficient_c: float,
    intensity_mm_h: float,
    area_ha: float,
    storm_duration_min: float,
    channel_length_m: float,
    channel_slope_m_m: float,
    tc_method: TCMethod = "kirpich",
    cn: float = 80.0,
    max_area_ha: float = 80.0,
) -> RationalResult:
    """Ejecuta el Método Racional (Q = C·i·A / 360) con validación de hipótesis y advertencias."""
    if not (0.0 <= runoff_coefficient_c <= 1.0):
        raise ValueError("El coeficiente de escurrimiento C debe estar entre 0 y 1.")
    if intensity_mm_h < 0.0:
        raise ValueError("La intensidad de lluvia (mm/h) no puede ser negativa.")
    if area_ha <= 0.0:
        raise ValueError("El área (ha) debe ser positiva.")
    if storm_duration_min <= 0.0:
        raise ValueError("La duración de la tormenta (min) debe ser positiva.")

    tc_min = compute_time_of_concentration(
        channel_length_m=channel_length_m,
        channel_slope_m_m=channel_slope_m_m,
        method=tc_method,
        cn=cn,
    )

    q_peak = (runoff_coefficient_c * intensity_mm_h * area_ha) / 360.0

    warnings: list[str] = []
    area_valid = area_ha <= max_area_ha
    duration_valid = storm_duration_min >= tc_min

    if not area_valid:
        warnings.append(
            f"Advertencia Método Racional: la superficie ({area_ha:.2f} ha) supera el límite "
            f"recomendado ({max_area_ha:.1f} ha); el caudal pico puede estar sobreestimado."
        )
    if not duration_valid:
        warnings.append(
            f"Advertencia Método Racional: la duración de la lluvia ({storm_duration_min:.1f} min) "
            f"es menor que el tiempo de concentración t_c ({tc_min:.1f} min); la cuenca no alcanza "
            "equilibrio completo."
        )

    return RationalResult(
        peak_discharge_m3_s=round(float(q_peak), 4),
        runoff_coefficient_c=round(float(runoff_coefficient_c), 4),
        intensity_mm_h=round(float(intensity_mm_h), 2),
        area_ha=round(float(area_ha), 4),
        tc_method=tc_method,
        tc_min=tc_min,
        storm_duration_min=round(float(storm_duration_min), 2),
        max_recommended_area_ha=round(float(max_area_ha), 2),
        area_valid=area_valid,
        duration_valid=duration_valid,
        is_applicable=area_valid and duration_valid,
        warnings=warnings,
    )
