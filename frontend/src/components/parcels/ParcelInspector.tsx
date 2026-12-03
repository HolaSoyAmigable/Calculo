import { useEffect, useState, type FormEvent } from "react";
import { MapPin, Plus, Trash2, Upload } from "lucide-react";
import { api } from "../../api/client";
import type { ElevationPoint, ImportSummary, Parcel } from "../../types/api";
import { OriginBadge } from "../common/OriginBadge";

interface ParcelInspectorProps {
  parcel: Parcel | null;
  points: ElevationPoint[];
  canEdit: boolean;
  onParcelUpdated: (parcel: Parcel) => void;
  onParcelDeleted: (parcelId: string) => void;
  onPointsChanged: () => void;
}

export function ParcelInspector({
  parcel,
  points,
  canEdit,
  onParcelUpdated,
  onParcelDeleted,
  onPointsChanged,
}: ParcelInspectorProps) {
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editingMeta, setEditingMeta] = useState(false);

  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const [elev, setElev] = useState("");
  const [savingPoint, setSavingPoint] = useState(false);

  const [importing, setImporting] = useState(false);
  const [importSummary, setImportSummary] = useState<ImportSummary | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    setEditingMeta(false);
    setImportSummary(null);
    setErrorMsg(null);
  }, [parcel?.id]);

  if (!parcel) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-6 text-center text-sm text-slate-500 dark:text-slate-400">
        <MapPin className="mb-2 h-8 w-8 opacity-40" />
        <p className="font-medium text-slate-700 dark:text-slate-200">
          Ninguna parcela seleccionada
        </p>
        <p className="mt-1 text-xs">
          Selecciona una parcela en la lista o dibuja un nuevo polígono sobre el mapa.
        </p>
      </div>
    );
  }

  const startEdit = () => {
    setEditName(parcel.name);
    setEditDesc(parcel.description ?? "");
    setEditingMeta(true);
    setErrorMsg(null);
  };

  const handleSaveMeta = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      const updated = await api.updateParcel(parcel.id, {
        name: editName,
        description: editDesc,
      });
      onParcelUpdated(updated);
      setEditingMeta(false);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Error al actualizar parcela.");
    }
  };

  const handleDeleteParcel = async () => {
    if (!window.confirm(`¿Eliminar la parcela "${parcel.name}" y todos sus puntos?`)) return;
    try {
      await api.deleteParcel(parcel.id);
      onParcelDeleted(parcel.id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo eliminar la parcela.");
    }
  };

  const handleAddPoint = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    const nLat = Number(lat);
    const nLon = Number(lon);
    const nElev = Number(elev);
    if (!Number.isFinite(nLat) || nLat < -90 || nLat > 90) {
      setErrorMsg("La latitud debe estar entre -90 y 90.");
      return;
    }
    if (!Number.isFinite(nLon) || nLon < -180 || nLon > 180) {
      setErrorMsg("La longitud debe estar entre -180 y 180.");
      return;
    }
    if (!Number.isFinite(nElev) || nElev < -500 || nElev > 9000) {
      setErrorMsg("La elevación debe estar entre -500 y 9000 m.s.n.m.");
      return;
    }
    setSavingPoint(true);
    try {
      await api.addPoint(parcel.id, { lat: nLat, lon: nLon, elevation_m: nElev });
      setLat("");
      setLon("");
      setElev("");
      onPointsChanged();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo registrar el punto.");
    } finally {
      setSavingPoint(false);
    }
  };

  const handleImportFile = async (file: File | undefined) => {
    if (!file) return;
    setImporting(true);
    setErrorMsg(null);
    setImportSummary(null);
    try {
      const summary = await api.importPoints(parcel.id, file);
      setImportSummary(summary);
      onPointsChanged();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Error al importar archivo.");
    } finally {
      setImporting(false);
    }
  };

  const handleDeletePoint = async (pointId: string) => {
    try {
      await api.deletePoint(parcel.id, pointId);
      onPointsChanged();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "No se pudo eliminar el punto.");
    }
  };

  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-4 text-sm">
      {/* Encabezado de parcela */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
              {parcel.name}
            </h2>
            <div className="mt-1 flex flex-wrap items-center gap-1.5">
              <OriginBadge origin={parcel.data_origin} />
              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                {parcel.utm_epsg}
              </span>
            </div>
          </div>
          {canEdit && !editingMeta && (
            <div className="flex gap-1">
              <button
                type="button"
                onClick={startEdit}
                className="rounded border border-slate-200 px-2 py-1 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                Editar
              </button>
              <button
                type="button"
                onClick={handleDeleteParcel}
                className="rounded border border-red-200 p-1 text-red-600 hover:bg-red-50 dark:border-red-900/50 dark:hover:bg-red-950"
                title="Eliminar parcela"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>

        {editingMeta ? (
          <form onSubmit={handleSaveMeta} className="mt-3 space-y-2">
            <input
              value={editName}
              onChange={(e) => setEditName(e.target.value)}
              required
              className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
              placeholder="Nombre de la parcela"
            />
            <textarea
              value={editDesc}
              onChange={(e) => setEditDesc(e.target.value)}
              rows={2}
              className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
              placeholder="Descripción"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditingMeta(false)}
                className="rounded border border-slate-300 px-2.5 py-1 text-xs dark:border-slate-700"
              >
                Cancelar
              </button>
              <button
                type="submit"
                className="rounded bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-brand-700"
              >
                Guardar
              </button>
            </div>
          </form>
        ) : (
          parcel.description && (
            <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
              {parcel.description}
            </p>
          )
        )}

        {/* Métricas de superficie */}
        <div className="mt-3 grid grid-cols-2 gap-2">
          <div className="rounded-md bg-slate-50 p-2.5 dark:bg-slate-950">
            <div className="text-[11px] text-slate-500">Superficie (ha)</div>
            <div className="text-lg font-bold text-brand-700 dark:text-teal-400">
              {parcel.area_ha.toLocaleString("es-MX", { maximumFractionDigits: 3 })} ha
            </div>
          </div>
          <div className="rounded-md bg-slate-50 p-2.5 dark:bg-slate-950">
            <div className="text-[11px] text-slate-500">Superficie (m²)</div>
            <div className="text-sm font-semibold text-slate-800 dark:text-slate-200">
              {parcel.area_m2.toLocaleString("es-MX", { maximumFractionDigits: 1 })} m²
            </div>
          </div>
        </div>
        <div className="mt-2 flex justify-between text-[11px] text-slate-500">
          <span>
            Centroide: {parcel.centroid_lat.toFixed(5)}, {parcel.centroid_lon.toFixed(5)}
          </span>
          <span>{points.length} puntos</span>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
          {errorMsg}
        </div>
      )}

      {/* Captura manual e importación de puntos */}
      {canEdit && (
        <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            Registrar punto topográfico
          </h3>
          <form onSubmit={handleAddPoint} className="grid grid-cols-3 gap-2">
            <input
              type="number"
              step="any"
              required
              placeholder="Latitud"
              value={lat}
              onChange={(e) => setLat(e.target.value)}
              className="rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <input
              type="number"
              step="any"
              required
              placeholder="Longitud"
              value={lon}
              onChange={(e) => setLon(e.target.value)}
              className="rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <input
              type="number"
              step="any"
              required
              placeholder="Elev. (m)"
              value={elev}
              onChange={(e) => setElev(e.target.value)}
              className="rounded border border-slate-300 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              disabled={savingPoint}
              className="col-span-3 inline-flex items-center justify-center gap-1.5 rounded bg-brand-600 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              {savingPoint ? "Guardando..." : "Agregar punto"}
            </button>
          </form>

          <div className="mt-3 border-t border-slate-200 pt-3 dark:border-slate-800">
            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-slate-300 bg-slate-50 px-3 py-2.5 text-xs font-medium text-slate-700 hover:border-brand-500 hover:bg-brand-50/40 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
              <Upload className="h-4 w-4 text-brand-600" />
              <span>
                {importing
                  ? "Importando puntos..."
                  : "Importar CSV, Excel (.xlsx), GeoJSON, SHP (.zip) o KML"}
              </span>
              <input
                type="file"
                accept=".csv,.xlsx,.geojson,.json,.zip,.kml"
                className="hidden"
                disabled={importing}
                onChange={(e) => {
                  void handleImportFile(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </label>

            {importSummary && (
              <div className="mt-2 rounded bg-emerald-50 p-2 text-[11px] text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
                <div>
                  <strong>Importación ({importSummary.source_format.toUpperCase()}):</strong>{" "}
                  {importSummary.imported_count} importados, {importSummary.rejected_count}{" "}
                  rechazados.
                </div>
                {importSummary.errors.length > 0 && (
                  <ul className="mt-1 list-disc pl-4 text-[10px] text-amber-800 dark:text-amber-300">
                    {importSummary.errors.slice(0, 5).map((er, idx) => (
                      <li key={idx}>{er}</li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tabla de puntos registrados */}
      <div className="flex-1 rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-2 flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
            Puntos de elevación ({points.length})
          </h3>
          <span className="text-[10px] text-slate-400">m.s.n.m.</span>
        </div>

        {points.length === 0 ? (
          <p className="py-4 text-center text-xs text-slate-500">
            Aún no hay puntos registrados en esta parcela.
          </p>
        ) : (
          <div className="max-h-64 overflow-y-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="sticky top-0 bg-slate-50 text-slate-500 dark:bg-slate-950">
                <tr>
                  <th className="px-1.5 py-1">Lat</th>
                  <th className="px-1.5 py-1">Lon</th>
                  <th className="px-1.5 py-1 text-right">Elev. (m)</th>
                  {canEdit && <th className="w-6 px-1 py-1" />}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono dark:divide-slate-800">
                {points.slice(0, 100).map((pt) => (
                  <tr key={pt.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                    <td className="px-1.5 py-1">{pt.lat.toFixed(5)}</td>
                    <td className="px-1.5 py-1">{pt.lon.toFixed(5)}</td>
                    <td className="px-1.5 py-1 text-right font-semibold">
                      {pt.elevation_m.toFixed(2)}
                    </td>
                    {canEdit && (
                      <td className="px-1 py-1 text-right">
                        <button
                          type="button"
                          onClick={() => handleDeletePoint(pt.id)}
                          className="text-slate-400 hover:text-red-600"
                          title="Eliminar punto"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
            {points.length > 100 && (
              <p className="mt-1 text-center text-[10px] text-slate-400">
                Mostrando los primeros 100 de {points.length} puntos.
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
