"""Enrutamiento espacial sobre D8, hidrograma unitario sintético SCS y tirante en cauce (RF-06c).

Incluye interfaz abstracta `DistributedHydrologyModel` para extender hacia modelos distribuidos
o cinemáticos futuros sin acoplar la API ni el frontend.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from hydrology_engine.flow import CODE_TO_OFFSET
from hydrology_engine.scs_cn import AMCCondition, adjust_cn_amc

DistributionType = Literal["uniform", "alternating_blocks", "scs_type_ii"]

# Curva adimensional acumulada NRCS SCS Tipo II (fracción de tiempo 0..1 -> fracción de P)
_SCS_TYPE_II_T = np.array(
    [0.0, 0.1, 0.2, 0.3, 0.4, 0.45, 0.48, 0.5, 0.52, 0.55, 0.6, 0.7, 0.8, 0.9, 1.0],
    dtype=np.float64,
)
_SCS_TYPE_II_F = np.array(
    [0.0, 0.02, 0.05, 0.09, 0.15, 0.22, 0.36, 0.66, 0.74, 0.80, 0.85, 0.91, 0.95, 0.98, 1.0],
    dtype=np.float64,
)


@dataclass
class HydrographResult:
    model_name: str
    dt_min: float
    times_min: list[float]
    rainfall_inc_mm: list[float]
    effective_rainfall_inc_mm: list[float]
    discharge_m3_s: list[float]
    peak_discharge_m3_s: float
    time_to_peak_min: float
    total_runoff_volume_m3: float


@dataclass
class SpatialRoutingResult:
    cell_runoff_volume_m3: np.ndarray  # float32
    accumulated_volume_m3: np.ndarray  # float32
    accumulated_peak_m3_s: np.ndarray  # float32
    ponding_depth_m: np.ndarray  # float32
    stats: dict[str, Any]


class DistributedHydrologyModel(ABC):
    """Interfaz extensible para modelos hidrológicos distribuidos o temporales."""

    model_name: str = "BaseModel"

    @abstractmethod
    def build_hyetograph(
        self,
        *,
        total_depth_mm: float,
        duration_min: float,
        dt_min: float,
        distribution: DistributionType = "scs_type_ii",
    ) -> tuple[list[float], list[float]]:
        """Genera (tiempos_min, lluvia_incremental_mm) para el evento."""

    @abstractmethod
    def compute_hydrograph(
        self,
        *,
        total_depth_mm: float,
        duration_min: float,
        area_ha: float,
        cn_ii: float,
        tc_min: float,
        amc: AMCCondition = "II",
        lambda_ratio: float = 0.2,
        distribution: DistributionType = "scs_type_ii",
    ) -> HydrographResult:
        """Calcula el hidrograma de escurrimiento directo en la salida."""


class SCSUnitHydrographModel(DistributedHydrologyModel):
    """Implementación base: hietograma sintético + SCS-CN incremental + UH triangular SCS."""

    model_name = "SCS-UH-Triangular-v1"

    def build_hyetograph(
        self,
        *,
        total_depth_mm: float,
        duration_min: float,
        dt_min: float,
        distribution: DistributionType = "scs_type_ii",
    ) -> tuple[list[float], list[float]]:
        n_steps = max(4, int(round(duration_min / dt_min)))
        eff_dt = duration_min / n_steps
        edges = np.linspace(0.0, 1.0, n_steps + 1)

        if distribution == "uniform":
            inc = np.full(n_steps, total_depth_mm / n_steps, dtype=np.float64)
        elif distribution == "scs_type_ii":
            cum = np.interp(edges, _SCS_TYPE_II_T, _SCS_TYPE_II_F) * total_depth_mm
            inc = np.diff(cum)
        elif distribution == "alternating_blocks":
            # Distribución de bloques alternos basada en decaimiento tipo IDF (i ~ t^-0.65)
            ranks = np.arange(1, n_steps + 1, dtype=np.float64)
            cum_idf = np.power(ranks, 0.35)
            cum_idf = cum_idf / cum_idf[-1] * total_depth_mm
            blocks = np.diff(np.concatenate(([0.0], cum_idf)))
            # Colocar bloque mayor al centro y alternar derecha/izquierda
            ordered = np.zeros(n_steps, dtype=np.float64)
            center = n_steps // 2
            ordered[center] = blocks[0]
            left, right = center - 1, center + 1
            for k in range(1, n_steps):
                if k % 2 == 1 and right < n_steps:
                    ordered[right] = blocks[k]
                    right += 1
                elif left >= 0:
                    ordered[left] = blocks[k]
                    left -= 1
                elif right < n_steps:
                    ordered[right] = blocks[k]
                    right += 1
            inc = ordered
        else:
            raise ValueError(f"Distribución temporal no soportada: '{distribution}'.")

        times = [round((i + 1) * eff_dt, 2) for i in range(n_steps)]
        return times, [round(float(v), 4) for v in inc]

    def compute_hydrograph(
        self,
        *,
        total_depth_mm: float,
        duration_min: float,
        area_ha: float,
        cn_ii: float,
        tc_min: float,
        amc: AMCCondition = "II",
        lambda_ratio: float = 0.2,
        distribution: DistributionType = "scs_type_ii",
    ) -> HydrographResult:
        # Elegir paso temporal dt adecuado (~tc/5, acotado entre 2 y 15 min)
        dt_min = max(2.0, min(15.0, round(min(duration_min / 6.0, max(2.0, tc_min / 4.0)), 1)))
        n_rain = max(4, int(round(duration_min / dt_min)))
        dt_min = duration_min / n_rain

        _, rain_inc = self.build_hyetograph(
            total_depth_mm=total_depth_mm,
            duration_min=duration_min,
            dt_min=dt_min,
            distribution=distribution,
        )

        # Escurrimiento incremental SCS-CN sobre lluvia acumulada
        cn_eff = adjust_cn_amc(cn_ii, amc)
        s_mm = (25400.0 / cn_eff) - 254.0
        ia_mm = lambda_ratio * s_mm

        cum_p = 0.0
        prev_q = 0.0
        eff_inc: list[float] = []
        for p_step in rain_inc:
            cum_p += p_step
            if cum_p > ia_mm:
                cum_q = ((cum_p - ia_mm) ** 2) / (cum_p - ia_mm + s_mm)
            else:
                cum_q = 0.0
            eff_inc.append(max(0.0, cum_q - prev_q))
            prev_q = cum_q

        # Hidrograma Unitario Triangular SCS (NRCS)
        # T_p (h) = dt/2 + 0.6 * t_c;  T_b (h) = 2.67 * T_p;  q_p = 0.208 * A_km2 / T_p [m³/s/mm]
        dt_hr = dt_min / 60.0
        tc_hr = max(0.05, tc_min / 60.0)
        tp_hr = (dt_hr / 2.0) + 0.6 * tc_hr
        tb_hr = 2.67 * tp_hr
        area_km2 = area_ha / 100.0
        qp_unit = (0.208 * area_km2) / tp_hr  # m³/s por cada 1 mm de lluvia efectiva

        n_uh = max(3, int(math.ceil(tb_hr / dt_hr)) + 1)
        uh = np.zeros(n_uh, dtype=np.float64)
        for j in range(n_uh):
            t_hr = j * dt_hr
            if t_hr <= tp_hr:
                uh[j] = qp_unit * (t_hr / tp_hr)
            elif t_hr < tb_hr:
                uh[j] = qp_unit * ((tb_hr - t_hr) / (tb_hr - tp_hr))
            else:
                uh[j] = 0.0

        # Normalizar ligeramente el UH para conservar exactamente el volumen total
        uh_vol_per_mm = float(np.sum(uh) * dt_min * 60.0)
        target_vol_per_mm = 10.0 * area_ha  # 1 mm sobre area_ha = 10 * area_ha m³
        if uh_vol_per_mm > 0:
            uh = uh * (target_vol_per_mm / uh_vol_per_mm)

        # Convolución discreta Q[t] = sum_k P_eff[k] * UH[t - k]
        q_conv = np.convolve(np.asarray(eff_inc, dtype=np.float64), uh)
        n_total = len(q_conv)

        times_out = [round(i * dt_min, 2) for i in range(n_total)]
        rain_padded = [round(rain_inc[i], 3) if i < len(rain_inc) else 0.0 for i in range(n_total)]
        eff_padded = [round(eff_inc[i], 3) if i < len(eff_inc) else 0.0 for i in range(n_total)]
        q_out = [round(float(v), 5) for v in q_conv]

        peak_idx = int(np.argmax(q_conv)) if n_total > 0 else 0
        peak_q = float(q_conv[peak_idx]) if n_total > 0 else 0.0
        time_to_peak = float(times_out[peak_idx]) if n_total > 0 else 0.0
        total_vol = float(np.sum(q_conv) * dt_min * 60.0)

        return HydrographResult(
            model_name=self.model_name,
            dt_min=round(dt_min, 2),
            times_min=times_out,
            rainfall_inc_mm=rain_padded,
            effective_rainfall_inc_mm=eff_padded,
            discharge_m3_s=q_out,
            peak_discharge_m3_s=round(peak_q, 4),
            time_to_peak_min=round(time_to_peak, 2),
            total_runoff_volume_m3=round(total_vol, 2),
        )


def route_runoff_spatial(
    *,
    flow_direction: np.ndarray,
    valid_mask: np.ndarray,
    depression_depth_m: np.ndarray,
    runoff_mm: float,
    cell_size_m: float,
    outlet_peak_discharge_m3_s: float,
) -> SpatialRoutingResult:
    """Distribuye Q (mm) por celda y lo acumula en la red D8 para mapas de volumen/caudal."""
    rows, cols = flow_direction.shape
    cell_area_m2 = cell_size_m * cell_size_m
    cell_vol = (runoff_mm / 1000.0) * cell_area_m2

    cell_runoff_vol = np.where(valid_mask, cell_vol, np.nan).astype(np.float32)
    acc_vol = np.where(valid_mask, cell_vol, 0.0).astype(np.float64)

    # Acumulación ponderada por volumen con ordenamiento topológico (Kahn)
    in_deg = np.zeros((rows, cols), dtype=np.int32)
    for r in range(rows):
        for c in range(cols):
            if not valid_mask[r, c]:
                continue
            code = int(flow_direction[r, c])
            if code == 0:
                continue
            dr, dc, _ = CODE_TO_OFFSET[code]
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and valid_mask[nr, nc]:
                in_deg[nr, nc] += 1

    q: deque[tuple[int, int]] = deque()
    for r in range(rows):
        for c in range(cols):
            if valid_mask[r, c] and in_deg[r, c] == 0:
                q.append((r, c))

    while q:
        r, c = q.popleft()
        code = int(flow_direction[r, c])
        if code == 0:
            continue
        dr, dc, _ = CODE_TO_OFFSET[code]
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and valid_mask[nr, nc]:
            acc_vol[nr, nc] += acc_vol[r, c]
            in_deg[nr, nc] -= 1
            if in_deg[nr, nc] == 0:
                q.append((nr, nc))

    max_vol = float(np.max(acc_vol)) if np.any(valid_mask) else 0.0
    if max_vol > 0.0 and outlet_peak_discharge_m3_s > 0.0:
        acc_peak = (acc_vol / max_vol) * outlet_peak_discharge_m3_s
    else:
        acc_peak = np.zeros_like(acc_vol)

    # Estimación de encharcamiento en depresiones: limitada por la profundidad de depresión
    # y el volumen de agua que llega a la celda
    arriving_depth_m = np.where(valid_mask, acc_vol / max(cell_area_m2, 1e-6), 0.0)
    dep_clean = np.where(np.isfinite(depression_depth_m), np.maximum(0.0, depression_depth_m), 0.0)
    ponding_m = np.where(valid_mask, np.minimum(dep_clean, arriving_depth_m), np.nan)

    ponding_cells = np.isfinite(ponding_m) & (ponding_m > 0.02)
    ponding_area_ha = (int(np.sum(ponding_cells)) * cell_area_m2) / 10_000.0
    ponding_vol_m3 = float(np.nansum(np.where(ponding_cells, ponding_m, 0.0)) * cell_area_m2)

    acc_vol_out = np.where(valid_mask, acc_vol, np.nan).astype(np.float32)
    acc_peak_out = np.where(valid_mask, acc_peak, np.nan).astype(np.float32)

    return SpatialRoutingResult(
        cell_runoff_volume_m3=cell_runoff_vol,
        accumulated_volume_m3=acc_vol_out,
        accumulated_peak_m3_s=acc_peak_out,
        ponding_depth_m=ponding_m.astype(np.float32),
        stats={
            "max_accumulated_volume_m3": round(max_vol, 2),
            "max_accumulated_peak_m3_s": round(
                float(np.nanmax(acc_peak_out)) if max_vol > 0 else 0.0, 4
            ),
            "ponding_area_ha": round(ponding_area_ha, 4),
            "ponding_volume_m3": round(ponding_vol_m3, 2),
            "ponding_max_depth_m": round(
                float(np.nanmax(ponding_m)) if np.any(ponding_cells) else 0.0, 3
            ),
        },
    )


def estimate_channel_water_depth_manning(
    *,
    distances_m: list[float],
    elevations_m: list[float],
    discharge_m3_s: float,
    slope_m_m: float,
    manning_n: float = 0.035,
) -> dict[str, Any]:
    """Estima el tirante de agua en sección transversal mediante Manning (bisección)."""
    if len(distances_m) < 3 or len(elevations_m) != len(distances_m) or discharge_m3_s <= 0.0:
        z_min = min(elevations_m) if elevations_m else 0.0
        return {
            "water_depth_m": 0.0,
            "water_level_m": round(z_min, 3),
            "wetted_area_m2": 0.0,
            "velocity_m_s": 0.0,
            "manning_n": manning_n,
        }

    xs = np.asarray(distances_m, dtype=np.float64)
    zs = np.asarray(elevations_m, dtype=np.float64)
    z_min = float(np.min(zs))
    s_eff = max(1e-4, float(slope_m_m))

    def _q_at_depth(depth: float) -> tuple[float, float]:
        wl = z_min + depth
        area = 0.0
        wp = 0.0
        for i in range(len(xs) - 1):
            dx = abs(xs[i + 1] - xs[i])
            if dx <= 0:
                continue
            d1 = max(0.0, wl - zs[i])
            d2 = max(0.0, wl - zs[i + 1])
            if d1 > 0.0 and d2 > 0.0:
                area += 0.5 * (d1 + d2) * dx
                wp += math.hypot(dx, zs[i + 1] - zs[i])
            elif d1 > 0.0 or d2 > 0.0:
                d_wet = max(d1, d2)
                dz_seg = abs(zs[i + 1] - zs[i])
                frac = min(1.0, d_wet / dz_seg) if dz_seg > 1e-9 else 1.0
                dx_wet = dx * frac
                area += 0.5 * d_wet * dx_wet
                wp += math.hypot(dx_wet, d_wet)
        if area <= 0.0 or wp <= 0.0:
            return 0.0, 0.0
        rh = area / wp
        q_val = (1.0 / manning_n) * area * (rh ** (2.0 / 3.0)) * math.sqrt(s_eff)
        return q_val, area

    lo, hi = 0.005, 4.0
    for _ in range(32):
        mid = 0.5 * (lo + hi)
        q_mid, _ = _q_at_depth(mid)
        if q_mid < discharge_m3_s:
            lo = mid
        else:
            hi = mid

    depth_est = 0.5 * (lo + hi)
    _, area_est = _q_at_depth(depth_est)
    vel = (discharge_m3_s / area_est) if area_est > 1e-6 else 0.0

    return {
        "water_depth_m": round(depth_est, 3),
        "water_level_m": round(z_min + depth_est, 3),
        "wetted_area_m2": round(area_est, 3),
        "velocity_m_s": round(vel, 3),
        "manning_n": manning_n,
    }
