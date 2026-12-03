import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, History, Plus, Sprout, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import type {
  Parcel,
  ParcelAgronomySummary,
  ParcelHistoryEntry,
  SoilTexture,
  SurfaceCondition,
  TillageType,
} from "../../types/api";

interface AgronomyPanelProps {
  parcel: Parcel | null;
  canEdit: boolean;
}

const TEXTURE_LABELS: Record<SoilTexture, string> = {
  arenoso: "Arenoso (HSG A)",
  franco_arenoso: "Franco arenoso (HSG A)",
  franco: "Franco (HSG B)",
  limoso: "Limoso (HSG B)",
  franco_limoso: "Franco limoso (HSG B)",
  franco_arcilloso: "Franco arcilloso (HSG C)",
  arcillo_limoso: "Arcillo limoso (HSG D)",
  arcilloso: "Arcilloso (HSG D)",
};

const SURFACE_LABELS: Record<SurfaceCondition, string> = {
  vegetacion: "Vegetación / cultivo",
  suelo_desnudo: "Suelo desnudo / barbecho",
  rastrojo: "Rastrojo / residuo",
  pastizal: "Pastizal",
  caminos: "Caminos / terracería",
  otra: "Otra superficie",
};

export function AgronomyPanel({ parcel, canEdit }: AgronomyPanelProps) {
  const [summary, setSummary] = useState<ParcelAgronomySummary | null>(null);
  const [history, setHistory] = useState<ParcelHistoryEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Form suelo
  const [texture, setTexture] = useState<SoilTexture>("franco_arcilloso");
  const [soilFraction, setSoilFraction] = useState("1.0");

  // Form cobertura
  const [cropType, setCropType] = useState("Maíz grano");
  const [surfaceCond, setSurfaceCond] = useState<SurfaceCondition>("vegetacion");
  const [vegPct, setVegPct] = useState("75");
  const [coverFraction, setCoverFraction] = useState("1.0");

  // Form prácticas
  const [tillage, setTillage] = useState<TillageType>("convencional");
  const [terraces, setTerraces] = useState(false);
  const [contour, setContour] = useState(false);
  const [savingPrac, setSavingPrac] = useState(false);

  const loadAll = useCallback(async (parcelId: string) => {
    setLoading(true);
    setError(null);
    try {
      const [ag, hist] = await Promise.all([
        api.getParcelAgronomy(parcelId),
        api.listParcelHistory(parcelId),
      ]);
      setSummary(ag);
      setHistory(hist);
      if (ag.practice) {
        setTillage(ag.practice.tillage_type);
        setTerraces(ag.practice.has_terraces);
        setContour(ag.practice.contour_farming);
      } else {
        setTillage("convencional");
        setTerraces(false);
        setContour(false);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al cargar datos agrícolas.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (parcel) {
      void loadAll(parcel.id);
    } else {
      setSummary(null);
      setHistory([]);
    }
  }, [parcel, loadAll]);

  if (!parcel) {
    return (
      <div className="flex h-full flex-col items-center justify-center p-6 text-center text-xs text-slate-500">
        <Sprout className="mb-2 h-8 w-8 opacity-40" />
        Selecciona una parcela para gestionar suelo, cultivo, prácticas y Número de Curva (CN).
      </div>
    );
  }

  const handleAddSoil = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.addSoil(parcel.id, {
        texture,
        area_fraction: Number(soilFraction),
      });
      await loadAll(parcel.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo agregar el suelo.");
    }
  };

  const handleAddCover = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.addLandCover(parcel.id, {
        crop_type: cropType,
        surface_condition: surfaceCond,
        vegetation_cover_pct: Number(vegPct),
        area_fraction: Number(coverFraction),
      });
      await loadAll(parcel.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo agregar la cobertura.");
    }
  };

  const handleSavePractices = async (e: FormEvent) => {
    e.preventDefault();
    setSavingPrac(true);
    setError(null);
    try {
      await api.upsertPractices(parcel.id, {
        tillage_type: tillage,
        has_terraces: terraces,
        contour_farming: contour,
      });
      await loadAll(parcel.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudieron guardar las prácticas.");
    } finally {
      setSavingPrac(false);
    }
  };

  return (
    <div className="flex h-full flex-col gap-3.5 overflow-y-auto p-4 text-xs">
      {/* Tarjeta resumen HSG + CN compuesto */}
      {summary && (
        <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
              Parámetros hidrológicos (NRCS TR-55)
            </h3>
            <span className="rounded bg-brand-50 px-2 py-0.5 text-[10px] font-semibold text-brand-700 dark:bg-brand-900/40 dark:text-teal-300">
              AMC II
            </span>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div className="rounded bg-slate-50 p-2 text-center dark:bg-slate-950">
              <div className="text-[10px] text-slate-500">CN Compuesto</div>
              <div className="text-lg font-extrabold text-brand-700 dark:text-teal-400">
                {summary.composite_cn.toFixed(1)}
              </div>
            </div>
            <div className="rounded bg-slate-50 p-2 text-center dark:bg-slate-950">
              <div className="text-[10px] text-slate-500">HSG Dominante</div>
              <div className="text-lg font-extrabold text-slate-800 dark:text-slate-100">
                {summary.dominant_hsg}
              </div>
            </div>
            <div className="rounded bg-slate-50 p-2 text-center dark:bg-slate-950">
              <div className="text-[10px] text-slate-500">Práctica</div>
              <div className="mt-1 text-xs font-bold capitalize text-slate-700 dark:text-slate-200">
                {summary.practice_key}
              </div>
            </div>
          </div>

          {summary.warnings.length > 0 && (
            <div className="mt-2 space-y-1 rounded bg-amber-50 p-2 text-[10px] text-amber-900 dark:bg-amber-950/50 dark:text-amber-200">
              {summary.warnings.map((w, idx) => (
                <div key={idx} className="flex items-start gap-1">
                  <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                  <span>{w}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {error && (
        <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
          {error}
        </div>
      )}

      {loading && <div className="text-center text-slate-400">Cargando agronomía...</div>}

      {/* Suelos */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-2 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
          Suelo y textura ({summary?.soils.length ?? 0})
        </h3>
        <div className="space-y-1.5">
          {summary?.soils.map((s) => (
            <div
              key={s.id}
              className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5 dark:border-slate-800 dark:bg-slate-950"
            >
              <div>
                <div className="font-semibold capitalize">
                  {s.texture.replace("_", " ")} · HSG {s.hsg_group}
                </div>
                <div className="text-[10px] text-slate-500">
                  Infil. {s.infiltration_rate_mm_h} mm/h · Perm. {s.permeability_cm_h} cm/h · Frac.{" "}
                  {(s.area_fraction * 100).toFixed(0)}%
                </div>
              </div>
              {canEdit && (
                <button
                  type="button"
                  onClick={() =>
                    void api
                      .deleteSoil(parcel.id, s.id)
                      .then(() => loadAll(parcel.id))
                      .catch((err) =>
                        setError(err instanceof Error ? err.message : "No se pudo eliminar el suelo."),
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

        {canEdit && (
          <form onSubmit={handleAddSoil} className="mt-2.5 grid grid-cols-[1fr_76px_32px] gap-1.5">
            <select
              value={texture}
              onChange={(e) => setTexture(e.target.value as SoilTexture)}
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              {(Object.keys(TEXTURE_LABELS) as SoilTexture[]).map((t) => (
                <option key={t} value={t}>
                  {TEXTURE_LABELS[t]}
                </option>
              ))}
            </select>
            <input
              type="number"
              step="0.05"
              min="0.05"
              max="1"
              value={soilFraction}
              onChange={(e) => setSoilFraction(e.target.value)}
              title="Fracción de área (0–1)"
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              className="flex items-center justify-center rounded bg-brand-600 text-white hover:bg-brand-700"
              title="Agregar suelo"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </form>
        )}
      </div>

      {/* Cobertura y Cultivos */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-2 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
          Cultivo y cobertura ({summary?.land_covers.length ?? 0})
        </h3>
        <div className="space-y-1.5">
          {summary?.land_covers.map((c) => (
            <div
              key={c.id}
              className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5 dark:border-slate-800 dark:bg-slate-950"
            >
              <div>
                <div className="font-semibold">
                  {c.crop_type} ·{" "}
                  <span className="text-brand-700 dark:text-teal-400">CN {c.resolved_cn}</span>
                </div>
                <div className="text-[10px] text-slate-500">
                  {SURFACE_LABELS[c.surface_condition]} · Cob. {c.vegetation_cover_pct}% · Frac.{" "}
                  {(c.area_fraction * 100).toFixed(0)}%
                </div>
              </div>
              {canEdit && (
                <button
                  type="button"
                  onClick={() =>
                    void api
                      .deleteLandCover(parcel.id, c.id)
                      .then(() => loadAll(parcel.id))
                      .catch((err) =>
                        setError(
                          err instanceof Error ? err.message : "No se pudo eliminar la cobertura.",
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

        {canEdit && (
          <form onSubmit={handleAddCover} className="mt-2.5 space-y-1.5">
            <div className="grid grid-cols-2 gap-1.5">
              <input
                value={cropType}
                onChange={(e) => setCropType(e.target.value)}
                required
                placeholder="Cultivo (ej. Maíz)"
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
              <select
                value={surfaceCond}
                onChange={(e) => setSurfaceCond(e.target.value as SurfaceCondition)}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              >
                {(Object.keys(SURFACE_LABELS) as SurfaceCondition[]).map((sc) => (
                  <option key={sc} value={sc}>
                    {SURFACE_LABELS[sc]}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-[1fr_1fr_auto] gap-1.5">
              <input
                type="number"
                min="0"
                max="100"
                value={vegPct}
                onChange={(e) => setVegPct(e.target.value)}
                placeholder="Cob. %"
                title="Porcentaje de cobertura vegetal"
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
              <input
                type="number"
                step="0.05"
                min="0.05"
                max="1"
                value={coverFraction}
                onChange={(e) => setCoverFraction(e.target.value)}
                placeholder="Fracción"
                title="Fracción de área (0–1)"
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-1 rounded bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-brand-700"
              >
                <Plus className="h-3.5 w-3.5" />
                Agregar
              </button>
            </div>
          </form>
        )}
      </div>

      {/* Prácticas agrícolas */}
      <form
        onSubmit={handleSavePractices}
        className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h3 className="mb-2 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
          Prácticas agrícolas
        </h3>
        <div className="space-y-2">
          <select
            disabled={!canEdit}
            value={tillage}
            onChange={(e) => setTillage(e.target.value as TillageType)}
            className="w-full rounded border border-slate-300 bg-white px-2 py-1.5 text-xs disabled:opacity-60 dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="convencional">Labranza convencional</option>
            <option value="conservacion">Labranza de conservación</option>
            <option value="cero_labranza">Cero labranza / siembra directa</option>
          </select>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              disabled={!canEdit}
              checked={contour}
              onChange={(e) => setContour(e.target.checked)}
              className="accent-brand-600"
            />
            <span>Surcos en contorno (curvas de nivel)</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              disabled={!canEdit}
              checked={terraces}
              onChange={(e) => setTerraces(e.target.checked)}
              className="accent-brand-600"
            />
            <span>Terrazas agrícolas</span>
          </label>
          {canEdit && (
            <button
              type="submit"
              disabled={savingPrac}
              className="w-full rounded bg-brand-600 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              {savingPrac ? "Guardando..." : "Actualizar prácticas y recalcular CN"}
            </button>
          )}
        </div>
      </form>

      {/* Historial de modificaciones */}
      <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-2 flex items-center gap-1.5 font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
          <History className="h-3.5 w-3.5 text-brand-600" />
          Historial de cambios ({history.length})
        </h3>
        {history.length === 0 ? (
          <p className="text-[11px] text-slate-500">Sin modificaciones registradas aún.</p>
        ) : (
          <div className="max-h-48 space-y-1.5 overflow-y-auto">
            {history.slice(0, 20).map((h) => (
              <div
                key={h.id}
                className="rounded border border-slate-100 bg-slate-50 p-2 text-[10px] dark:border-slate-800 dark:bg-slate-950"
              >
                <div className="flex justify-between font-semibold">
                  <span>
                    {h.user_name ?? "Sistema"} · {h.entity_type} ({h.field_name})
                  </span>
                  <span className="font-mono text-slate-400">
                    {new Date(h.changed_at).toLocaleDateString("es-MX")}
                  </span>
                </div>
                <div className="mt-0.5 truncate font-mono text-[9px] text-slate-500">
                  {JSON.stringify(h.old_value)} → {JSON.stringify(h.new_value)}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
