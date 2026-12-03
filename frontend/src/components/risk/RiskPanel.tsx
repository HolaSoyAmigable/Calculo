import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Download, Flame, ShieldAlert } from "lucide-react";
import { api } from "../../api/client";
import type {
  RiskPalette,
  RiskSummary,
  SimOverlayLayer,
  SimulationOut,
} from "../../types/api";
import { OriginBadge } from "../common/OriginBadge";

interface RiskPanelProps {
  simulation: SimulationOut | null;
  risk: RiskSummary | null;
  simOverlayLayer: SimOverlayLayer;
  canEvaluate: boolean;
  onChangeSimOverlay: (layer: SimOverlayLayer) => void;
  onRiskUpdated: (risk: RiskSummary) => void;
}

export function RiskPanel({
  simulation,
  risk,
  simOverlayLayer,
  canEvaluate,
  onChangeSimOverlay,
  onRiskUpdated,
}: RiskPanelProps) {
  const [riskTab, setRiskTab] = useState<"flood" | "erosion">("flood");
  const [palette, setPalette] = useState<RiskPalette>("accessible");
  const [t1, setT1] = useState("0.20");
  const [t2, setT2] = useState("0.40");
  const [t3, setT3] = useState("0.60");
  const [t4, setT4] = useState("0.80");
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!risk) return;
    setPalette(risk.palette);
    const th = riskTab === "flood" ? risk.flood.thresholds : risk.erosion.thresholds;
    if (th && th.length === 4) {
      setT1(th[0].toFixed(2));
      setT2(th[1].toFixed(2));
      setT3(th[2].toFixed(2));
      setT4(th[3].toFixed(2));
    }
    setError(null);
  }, [risk, riskTab]);

  if (!simulation) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-6 text-center text-xs text-slate-500">
        <ShieldAlert className="mb-2 h-8 w-8 opacity-40" />
        Ejecuta o selecciona primero una simulación en la pestaña <strong>Simular</strong> para
        evaluar zonas susceptibles a inundación y erosión.
      </div>
    );
  }

  const handleRecalculate = async (e: FormEvent) => {
    e.preventDefault();
    const thresholds = [Number(t1), Number(t2), Number(t3), Number(t4)];
    if (
      thresholds.some((v) => !Number.isFinite(v) || v <= 0 || v >= 1) ||
      !(thresholds[0] < thresholds[1] && thresholds[1] < thresholds[2] && thresholds[2] < thresholds[3])
    ) {
      setError("Los umbrales deben ser estrictamente crecientes entre 0 y 1 (0 < t1 < t2 < t3 < t4 < 1).");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await api.evaluateSimulationRisk(simulation.id, {
        flood_thresholds: thresholds,
        erosion_thresholds: thresholds,
        palette,
      });
      onRiskUpdated(updated);
      onChangeSimOverlay(riskTab === "flood" ? "flood_risk" : "erosion_index");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al recalcular riesgo.");
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async (format: "png" | "pdf") => {
    setExporting(true);
    setError(null);
    try {
      const layer =
        simOverlayLayer !== "none"
          ? simOverlayLayer
          : riskTab === "flood"
            ? "flood_risk"
            : "erosion_index";
      await api.downloadExportMap(simulation.id, layer, format, risk?.palette ?? palette);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al exportar mapa.");
    } finally {
      setExporting(false);
    }
  };

  const activeStats = risk ? (riskTab === "flood" ? risk.flood : risk.erosion) : null;
  const colors = risk?.palette_hex ?? ["#2563eb", "#06b6d4", "#facc15", "#f97316", "#c026d3"];

  return (
    <div className="flex h-full flex-col gap-3.5 overflow-y-auto p-4 text-xs">
      {/* Encabezado y selector Inundación vs Erosión */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-2 flex items-center justify-between">
          <div>
            <div className="font-bold">Validación #{simulation.validation_number}</div>
            <div className="text-[10px] text-slate-500">{simulation.name}</div>
          </div>
          <OriginBadge origin="estimated" />
        </div>

        <div className="grid grid-cols-2 gap-1.5">
          <button
            type="button"
            onClick={() => {
              setRiskTab("flood");
              onChangeSimOverlay("flood_risk");
            }}
            className={`rounded-md py-1.5 text-xs font-semibold transition ${
              riskTab === "flood"
                ? "bg-brand-600 text-white shadow-sm"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            Inundación (5 clases)
          </button>
          <button
            type="button"
            onClick={() => {
              setRiskTab("erosion");
              onChangeSimOverlay("erosion_index");
            }}
            className={`rounded-md py-1.5 text-xs font-semibold transition ${
              riskTab === "erosion"
                ? "bg-brand-600 text-white shadow-sm"
                : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            Erosión (índice LS)
          </button>
        </div>

        {/* Exportación cartográfica PNG / PDF (RF-07) */}
        <div className="mt-2.5 grid grid-cols-2 gap-1.5">
          <button
            type="button"
            disabled={exporting}
            onClick={() => void handleExport("png")}
            className="inline-flex items-center justify-center gap-1 rounded border border-slate-300 bg-slate-50 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
          >
            <Download className="h-3.5 w-3.5" />
            Mapa PNG
          </button>
          <button
            type="button"
            disabled={exporting}
            onClick={() => void handleExport("pdf")}
            className="inline-flex items-center justify-center gap-1 rounded border border-slate-300 bg-slate-50 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
          >
            <Download className="h-3.5 w-3.5" />
            Mapa PDF
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
          {error}
        </div>
      )}

      {/* Estadísticas de superficie por nivel (ha y %) */}
      {activeStats && (
        <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
              Superficie por nivel ({activeStats.total_area_ha.toFixed(2)} ha)
            </h3>
            <span className="font-mono text-[10px] font-bold text-orange-600 dark:text-orange-400">
              Alta+Muy alta: {activeStats.high_risk_pct.toFixed(1)}%
            </span>
          </div>

          <div className="space-y-2">
            {activeStats.class_stats.map((cls, idx) => (
              <div key={cls.key} className="space-y-0.5">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="flex items-center gap-1.5 font-medium">
                    <span
                      className="inline-block h-2.5 w-2.5 rounded-sm border border-slate-400/50"
                      style={{ backgroundColor: colors[idx] }}
                    />
                    {cls.label}
                  </span>
                  <span className="font-mono text-[10px]">
                    {cls.area_ha.toFixed(2)} ha ({cls.percentage.toFixed(1)}%)
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${Math.max(1, cls.percentage)}%`,
                      backgroundColor: colors[idx],
                    }}
                  />
                </div>
              </div>
            ))}
          </div>

          {/* Alertas de zonas de atención */}
          <div className="mt-3 space-y-1.5 border-t border-slate-200 pt-2.5 dark:border-slate-800">
            {activeStats.attention_alerts.map((al, i) => (
              <div
                key={i}
                className="flex items-start gap-1.5 rounded bg-amber-50 p-2 text-[10px] text-amber-950 dark:bg-amber-950/40 dark:text-amber-200"
              >
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                <span>{al}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Afectación a parcelas vecinas (RF-08) */}
      {risk && (
        <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-2 flex items-center gap-1.5 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            <Flame className="h-3.5 w-3.5 text-orange-500" />
            Parcelas vecinas afectadas ({risk.neighbor_impacts.length})
          </h3>
          {risk.neighbor_impacts.length === 0 ? (
            <p className="text-[11px] text-slate-500">
              No se detectan parcelas vecinas registradas en la trayectoria inmediata de salida.
            </p>
          ) : (
            <div className="space-y-2">
              {risk.neighbor_impacts.map((imp) => (
                <div
                  key={imp.neighbor_parcel_id}
                  className="rounded border border-orange-200 bg-orange-50 p-2 text-[11px] text-orange-950 dark:border-orange-900/60 dark:bg-orange-950/40 dark:text-orange-200"
                >
                  <div className="font-bold">{imp.neighbor_parcel_name}</div>
                  <div className="mt-0.5 font-mono text-[10px]">
                    Distancia: {imp.distance_m} m · Vol. est.: {imp.estimated_inflow_volume_m3} m³ ·
                    Qp ≈ {imp.estimated_inflow_peak_m3_s} m³/s
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Configuración de umbrales y paleta (Admin / Analista) */}
      {canEvaluate && (
        <form
          onSubmit={handleRecalculate}
          className="space-y-2 rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h3 className="font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            Configurar niveles y escala de color
          </h3>
          <div>
            <label className="mb-0.5 block text-[10px] text-slate-500">
              Paleta (daltonismo-safe)
            </label>
            <select
              value={palette}
              onChange={(e) => setPalette(e.target.value as RiskPalette)}
              className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="accessible">Accesible (Azul → Cian → Amarillo → Naranja → Magenta)</option>
              <option value="hydro_blue">Hidrológica (Azul claro → Violeta)</option>
              <option value="thermal">Térmica alta visibilidad</option>
            </select>
          </div>
          <div>
            <label className="mb-0.5 block text-[10px] text-slate-500">
              Umbrales 5 clases (0 &lt; t1 &lt; t2 &lt; t3 &lt; t4 &lt; 1)
            </label>
            <div className="grid grid-cols-4 gap-1">
              {[
                [t1, setT1],
                [t2, setT2],
                [t3, setT3],
                [t4, setT4],
              ].map(([val, setter], i) => (
                <input
                  key={i}
                  type="number"
                  step="0.05"
                  min="0.05"
                  max="0.95"
                  value={val as string}
                  onChange={(e) => (setter as (v: string) => void)(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-1.5 py-1 font-mono text-[11px] dark:border-slate-700 dark:bg-slate-950"
                />
              ))}
            </div>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded bg-brand-600 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
          >
            {busy ? "Recalculando clases..." : "Aplicar umbrales y paleta"}
          </button>
        </form>
      )}
    </div>
  );
}
