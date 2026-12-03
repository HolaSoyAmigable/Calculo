import { useEffect, useState, type FormEvent } from "react";
import { Activity, Eye, Play, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import type {
  AMCCondition,
  DEMInfo,
  DistributionType,
  Parcel,
  RainfallEvent,
  ScenarioType,
  SimOverlayLayer,
  SimulationOut,
  TCMethod,
} from "../../types/api";
import { OriginBadge } from "../common/OriginBadge";

interface SimulationPanelProps {
  parcel: Parcel | null;
  dem: DEMInfo | null;
  simulations: SimulationOut[];
  selectedSimId: string | null;
  simOverlayLayer: SimOverlayLayer;
  canSimulate: boolean;
  onSelectSim: (simId: string) => void;
  onChangeSimOverlay: (layer: SimOverlayLayer) => void;
  onOpenValidationCard: (sim: SimulationOut) => void;
  onSimulationsChanged: (selectNewId?: string) => void;
}

export function SimulationPanel({
  parcel,
  dem,
  simulations,
  selectedSimId,
  simOverlayLayer,
  canSimulate,
  onSelectSim,
  onChangeSimOverlay,
  onOpenValidationCard,
  onSimulationsChanged,
}: SimulationPanelProps) {
  const [scenario, setScenario] = useState<ScenarioType>("medium");
  const [amc, setAmc] = useState<AMCCondition>("II");
  const [lambdaVal, setLambdaVal] = useState("0.2");
  const [tcMethod, setTcMethod] = useState<TCMethod>("kirpich");
  const [distType, setDistType] = useState<DistributionType>("scs_type_ii");
  const [adjustSlope, setAdjustSlope] = useState(false);
  const [customDepth, setCustomDepth] = useState("65");
  const [customDuration, setCustomDuration] = useState("90");
  const [returnPeriod, setReturnPeriod] = useState("10");
  const [agPeriod, setAgPeriod] = useState("PV-2026");
  const [events, setEvents] = useState<RainfallEvent[]>([]);
  const [selectedEventId, setSelectedEventId] = useState<string>("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    void api
      .listRainfallEvents()
      .then((evs) => {
        if (cancelled) return;
        setEvents(evs);
        setSelectedEventId((prev) => prev || evs[0]?.id || "");
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  if (!parcel) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-6 text-center text-xs text-slate-500">
        <Activity className="mb-2 h-8 w-8 opacity-40" />
        Selecciona una parcela para simular el escurrimiento superficial.
      </div>
    );
  }

  const handleRunSimulation = async (e: FormEvent) => {
    e.preventDefault();
    if (!dem) {
      setError("Genera o selecciona primero un DEM en la pestaña Terreno.");
      return;
    }
    setRunning(true);
    setError(null);
    try {
      const created = await api.createSimulation({
        parcel_id: parcel.id,
        dem_id: dem.id,
        scenario_type: scenario,
        agricultural_period: agPeriod.trim() || undefined,
        rainfall_event_id: scenario === "recorded_event" ? selectedEventId || null : null,
        return_period_years: scenario === "return_period" ? Number(returnPeriod) : undefined,
        precipitation_mm: scenario === "custom" ? Number(customDepth) : undefined,
        duration_min: scenario === "custom" ? Number(customDuration) : undefined,
        amc_condition: amc,
        lambda_ratio: Number(lambdaVal),
        adjust_cn_for_slope: adjustSlope,
        tc_method: tcMethod,
        distribution_type: distType,
      });
      onSimulationsChanged(created.id);
      onChangeSimOverlay("runoff_volume");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al ejecutar la simulación.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="flex h-full flex-col gap-3.5 overflow-y-auto p-4 text-xs">
      {error && (
        <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
          {error}
        </div>
      )}

      {/* Formulario de ejecución (solo Admin y Analista) */}
      {canSimulate && (
        <form
          onSubmit={handleRunSimulation}
          className="space-y-2.5 rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h3 className="font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            Nueva simulación (SCS-CN + Racional)
          </h3>

          {!dem && (
            <div className="rounded bg-amber-50 p-2 text-[11px] text-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
              Se requiere un DEM activo en la parcela. Créalo en la pestaña <strong>Terreno</strong>.
            </div>
          )}

          <div>
            <label className="mb-0.5 block text-[10px] font-semibold text-slate-500">
              Escenario de precipitación
            </label>
            <select
              value={scenario}
              onChange={(e) => setScenario(e.target.value as ScenarioType)}
              className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="low">Baja intensidad (20 mm / 60 min)</option>
              <option value="medium">Media intensidad (50 mm / 90 min)</option>
              <option value="high">Alta intensidad (90 mm / 120 min)</option>
              <option value="return_period">Periodo de retorno (T años)</option>
              <option value="recorded_event">Evento histórico registrado</option>
              <option value="custom">Lluvia personalizada</option>
            </select>
          </div>

          {scenario === "return_period" && (
            <select
              value={returnPeriod}
              onChange={(e) => setReturnPeriod(e.target.value)}
              className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              {[2, 5, 10, 25, 50, 100].map((t) => (
                <option key={t} value={t}>
                  T = {t} años (sintético de referencia)
                </option>
              ))}
            </select>
          )}

          {scenario === "recorded_event" && (
            <select
              value={selectedEventId}
              onChange={(e) => setSelectedEventId(e.target.value)}
              className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              {events.map((ev) => (
                <option key={ev.id} value={ev.id}>
                  {ev.name ?? "Evento"} ({ev.total_depth_mm} mm / {ev.duration_min} min)
                </option>
              ))}
            </select>
          )}

          {scenario === "custom" && (
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[10px] text-slate-500">Lámina P (mm)</label>
                <input
                  type="number"
                  step="0.5"
                  min="1"
                  max="2000"
                  required
                  value={customDepth}
                  onChange={(e) => setCustomDepth(e.target.value)}
                  className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="block text-[10px] text-slate-500">Duración (min)</label>
                <input
                  type="number"
                  min="5"
                  max="1440"
                  required
                  value={customDuration}
                  onChange={(e) => setCustomDuration(e.target.value)}
                  className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
            </div>
          )}

          <div className="grid grid-cols-3 gap-1.5">
            <div>
              <label className="block text-[10px] text-slate-500">Humedad AMC</label>
              <select
                value={amc}
                onChange={(e) => setAmc(e.target.value as AMCCondition)}
                className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="I">AMC I (Seco)</option>
                <option value="II">AMC II (Normal)</option>
                <option value="III">AMC III (Húmedo)</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] text-slate-500">λ (Ia = λ·S)</label>
              <select
                value={lambdaVal}
                onChange={(e) => setLambdaVal(e.target.value)}
                className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="0.2">0.20 (TR-55)</option>
                <option value="0.05">0.05 (Árido)</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] text-slate-500">Método t_c</label>
              <select
                value={tcMethod}
                onChange={(e) => setTcMethod(e.target.value as TCMethod)}
                className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="kirpich">Kirpich</option>
                <option value="scs_lag">SCS Lag</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-1.5">
            <div>
              <label className="block text-[10px] text-slate-500">Hietograma</label>
              <select
                value={distType}
                onChange={(e) => setDistType(e.target.value as DistributionType)}
                className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="scs_type_ii">SCS Tipo II</option>
                <option value="alternating_blocks">Bloques alternos</option>
                <option value="uniform">Uniforme</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] text-slate-500">Periodo agrícola</label>
              <input
                value={agPeriod}
                onChange={(e) => setAgPeriod(e.target.value)}
                placeholder="PV-2026"
                className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-[11px]">
            <input
              type="checkbox"
              checked={adjustSlope}
              onChange={(e) => setAdjustSlope(e.target.checked)}
              className="accent-brand-600"
            />
            <span>Ajustar CN por pendiente del terreno</span>
          </label>

          <button
            type="submit"
            disabled={running || !dem}
            className="inline-flex w-full items-center justify-center gap-1.5 rounded bg-brand-600 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {running ? "Simulando escurrimiento..." : "Ejecutar simulación"}
          </button>
        </form>
      )}

      {/* Control de mapa de escurrimiento activo */}
      {selectedSimId && (
        <div className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <label className="mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            Capa de simulación en mapa 2D
          </label>
          <select
            value={simOverlayLayer}
            onChange={(e) => onChangeSimOverlay(e.target.value as SimOverlayLayer)}
            className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="runoff_volume">Volumen acumulado de escurrimiento (m³)</option>
            <option value="ponding_depth">Zonas de encharcamiento estimado (m)</option>
            <option value="flood_risk">Susceptibilidad a inundación (5 clases)</option>
            <option value="erosion_index">Índice relativo de erosión (5 clases)</option>
            <option value="none">Usar capa topográfica del DEM</option>
          </select>
        </div>
      )}

      {/* Historial de simulaciones / Validaciones */}
      <div className="flex-1 rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-2 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
          Simulaciones ejecutadas ({simulations.length})
        </h3>

        {simulations.length === 0 ? (
          <p className="text-[11px] text-slate-500">
            Aún no hay simulaciones en esta parcela.
          </p>
        ) : (
          <div className="space-y-2">
            {simulations.map((sim) => {
              const active = sim.id === selectedSimId;
              const scs = sim.summary_metrics.scs_cn;
              return (
                <div
                  key={sim.id}
                  onClick={() => onSelectSim(sim.id)}
                  className={`cursor-pointer rounded-lg border p-2.5 transition ${
                    active
                      ? "border-brand-600 bg-brand-50/70 dark:border-teal-500 dark:bg-brand-900/25"
                      : "border-slate-200 bg-slate-50 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-bold text-slate-900 dark:text-slate-100">
                        Validación #{sim.validation_number} · {sim.name}
                      </div>
                      <div className="mt-1 font-mono text-[10px] text-slate-600 dark:text-slate-300">
                        Q = {scs.runoff_mm.toFixed(1)} mm ({scs.runoff_volume_m3.toFixed(0)} m³) · Qp
                        = {sim.summary_metrics.hydrograph_peak_m3_s.toFixed(3)} m³/s
                      </div>
                    </div>
                    {canSimulate && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          if (!window.confirm(`¿Eliminar la Validación #${sim.validation_number}?`)) {
                            return;
                          }
                          void api
                            .deleteSimulation(sim.id)
                            .then(() => onSimulationsChanged())
                            .catch((err) =>
                              setError(
                                err instanceof Error
                                  ? err.message
                                  : "No se pudo eliminar la simulación.",
                              ),
                            );
                        }}
                        className="text-slate-400 hover:text-red-600"
                        title="Eliminar simulación"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>

                  <div className="mt-2 flex items-center justify-between">
                    <OriginBadge origin={sim.data_origin} />
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectSim(sim.id);
                        onOpenValidationCard(sim);
                      }}
                      className="inline-flex items-center gap-1 rounded bg-slate-900 px-2 py-1 text-[10px] font-semibold text-white hover:bg-brand-700 dark:bg-teal-600"
                    >
                      <Eye className="h-3 w-3" />
                      Ver Validación #{sim.validation_number}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
