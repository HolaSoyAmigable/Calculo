import { useCallback, useEffect, useMemo, useState } from "react";
import { BarChart3, Download, FileSpreadsheet, FileText, Layers, Sparkles } from "lucide-react";
import { api } from "../../api/client";
import type {
  CompareScenariosOut,
  DEMInfo,
  Parcel,
  ReportFormat,
  ReportOut,
  ReportType,
  SimulationOut,
} from "../../types/api";
import { EChartBox } from "../charts/EChartBox";
import { OriginBadge } from "../common/OriginBadge";

interface CompareReportsViewProps {
  parcel: Parcel | null;
  dem: DEMInfo | null;
  simulations: SimulationOut[];
  canSimulate: boolean;
  onSimulationsChanged: () => void;
}

const LINE_COLORS = ["#0284c7", "#0f766e", "#f97316", "#c026d3", "#eab308", "#6366f1"];

export function CompareReportsView({
  parcel,
  dem,
  simulations,
  canSimulate,
  onSimulationsChanged,
}: CompareReportsViewProps) {
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<CompareScenariosOut | null>(null);
  const [reports, setReports] = useState<ReportOut[]>([]);
  const [reportSimId, setReportSimId] = useState<string>("");
  const [reportType, setReportType] = useState<ReportType>("completo");
  const [busyBatch, setBusyBatch] = useState(false);
  const [busyExport, setBusyExport] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReports = useCallback(async (parcelId: string) => {
    try {
      const list = await api.listReports(parcelId);
      setReports(list);
    } catch {
      setReports([]);
    }
  }, []);

  useEffect(() => {
    if (!parcel) {
      setReports([]);
      setComparison(null);
      return;
    }
    void loadReports(parcel.id);
  }, [parcel, loadReports]);

  // Auto-seleccionar las últimas 3 simulaciones para comparación inmediata
  useEffect(() => {
    if (simulations.length === 0) {
      setSelectedIds([]);
      setComparison(null);
      setReportSimId("");
      return;
    }
    setReportSimId((prev) => (prev && simulations.some((s) => s.id === prev) ? prev : simulations[0].id));
    setSelectedIds((prev) => {
      const validPrev = prev.filter((id) => simulations.some((s) => s.id === id));
      if (validPrev.length >= 2) return validPrev;
      return simulations.slice(0, Math.min(3, simulations.length)).map((s) => s.id);
    });
  }, [simulations]);

  // Ejecutar comparación cuando hay >= 2 seleccionadas
  useEffect(() => {
    if (selectedIds.length < 2) {
      setComparison(null);
      return;
    }
    let cancelled = false;
    void api
      .compareSimulations(selectedIds)
      .then((res) => {
        if (!cancelled) setComparison(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Error al comparar.");
      });
    return () => {
      cancelled = true;
    };
  }, [selectedIds]);

  const toggleSim = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(0, 6),
    );
  };

  const handleRunStandard3 = async () => {
    if (!parcel || !dem) {
      setError("Necesitas una parcela con un DEM activo en el Espacio de análisis.");
      return;
    }
    setBusyBatch(true);
    setError(null);
    try {
      const created = await api.runStandardScenarios({
        parcel_id: parcel.id,
        dem_id: dem.id,
        agricultural_period: "PV-2026",
      });
      onSimulationsChanged();
      setSelectedIds(created.map((s) => s.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudieron ejecutar los escenarios.");
    } finally {
      setBusyBatch(false);
    }
  };

  const handleExportReport = async (format: ReportFormat) => {
    if (!parcel) return;
    setBusyExport(true);
    setError(null);
    try {
      const rep = await api.exportReport({
        parcel_id: parcel.id,
        simulation_id: reportSimId || null,
        report_type: reportType,
        file_format: format,
      });
      await api.downloadReportFile(rep.id, rep.file_name);
      await loadReports(parcel.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo generar el reporte.");
    } finally {
      setBusyExport(false);
    }
  };

  const precipVsRunoffOption = useMemo(() => {
    if (!comparison) return {};
    const labels = comparison.items.map((i) => `#${i.validation_number} (${i.precipitation_mm} mm)`);
    return {
      tooltip: { trigger: "axis" },
      legend: { bottom: 0, textStyle: { fontSize: 11 } },
      grid: { left: 48, right: 20, top: 20, bottom: 42 },
      xAxis: { type: "category", data: labels },
      yAxis: { type: "value", name: "Lámina (mm)" },
      series: [
        {
          name: "Precipitación P (mm)",
          type: "bar",
          data: comparison.items.map((i) => i.precipitation_mm),
          itemStyle: { color: "#0284c7" },
        },
        {
          name: "Infiltración + Ia (mm)",
          type: "bar",
          data: comparison.items.map((i) => i.infiltration_mm),
          itemStyle: { color: "#64748b" },
        },
        {
          name: "Escurrimiento Q (mm)",
          type: "bar",
          data: comparison.items.map((i) => i.runoff_mm),
          itemStyle: { color: "#0f766e" },
        },
      ],
    };
  }, [comparison]);

  const hydrographsOption = useMemo(() => {
    if (!comparison) return {};
    return {
      tooltip: { trigger: "axis" },
      legend: { bottom: 0, textStyle: { fontSize: 11 } },
      grid: { left: 54, right: 20, top: 20, bottom: 42 },
      xAxis: { type: "value", name: "min", min: 0 },
      yAxis: { type: "value", name: "Q (m³/s)", min: 0 },
      series: comparison.items.map((item, idx) => {
        const times = item.hydrograph.times_min ?? [];
        const qs = item.hydrograph.discharge_m3_s ?? [];
        return {
          name: `Val #${item.validation_number} · ${item.precipitation_mm} mm`,
          type: "line",
          smooth: true,
          symbol: "none",
          lineStyle: { width: 2.5, color: LINE_COLORS[idx % LINE_COLORS.length] },
          data: times.map((t, i) => [t, qs[i] ?? 0]),
        };
      }),
    };
  }, [comparison]);

  if (!parcel) {
    return (
      <div className="flex h-full items-center justify-center p-8 text-sm text-slate-500">
        Selecciona una parcela en el Espacio de análisis para comparar escenarios y exportar
        reportes.
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-7xl space-y-6">
        {/* Cabecera */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <BarChart3 className="h-6 w-6 text-brand-600" />
              <h1 className="text-xl font-bold">Comparación de Escenarios y Reportes Técnicos</h1>
              <OriginBadge origin="estimated" />
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              Parcela activa: <strong>{parcel.name}</strong> ({parcel.area_ha.toFixed(2)} ha)
            </p>
          </div>

          {canSimulate && (
            <button
              type="button"
              disabled={busyBatch || !dem}
              onClick={() => void handleRunStandard3()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-brand-700 disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" />
              {busyBatch ? "Ejecutando 3 escenarios..." : "Generar Baja / Media / Alta (3 esc.)"}
            </button>
          )}
        </div>

        {error && (
          <div className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
            {error}
          </div>
        )}

        {/* Selector de simulaciones a comparar */}
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
              <Layers className="h-4 w-4 text-brand-600" />
              Selecciona al menos 2 simulaciones a comparar ({selectedIds.length} seleccionadas)
            </h2>
          </div>

          {simulations.length === 0 ? (
            <p className="text-xs text-slate-500">
              No hay simulaciones en esta parcela. Usa el botón{" "}
              <strong>Generar Baja / Media / Alta</strong> o ejecuta simulaciones en el Espacio de
              análisis.
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {simulations.map((s) => {
                const checked = selectedIds.includes(s.id);
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => toggleSim(s.id)}
                    className={`rounded-lg border px-3 py-1.5 text-left text-xs transition ${
                      checked
                        ? "border-brand-600 bg-brand-50 font-semibold text-brand-800 dark:border-teal-400 dark:bg-brand-900/40 dark:text-teal-200"
                        : "border-slate-200 bg-slate-50 text-slate-600 hover:border-slate-300 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300"
                    }`}
                  >
                    Val #{s.validation_number} · {s.name} (
                    {s.summary_metrics.scs_cn.precipitation_mm} mm)
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Gráficas y tabla comparativa (RF-09) */}
        {comparison && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                  Precipitación vs. Infiltración vs. Escurrimiento (mm)
                </h3>
                <EChartBox option={precipVsRunoffOption} className="h-64 w-full" />
              </div>

              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                  Hidrogramas comparados (Q en m³/s)
                </h3>
                <EChartBox option={hydrographsOption} className="h-64 w-full" />
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                  Tabla comparativa de escenarios (RF-09)
                </h3>
                <span className="text-[11px] font-semibold text-brand-700 dark:text-teal-400">
                  {comparison.engine_version}
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">Escenario</th>
                      <th className="py-2 pr-3">Periodo</th>
                      <th className="py-2 pr-3 text-right">P (mm)</th>
                      <th className="py-2 pr-3 text-right">Q (mm)</th>
                      <th className="py-2 pr-3 text-right">Vol. (m³)</th>
                      <th className="py-2 pr-3 text-right">Δ Vol.</th>
                      <th className="py-2 pr-3 text-right">Qp (m³/s)</th>
                      <th className="py-2 pr-3 text-right">Inund. Alta+ (%)</th>
                      <th className="py-2 text-right">Tirante (m)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono text-[11px] dark:divide-slate-800">
                    {comparison.items.map((it) => (
                      <tr key={it.simulation_id}>
                        <td className="py-2 pr-3 font-sans font-semibold">
                          #{it.validation_number} {it.name}
                        </td>
                        <td className="py-2 pr-3">{it.agricultural_period ?? "—"}</td>
                        <td className="py-2 pr-3 text-right">{it.precipitation_mm.toFixed(1)}</td>
                        <td className="py-2 pr-3 text-right font-bold text-brand-700 dark:text-teal-400">
                          {it.runoff_mm.toFixed(2)}
                        </td>
                        <td className="py-2 pr-3 text-right">{it.runoff_volume_m3.toFixed(1)}</td>
                        <td className="py-2 pr-3 text-right">
                          {it.simulation_id === comparison.baseline_simulation_id
                            ? "Base"
                            : `${it.delta_runoff_vol_pct >= 0 ? "+" : ""}${it.delta_runoff_vol_pct.toFixed(1)}%`}
                        </td>
                        <td className="py-2 pr-3 text-right">{it.peak_discharge_m3_s.toFixed(3)}</td>
                        <td className="py-2 pr-3 text-right">
                          {it.flood_high_risk_ha.toFixed(2)} ha ({it.flood_high_risk_pct.toFixed(1)}
                          %)
                        </td>
                        <td className="py-2 text-right">{it.water_depth_m.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-3 text-[10px] text-slate-500">{comparison.uncertainty_note}</p>
            </div>
          </div>
        )}

        {/* Generación y descarga de Reportes Técnicos PDF y Excel (RF-10) */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_1.4fr]">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">Exportar Reporte Técnico (RF-10)</h2>
            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                  Simulación base a incluir
                </label>
                <select
                  value={reportSimId}
                  onChange={(e) => setReportSimId(e.target.value)}
                  className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="">Solo datos base de parcela/DEM/lluvia</option>
                  {simulations.map((s) => (
                    <option key={s.id} value={s.id}>
                      Validación #{s.validation_number} · {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                  Alcance del reporte
                </label>
                <select
                  value={reportType}
                  onChange={(e) => setReportType(e.target.value as ReportType)}
                  className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="completo">Reporte técnico completo (mapas, gráficas y tablas)</option>
                  <option value="topografia">Topografía, pendientes y elevaciones</option>
                  <option value="precipitacion">Precipitación pluvial</option>
                  <option value="hidrologia">Dirección y acumulación de flujo</option>
                  <option value="escurrimiento">Volumen de escurrimiento (SCS-CN / Racional)</option>
                  <option value="riesgo">Zonas susceptibles a inundación y erosión</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2 pt-1">
                <button
                  type="button"
                  disabled={busyExport}
                  onClick={() => void handleExportReport("pdf")}
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-rose-700 py-2 text-xs font-semibold text-white hover:bg-rose-800 disabled:opacity-50"
                >
                  <FileText className="h-4 w-4" />
                  {busyExport ? "Generando..." : "Exportar PDF"}
                </button>
                <button
                  type="button"
                  disabled={busyExport}
                  onClick={() => void handleExportReport("xlsx")}
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-700 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                >
                  <FileSpreadsheet className="h-4 w-4" />
                  {busyExport ? "Generando..." : "Exportar Excel"}
                </button>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">Historial de reportes ({reports.length})</h2>
            {reports.length === 0 ? (
              <p className="text-xs text-slate-500">Aún no se han exportado reportes para esta parcela.</p>
            ) : (
              <div className="max-h-56 space-y-2 overflow-y-auto text-xs">
                {reports.map((rep) => (
                  <div
                    key={rep.id}
                    className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 dark:border-slate-800 dark:bg-slate-950"
                  >
                    <div>
                      <div className="font-semibold">
                        {rep.file_name}
                      </div>
                      <div className="text-[10px] text-slate-500">
                        {rep.report_type.toUpperCase()} · {rep.file_format.toUpperCase()} ·{" "}
                        {rep.engine_version} · {new Date(rep.created_at).toLocaleString("es-MX")}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        void api.downloadReportFile(rep.id, rep.file_name).catch((err) => {
                          setError(
                            err instanceof Error ? err.message : "No se pudo descargar el reporte.",
                          );
                        })
                      }
                      className="inline-flex items-center gap-1 rounded border border-slate-300 px-2.5 py-1 text-[11px] font-semibold hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Descargar
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
