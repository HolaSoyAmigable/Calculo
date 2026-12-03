import { useCallback, useEffect, useState, type FormEvent } from "react";
import { CloudRain, Plus, Radio, Trash2, Upload } from "lucide-react";
import { api } from "../../api/client";
import type {
  ImportSummary,
  Parcel,
  RainfallEvent,
  RainfallSummaryBucket,
  WeatherStation,
} from "../../types/api";
import { OriginBadge } from "../common/OriginBadge";

interface RainfallPanelProps {
  parcel: Parcel | null;
  canEdit: boolean;
}

export function RainfallPanel({ parcel, canEdit }: RainfallPanelProps) {
  const [stations, setStations] = useState<WeatherStation[]>([]);
  const [selectedStationId, setSelectedStationId] = useState<string>("");
  const [events, setEvents] = useState<RainfallEvent[]>([]);
  const [summary, setSummary] = useState<RainfallSummaryBucket[]>([]);
  const [groupBy, setGroupBy] = useState<"day" | "month" | "year">("month");
  const [importResult, setImportResult] = useState<ImportSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Form nueva estación
  const [showNewStation, setShowNewStation] = useState(false);
  const [stName, setStName] = useState("");
  const [stCode, setStCode] = useState("");
  const [stLat, setStLat] = useState("20.664");
  const [stLon, setStLon] = useState("-100.339");
  const [stElev, setStElev] = useState("1890");

  // Form evento manual
  const [evName, setEvName] = useState("");
  const [depthMm, setDepthMm] = useState("45");
  const [startIso, setStartIso] = useState("2026-08-15T17:00");
  const [endIso, setEndIso] = useState("2026-08-15T18:30");

  const loadRainfall = useCallback(async () => {
    setError(null);
    try {
      const [stList, evList, sumList] = await Promise.all([
        api.listWeatherStations(),
        api.listRainfallEvents({
          stationId: selectedStationId || undefined,
        }),
        api.getRainfallSummary(groupBy, {
          stationId: selectedStationId || undefined,
        }),
      ]);
      setStations(stList);
      setEvents(evList);
      setSummary(sumList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al cargar precipitaciones.");
    }
  }, [selectedStationId, groupBy]);

  useEffect(() => {
    void loadRainfall();
  }, [loadRainfall]);

  const handleCreateStation = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await api.createWeatherStation({
        name: stName,
        code: stCode,
        lat: Number(stLat),
        lon: Number(stLon),
        elevation_m: Number(stElev),
      });
      setStName("");
      setStCode("");
      setShowNewStation(false);
      setSelectedStationId(created.id);
      await loadRainfall();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear la estación.");
    }
  };

  const handleCreateEvent = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const startDate = new Date(startIso);
    const endDate = new Date(endIso);
    if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime())) {
      setError("Ingresa fechas válidas de inicio y fin.");
      return;
    }
    if (endDate <= startDate) {
      setError("La fecha y hora de fin deben ser posteriores al inicio.");
      return;
    }
    try {
      await api.createRainfallEvent({
        station_id: selectedStationId || stations[0]?.id || null,
        parcel_id: parcel?.id ?? null,
        name: evName.trim() || undefined,
        total_depth_mm: Number(depthMm),
        start_time: startDate.toISOString(),
        end_time: endDate.toISOString(),
      });
      setEvName("");
      await loadRainfall();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al registrar evento de lluvia.");
    }
  };

  const handleImport = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    setImportResult(null);
    try {
      const res = await api.importRainfallEvents(file, {
        stationId: selectedStationId || stations[0]?.id || undefined,
        parcelId: parcel?.id,
      });
      setImportResult(res);
      await loadRainfall();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo importar las lluvias.");
    }
  };

  const maxBucketDepth = Math.max(1, ...summary.map((b) => b.total_depth_mm));

  return (
    <div className="flex h-full flex-col gap-3.5 overflow-y-auto p-4 text-xs">
      {/* Estaciones meteorológicas */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-2 flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            <Radio className="h-3.5 w-3.5 text-brand-600" />
            Estaciones ({stations.length})
          </h3>
          {canEdit && (
            <button
              type="button"
              onClick={() => setShowNewStation((s) => !s)}
              className="rounded border border-slate-200 px-2 py-0.5 text-[10px] font-semibold hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              {showNewStation ? "Cerrar" : "+ Estación"}
            </button>
          )}
        </div>

        <select
          value={selectedStationId}
          onChange={(e) => setSelectedStationId(e.target.value)}
          className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
        >
          <option value="">Todas las estaciones</option>
          {stations.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name} ({s.code})
            </option>
          ))}
        </select>

        {showNewStation && canEdit && (
          <form onSubmit={handleCreateStation} className="mt-2.5 space-y-1.5 border-t pt-2.5 dark:border-slate-800">
            <div className="grid grid-cols-2 gap-1.5">
              <input
                required
                placeholder="Nombre estación"
                value={stName}
                onChange={(e) => setStName(e.target.value)}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
              <input
                required
                placeholder="Código (ej. QRO-02)"
                value={stCode}
                onChange={(e) => setStCode(e.target.value)}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              <input
                type="number"
                step="any"
                required
                placeholder="Lat"
                value={stLat}
                onChange={(e) => setStLat(e.target.value)}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
              <input
                type="number"
                step="any"
                required
                placeholder="Lon"
                value={stLon}
                onChange={(e) => setStLon(e.target.value)}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
              <input
                type="number"
                step="any"
                required
                placeholder="Elev (m)"
                value={stElev}
                onChange={(e) => setStElev(e.target.value)}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded bg-brand-600 py-1 text-xs font-semibold text-white hover:bg-brand-700"
            >
              Registrar estación
            </button>
          </form>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
          {error}
        </div>
      )}

      {/* Serie histórica agrupada (día / mes / año) */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-2 flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            <CloudRain className="h-3.5 w-3.5 text-sky-600" />
            Serie histórica (mm)
          </h3>
          <div className="inline-flex rounded border border-slate-200 p-0.5 dark:border-slate-700">
            {(["day", "month", "year"] as const).map((g) => (
              <button
                key={g}
                type="button"
                onClick={() => setGroupBy(g)}
                className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                  groupBy === g ? "bg-brand-600 text-white" : "text-slate-500"
                }`}
              >
                {g === "day" ? "Día" : g === "month" ? "Mes" : "Año"}
              </button>
            ))}
          </div>
        </div>

        {summary.length === 0 ? (
          <p className="text-[11px] text-slate-500">Sin registros en este filtro.</p>
        ) : (
          <div className="space-y-1.5">
            {summary.slice(-8).map((b) => (
              <div key={b.period} className="space-y-0.5">
                <div className="flex justify-between font-mono text-[10px]">
                  <span className="font-semibold">{b.period}</span>
                  <span>
                    {b.total_depth_mm.toFixed(1)} mm ({b.event_count} ev · máx{" "}
                    {b.max_intensity_mm_h.toFixed(1)} mm/h)
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    className="h-full rounded-full bg-sky-500"
                    style={{ width: `${Math.max(4, (b.total_depth_mm / maxBucketDepth) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Captura manual e importación CSV/Excel */}
      {canEdit && (
        <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-2 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            Registrar evento de lluvia
          </h3>
          <form onSubmit={handleCreateEvent} className="space-y-2">
            <div className="grid grid-cols-[1fr_92px] gap-1.5">
              <input
                value={evName}
                onChange={(e) => setEvName(e.target.value)}
                placeholder="Nombre del evento (opcional)"
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
              <input
                type="number"
                step="0.1"
                min="0.1"
                max="2000"
                required
                value={depthMm}
                onChange={(e) => setDepthMm(e.target.value)}
                placeholder="mm"
                title="Lámina acumulada (mm)"
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <div>
                <label className="block text-[10px] text-slate-500">Inicio</label>
                <input
                  type="datetime-local"
                  required
                  value={startIso}
                  onChange={(e) => setStartIso(e.target.value)}
                  className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-[11px] dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="block text-[10px] text-slate-500">Fin</label>
                <input
                  type="datetime-local"
                  required
                  value={endIso}
                  onChange={(e) => setEndIso(e.target.value)}
                  className="w-full rounded border border-slate-300 bg-white px-1.5 py-1 text-[11px] dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
            </div>
            <button
              type="submit"
              className="inline-flex w-full items-center justify-center gap-1 rounded bg-brand-600 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
            >
              <Plus className="h-3.5 w-3.5" />
              Registrar lluvia (intensidad auto-calculada)
            </button>
          </form>

          <div className="mt-3 border-t border-slate-200 pt-2.5 dark:border-slate-800">
            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 hover:border-brand-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
              <Upload className="h-3.5 w-3.5 text-brand-600" />
              <span>Importar serie CSV o Excel (.xlsx)</span>
              <input
                type="file"
                accept=".csv,.xlsx"
                className="hidden"
                onChange={(e) => {
                  void handleImport(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </label>
            {importResult && (
              <div className="mt-1.5 rounded bg-emerald-50 p-2 text-[10px] text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
                Importados: <strong>{importResult.imported_count}</strong> · Rechazados:{" "}
                <strong>{importResult.rejected_count}</strong>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Listado de eventos */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-2 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
          Eventos registrados ({events.length})
        </h3>
        <div className="max-h-56 space-y-1.5 overflow-y-auto">
          {events.map((ev) => (
            <div
              key={ev.id}
              className="flex items-start justify-between rounded border border-slate-100 bg-slate-50 p-2 dark:border-slate-800 dark:bg-slate-950"
            >
              <div>
                <div className="font-semibold">{ev.name ?? "Evento de lluvia"}</div>
                <div className="font-mono text-[10px] text-slate-600 dark:text-slate-300">
                  {ev.total_depth_mm.toFixed(1)} mm · {ev.intensity_mm_h.toFixed(1)} mm/h ·{" "}
                  {ev.duration_min.toFixed(0)} min
                </div>
                <div className="mt-1 flex items-center gap-1.5">
                  <OriginBadge origin={ev.data_origin} />
                  <span className="text-[9px] text-slate-400">
                    {new Date(ev.start_time).toLocaleDateString("es-MX")}
                  </span>
                </div>
              </div>
              {canEdit && (
                <button
                  type="button"
                  onClick={() =>
                    void api
                      .deleteRainfallEvent(ev.id)
                      .then(() => loadRainfall())
                      .catch((err) =>
                        setError(
                          err instanceof Error ? err.message : "No se pudo eliminar el evento.",
                        ),
                      )
                  }
                  className="text-slate-400 hover:text-red-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
