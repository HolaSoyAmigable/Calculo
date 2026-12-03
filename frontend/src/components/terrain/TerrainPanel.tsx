import { useState, type FormEvent } from "react";
import { AlertTriangle, GitBranch, Layers, Mountain, Trash2, Upload } from "lucide-react";
import { api } from "../../api/client";
import type {
  DEMInfo,
  HydrologyNetwork,
  InterpolationMethod,
  Parcel,
  TerrainLayerType,
} from "../../types/api";
import { OriginBadge } from "../common/OriginBadge";

interface TerrainPanelProps {
  parcel: Parcel | null;
  dems: DEMInfo[];
  selectedDemId: string | null;
  hydrology: HydrologyNetwork | null;
  activeLayer: TerrainLayerType;
  layerOpacity: number;
  showFlowRoutes: boolean;
  canProcessDem: boolean;
  onSelectDem: (demId: string) => void;
  onChangeLayer: (layer: TerrainLayerType) => void;
  onChangeOpacity: (opacity: number) => void;
  onToggleFlowRoutes: (show: boolean) => void;
  onDemsChanged: (selectNewId?: string) => void;
  onHydrologyUpdated: (net: HydrologyNetwork) => void;
}

const LAYER_OPTIONS: Array<{ id: TerrainLayerType; label: string; requiresHydro?: boolean }> = [
  { id: "elevation", label: "Elevación (m.s.n.m.)" },
  { id: "slope_deg", label: "Pendiente (grados °)" },
  { id: "slope_pct", label: "Pendiente (%)" },
  { id: "depressions", label: "Depresiones / Zonas bajas" },
  { id: "flow_dir", label: "Dirección de flujo (D8)", requiresHydro: true },
  { id: "flow_acc", label: "Acumulación de flujo", requiresHydro: true },
  { id: "none", label: "Ocultar capa en 2D" },
];

