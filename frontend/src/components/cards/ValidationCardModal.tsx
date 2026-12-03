import { useMemo } from "react";
import { AlertTriangle, X } from "lucide-react";
import type { SimulationOut } from "../../types/api";
import { EChartBox } from "../charts/EChartBox";
import { OriginBadge } from "../common/OriginBadge";

interface ValidationCardModalProps {
  simulation: SimulationOut;
  parcelName: string;
  onClose: () => void;
}

export function ValidationCardModal({
  simulation,
  parcelName,
  onClose,
}: ValidationCardModalProps) {
  const { summary_metrics: m, cross_section_json: cs, hydrograph_json: hg } = simulation;

  const crossSectionOption = useMemo(() => {
    const dists = cs.distances_m ?? [];
    const elevs = cs.elevations_m ?? [];
    const wl = cs.water_level_m ?? 0;
    const minElev = elevs.length ? Math.min(...elevs) : 0;
    const maxElev = elevs.length ? Math.max(...elevs, wl + 0.3) : 10;

    // Serie de nivel de agua solo donde wl > terreno
    const waterSeries = elevs.map((z) => (wl > z ? Number(wl.toFixed(3)) : null));

    return {
      tooltip: { trigger: "axis" },
      legend: { data: ["Nivel de agua (tirante)", "Perfil del terreno"], bottom: 0, textStyle: { fontSize: 11 } },
      grid: { left: 52, right: 20, top: 24, bottom: 42 },
      xAxis: {
        type: "category",
        name: "Distancia (m)",
        nameLocation: "middle",
        nameGap: 22,
        data: dists.map((d) => `${d.toFixed(0)}`),
      },
      yAxis: {
        type: "value",
        name: "m.s.n.m.",
        min: Number((minElev - 0.5).toFixed(1)),
        max: Number((maxElev + 0.5).toFixed(1)),
      },
      series: [
        {
          name: "Nivel de agua (tirante)",
          type: "line",
          data: waterSeries,
          symbol: "none",
          lineStyle: { color: "#0284c7", width: 2, type: "dashed" },
          areaStyle: { color: "rgba(14, 165, 233, 0.42)", origin: "start" },
          z: 1,
        },
        {
          name: "Perfil del terreno",
          type: "line",
          data: elevs,
          smooth: 0.15,
          symbol: "circle",
          symbolSize: 4,
          lineStyle: { color: "#78350f", width: 2.5 },
          itemStyle: { color: "#78350f" },
          areaStyle: { color: "rgba(180, 130, 80, 0.72)", origin: "start" },
          z: 2,
        },
      ],
    };
  }, [cs]);

  const hydrographOption = useMemo(() => {
    const times = hg.times_min ?? [];
    const rain = hg.rainfall_inc_mm ?? [];
    const q = hg.discharge_m3_s ?? [];

    return {
      tooltip: { trigger: "axis" },
      legend: { data: ["Precipitación (mm)", "Caudal Q (m³/s)"], bottom: 0, textStyle: { fontSize: 11 } },
      grid: { left: 54, right: 54, top: 28, bottom: 42 },
      xAxis: {
        type: "category",
        name: "Tiempo (min)",
        nameLocation: "middle",
        nameGap: 22,
        data: times.map((t) => t.toFixed(0)),
      },
      yAxis: [
        {
          type: "value",
          name: "Caudal (m³/s)",
          min: 0,
        },
        {
          type: "value",
          name: "Lluvia (mm)",
          inverse: true,
          min: 0,
          max: Math.max(5, Math.ceil(Math.max(...rain, 1) * 2.4)),
        },
      ],
      series: [
        {
          name: "Precipitación (mm)",
          type: "bar",
          yAxisIndex: 1,
          data: rain,
          itemStyle: { color: "rgba(14, 165, 233, 0.65)" },
          barMaxWidth: 16,
        },
        {
          name: "Caudal Q (m³/s)",
          type: "line",
          yAxisIndex: 0,
          smooth: true,
          data: q,
          lineStyle: { color: "#0f766e", width: 2.5 },
          areaStyle: { color: "rgba(15, 118, 110, 0.22)" },
        },
      ],
    };
  }, [hg]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-sm">
      <div className="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-slate-700 dark:bg-slate-900">
        {/* Encabezado Tarjeta Validación #N */}
        <div className="flex items-start justify-between border-b border-slate-200 bg-slate-50 px-5 py-3.5 dark:border-slate-800 dark:bg-slate-950">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-extrabold tracking-tight text-slate-900 dark:text-slate-100">
                Validación #{simulation.validation_number}
              </h2>
              <OriginBadge origin={simulation.data_origin} />
              <span className="rounded bg-slate-200 px-2 py-0.5 text-[10px] font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                AMC {simulation.amc_condition} · λ={simulation.lambda_ratio}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
              {parcelName} — {simulation.name}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Cuerpo */}
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {simulation.warnings_json.length > 0 && (
            <div className="space-y-1 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              {simulation.warnings_json.map((w, idx) => (
                <div key={idx} className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                  <span>{w}</span>
                </div>
              ))}
            </div>
          )}

          {/* Fila superior: Sección transversal del cauce + Métricas clave */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.25fr_1fr]">
            <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-950">
              <div className="mb-1 flex items-center justify-between">
                <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                  Sección transversal del cauce (tirante estimado)
                </h3>
                <span className="font-mono text-[11px] font-semibold text-sky-600 dark:text-sky-400">
                  h = {cs.water_depth_m.toFixed(2)} m · v = {cs.velocity_m_s.toFixed(2)} m/s
                </span>
              </div>
              <EChartBox option={crossSectionOption} className="h-60 w-full" />
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                <div className="text-[11px] text-slate-500">Escurrimiento directo (SCS-CN)</div>
                <div className="text-xl font-extrabold text-brand-700 dark:text-teal-400">
                  {m.scs_cn.runoff_mm.toFixed(2)} mm
                </div>
                <div className="text-[11px] font-medium text-slate-600 dark:text-slate-300">
                  {m.scs_cn.runoff_volume_m3.toLocaleString("es-MX", { maximumFractionDigits: 1 })} m³
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                <div className="text-[11px] text-slate-500">Caudal pico (Hidrograma SCS)</div>
                <div className="text-xl font-extrabold text-sky-700 dark:text-sky-400">
                  {m.hydrograph_peak_m3_s.toFixed(3)} m³/s
                </div>
                <div className="text-[11px] text-slate-500">
                  Tiempo al pico: {m.hydrograph_time_to_peak_min.toFixed(1)} min
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                <div className="text-[11px] text-slate-500">Infiltración + Ia (P − Q)</div>
                <div className="text-base font-bold text-slate-800 dark:text-slate-100">
                  {m.scs_cn.total_infiltration_and_abstractions_mm.toFixed(2)} mm
                </div>
                <div className="text-[10px] text-slate-500">
                  Ia={m.scs_cn.effective_initial_abstraction_mm.toFixed(1)} · Fa=
                  {m.scs_cn.continuing_infiltration_mm.toFixed(1)} mm
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                <div className="text-[11px] text-slate-500">Método Racional (Q = CiA/360)</div>
                <div className="text-base font-bold text-slate-800 dark:text-slate-100">
                  {m.rational.peak_discharge_m3_s.toFixed(3)} m³/s
                </div>
                <div className="text-[10px] text-slate-500">
                  t_c = {m.rational.tc_min.toFixed(1)} min ({m.rational.tc_method}) · C=
                  {m.rational.runoff_coefficient_c.toFixed(2)}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                <div className="text-[11px] text-slate-500">Número de Curva / Precip.</div>
                <div className="text-base font-bold text-slate-800 dark:text-slate-100">
                  CN {m.scs_cn.cn_adjusted.toFixed(1)} · P={m.scs_cn.precipitation_mm.toFixed(1)} mm
                </div>
                <div className="text-[10px] text-slate-500">
                  Retención S = {m.scs_cn.retention_s_mm.toFixed(1)} mm · HSG {m.dominant_hsg}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950">
                <div className="text-[11px] text-slate-500">Encharcamiento estimado</div>
                <div className="text-base font-bold text-blue-700 dark:text-blue-400">
                  {m.routing.ponding_area_ha.toFixed(3)} ha
                </div>
                <div className="text-[10px] text-slate-500">
                  Vol: {m.routing.ponding_volume_m3.toFixed(1)} m³ · Máx{" "}
                  {m.routing.ponding_max_depth_m.toFixed(2)} m
                </div>
              </div>
            </div>
          </div>

          {/* Fila inferior: Hietograma + Hidrograma SCS */}
          <div className="rounded-xl border border-slate-200 bg-white p-3.5 dark:border-slate-800 dark:bg-slate-950">
            <div className="mb-1 flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                Hietograma e Hidrograma de escurrimiento ({hg.model_name})
              </h3>
              <span className="text-[11px] text-slate-500">
                Δt = {hg.dt_min} min · Vol. integrado = {hg.total_runoff_volume_m3.toFixed(1)} m³
              </span>
            </div>
            <EChartBox option={hydrographOption} className="h-60 w-full" />
          </div>
        </div>

        {/* Pie obligatorio con versión del motor e incertidumbre */}
        <div className="flex flex-col gap-1 border-t border-slate-200 bg-slate-50 px-5 py-3 text-[11px] text-slate-600 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
          <span className="max-w-3xl">{simulation.uncertainty_note}</span>
          <span className="shrink-0 font-bold text-brand-700 dark:text-teal-400">
            {simulation.engine_version}
          </span>
        </div>
      </div>
    </div>
  );
}