export function TerrainPanel({
  parcel,
  dems,
  selectedDemId,
  hydrology,
  activeLayer,
  layerOpacity,
  showFlowRoutes,
  canProcessDem,
  onSelectDem,
  onChangeLayer,
  onChangeOpacity,
  onToggleFlowRoutes,
  onDemsChanged,
  onHydrologyUpdated,
}: TerrainPanelProps) {
  const [method, setMethod] = useState<InterpolationMethod>("idw");
  const [resolutionM, setResolutionM] = useState("6");
  const [demName, setDemName] = useState("");
  const [slopeUnit, setSlopeUnit] = useState<"deg" | "pct">("pct");
  const [preserveDep, setPreserveDep] = useState(false);
  const [streamThresh, setStreamThresh] = useState("");
  const [busy, setBusy] = useState(false);
  const [hydroBusy, setHydroBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!parcel) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-6 text-center text-xs text-slate-500">
        <Mountain className="mb-2 h-8 w-8 opacity-40" />
        Selecciona una parcela para consultar o generar su Modelo Digital de Elevación (DEM).
      </div>
    );
  }

  const selectedDem = dems.find((d) => d.id === selectedDemId) ?? null;

  const handleInterpolate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const res = Number(resolutionM);
    if (!Number.isFinite(res) || res < 1 || res > 200) {
      setError("La resolución debe estar entre 1 y 200 metros.");
      return;
    }
    setBusy(true);
    try {
      const created = await api.interpolateDem(parcel.id, {
        name: demName.trim() || undefined,
        method,
        resolution_m: res,
        idw_power: 2.0,
      });
      setDemName("");
      onDemsChanged(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo interpolar el DEM.");
    } finally {
      setBusy(false);
    }
  };

  const handleUploadGeoTiff = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setBusy(true);
    try {
      const created = await api.uploadDem(parcel.id, file);
      onDemsChanged(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo subir el GeoTIFF.");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteDem = async (dem: DEMInfo) => {
    if (!window.confirm(`¿Eliminar el DEM "${dem.name}"?`)) return;
    setError(null);
    try {
      await api.deleteDem(dem.id);
      onDemsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo eliminar el DEM.");
    }
  };

  const handleProcessHydrology = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedDem) return;
    setHydroBusy(true);
    setError(null);
    try {
      const threshVal = streamThresh.trim() ? Number(streamThresh) : null;
      const net = await api.processDemHydrology(selectedDem.id, {
        preserve_depressions: preserveDep,
        stream_threshold_cells: threshVal,
      });
      onHydrologyUpdated(net);
      onDemsChanged(selectedDem.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo procesar el flujo D8.");
    } finally {
      setHydroBusy(false);
    }
  };

  return (
    <div className="flex h-full flex-col gap-3.5 overflow-y-auto p-4 text-xs">
      {/* Selector de DEM activo y capas */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-2 flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            <Layers className="h-3.5 w-3.5 text-brand-600" />
            DEMs disponibles ({dems.length})
          </h3>
          {selectedDem && canProcessDem && (
            <button
              type="button"
              onClick={() => handleDeleteDem(selectedDem)}
              className="rounded p-1 text-red-500 hover:bg-red-50 dark:hover:bg-red-950"
              title="Eliminar DEM seleccionado"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        {dems.length === 0 ? (
          <p className="text-[11px] text-slate-500">
            Esta parcela todavía no tiene un DEM.{" "}
            {canProcessDem
              ? "Genera uno abajo por interpolación o sube un GeoTIFF."
              : "Un Analista hidrológico o Administrador puede generarlo."}
          </p>
        ) : (
          <div className="space-y-2.5">
            <select
              value={selectedDemId ?? ""}
              onChange={(e) => onSelectDem(e.target.value)}
              className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs font-medium dark:border-slate-700 dark:bg-slate-950"
            >
              {dems.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.resolution_m} m)
                </option>
              ))}
            </select>

            {selectedDem && (
              <>
                <div className="flex flex-wrap items-center gap-1.5">
                  <OriginBadge origin={selectedDem.data_origin} />
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] dark:bg-slate-800">
                    {selectedDem.crs_epsg}
                  </span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] dark:bg-slate-800">
                    {selectedDem.stats_json.cols}×{selectedDem.stats_json.rows} celdas
                  </span>
                </div>

                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                    Capa topográfica activa (2D y 3D)
                  </label>
                  <select
                    value={activeLayer}
                    onChange={(e) => onChangeLayer(e.target.value as TerrainLayerType)}
                    className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                  >
                    {LAYER_OPTIONS.filter((opt) => !opt.requiresHydro || Boolean(hydrology)).map(
                      (opt) => (
                        <option key={opt.id} value={opt.id}>
                          {opt.label}
                        </option>
                      ),
                    )}
                  </select>
                </div>

                {activeLayer !== "none" && (
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] text-slate-500">Opacidad 2D:</span>
                    <input
                      type="range"
                      min={0.1}
                      max={1}
                      step={0.05}
                      value={layerOpacity}
                      onChange={(e) => onChangeOpacity(Number(e.target.value))}
                      className="flex-1 accent-brand-600"
                    />
                    <span className="w-9 text-right font-mono text-[11px]">
                      {Math.round(layerOpacity * 100)}%
                    </span>
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </div>

      {/* Estadísticas topográficas del DEM seleccionado */}
      {selectedDem && (
        <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
              Métricas de relieve
            </h3>
            <div className="inline-flex rounded border border-slate-200 p-0.5 dark:border-slate-700">
              <button
                type="button"
                onClick={() => setSlopeUnit("pct")}
                className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                  slopeUnit === "pct" ? "bg-brand-600 text-white" : "text-slate-500"
                }`}
              >
                %
              </button>
              <button
                type="button"
                onClick={() => setSlopeUnit("deg")}
                className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                  slopeUnit === "deg" ? "bg-brand-600 text-white" : "text-slate-500"
                }`}
              >
                °
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div className="rounded bg-slate-50 p-2 dark:bg-slate-950">
              <div className="text-[10px] text-slate-500">Punto más alto</div>
              <div className="text-sm font-bold text-amber-600 dark:text-amber-400">
                {selectedDem.stats_json.elevation_max_m.toFixed(2)} m
              </div>
              <div className="font-mono text-[9px] text-slate-400">
                {selectedDem.stats_json.max_point.lat.toFixed(4)},{" "}
                {selectedDem.stats_json.max_point.lon.toFixed(4)}
              </div>
            </div>

            <div className="rounded bg-slate-50 p-2 dark:bg-slate-950">
              <div className="text-[10px] text-slate-500">Punto más bajo</div>
              <div className="text-sm font-bold text-sky-600 dark:text-sky-400">
                {selectedDem.stats_json.elevation_min_m.toFixed(2)} m
              </div>
              <div className="font-mono text-[9px] text-slate-400">
                {selectedDem.stats_json.min_point.lat.toFixed(4)},{" "}
                {selectedDem.stats_json.min_point.lon.toFixed(4)}
              </div>
            </div>

            <div className="rounded bg-slate-50 p-2 dark:bg-slate-950">
              <div className="text-[10px] text-slate-500">Pendiente media / máx</div>
              <div className="text-sm font-bold text-slate-800 dark:text-slate-100">
                {slopeUnit === "pct"
                  ? `${selectedDem.stats_json.slope_pct_mean.toFixed(1)}% / ${selectedDem.stats_json.slope_pct_max.toFixed(1)}%`
                  : `${selectedDem.stats_json.slope_deg_mean.toFixed(1)}° / ${selectedDem.stats_json.slope_deg_max.toFixed(1)}°`}
              </div>
              <div className="text-[9px] text-slate-400">
                Desnivel total: {selectedDem.stats_json.relief_m.toFixed(2)} m
              </div>
            </div>

            <div className="rounded bg-slate-50 p-2 dark:bg-slate-950">
              <div className="text-[10px] text-slate-500">Depresiones (zonas bajas)</div>
              <div className="text-sm font-bold text-blue-600 dark:text-blue-400">
                {selectedDem.stats_json.depression_area_ha.toFixed(3)} ha
              </div>
              <div className="text-[9px] text-slate-400">
                Vol. est.: {selectedDem.stats_json.depression_volume_m3.toFixed(1)} m³ (máx{" "}
                {selectedDem.stats_json.depression_max_depth_m.toFixed(2)} m)
              </div>
            </div>
          </div>

          {selectedDem.stats_json.warnings.length > 0 && (
            <div className="mt-2 space-y-1 rounded bg-amber-50 p-2 text-[10px] text-amber-900 dark:bg-amber-950/50 dark:text-amber-200">
              {selectedDem.stats_json.warnings.map((w, i) => (
                <div key={i} className="flex items-start gap-1">
                  <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                  <span>{w}</span>
                </div>
              ))}
            </div>
          )}

          <p className="mt-2 rounded bg-slate-100 p-2 text-[10px] leading-relaxed text-slate-600 dark:bg-slate-950 dark:text-slate-400">
            {selectedDem.uncertainty_note}
          </p>
        </div>
      )}

      {/* Hidrología Espacial (RF-05): Pit filling, D8, acumulación y rutas */}
      {selectedDem && (
        <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
              <GitBranch className="h-3.5 w-3.5 text-emerald-600" />
              Dirección D8 y Cauces
            </h3>
            {hydrology && (
              <label className="flex items-center gap-1 text-[10px] font-medium">
                <input
                  type="checkbox"
                  checked={showFlowRoutes}
                  onChange={(e) => onToggleFlowRoutes(e.target.checked)}
                  className="accent-emerald-600"
                />
                Rutas 2D/3D
              </label>
            )}
          </div>

          {hydrology && (
            <div className="mb-3 grid grid-cols-2 gap-2">
              <div className="rounded bg-slate-50 p-2 dark:bg-slate-950">
                <div className="text-[10px] text-slate-500">Cauce principal</div>
                <div className="text-sm font-bold text-emerald-600 dark:text-emerald-400">
                  {hydrology.stats.main_channel_length_m.toFixed(1)} m
                </div>
                <div className="text-[9px] text-slate-400">
                  Pendiente: {hydrology.stats.main_channel_slope_pct.toFixed(2)}%
                </div>
              </div>
              <div className="rounded bg-slate-50 p-2 dark:bg-slate-950">
                <div className="text-[10px] text-slate-500">Concentración máx</div>
                <div className="text-sm font-bold text-orange-600 dark:text-orange-400">
                  {hydrology.stats.max_drainage_area_ha.toFixed(2)} ha
                </div>
                <div className="text-[9px] text-slate-400">
                  {hydrology.stats.stream_segments_count} rutas · {hydrology.stats.convergences_count}{" "}
                  convergencias
                </div>
              </div>
            </div>
          )}

          {canProcessDem && (
            <form onSubmit={handleProcessHydrology} className="space-y-2">
              <label className="flex items-center gap-2 text-[11px]">
                <input
                  type="checkbox"
                  checked={preserveDep}
                  onChange={(e) => setPreserveDep(e.target.checked)}
                  className="accent-brand-600"
                />
                <span>Conservar depresiones reales (encharcamiento)</span>
              </label>
              <div>
                <label className="mb-0.5 block text-[10px] text-slate-500">
                  Umbral de cauces en celdas (vacío = automático)
                </label>
                <input
                  type="number"
                  min={2}
                  max={50000}
                  value={streamThresh}
                  onChange={(e) => setStreamThresh(e.target.value)}
                  placeholder="Ej. 30"
                  className="w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <button
                type="submit"
                disabled={hydroBusy}
                className="w-full rounded bg-emerald-600 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                {hydroBusy
                  ? "Calculando D8 y acumulación..."
                  : hydrology
                    ? "Recalcular red de escurrimiento (D8)"
                    : "Calcular dirección D8 y cauces"}
              </button>
            </form>
          )}
        </div>
      )}

      {error && (
        <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
          {error}
        </div>
      )}

      {/* Generación e importación de DEM (solo Admin y Analista) */}
      {canProcessDem && (
        <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-2 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            Generar DEM desde puntos ({parcel.points_count} pts)
          </h3>
          <form onSubmit={handleInterpolate} className="space-y-2">
            <input
              value={demName}
              onChange={(e) => setDemName(e.target.value)}
              placeholder="Nombre del DEM (opcional)"
              className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-0.5 block text-[10px] text-slate-500">Método</label>
                <select
                  value={method}
                  onChange={(e) => setMethod(e.target.value as InterpolationMethod)}
                  className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="idw">IDW (Inverso distancia)</option>
                  <option value="tin">TIN (Triangulación lineal)</option>
                  <option value="kriging">Kriging ordinario</option>
                </select>
              </div>
              <div>
                <label className="mb-0.5 block text-[10px] text-slate-500">Resolución (m)</label>
                <input
                  type="number"
                  min={1}
                  max={200}
                  step={1}
                  value={resolutionM}
                  onChange={(e) => setResolutionM(e.target.value)}
                  className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={busy || parcel.points_count < 4}
              className="w-full rounded bg-brand-600 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              {busy ? "Procesando terreno..." : "Interpolar DEM y analizar relieve"}
            </button>
            {parcel.points_count < 4 && (
              <p className="text-[10px] text-amber-600">
                Se requieren al menos 4 puntos de elevación en la parcela.
              </p>
            )}
          </form>

          <div className="mt-3 border-t border-slate-200 pt-3 dark:border-slate-800">
            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 hover:border-brand-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
              <Upload className="h-3.5 w-3.5 text-brand-600" />
              <span>Importar DEM GeoTIFF (.tif / .tiff)</span>
              <input
                type="file"
                accept=".tif,.tiff"
                disabled={busy}
                className="hidden"
                onChange={(e) => {
                  void handleUploadGeoTiff(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
        </div>
      )}
    </div>
  );
}
