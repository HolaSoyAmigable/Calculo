import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Activity,
  BarChart3,
  Box,
  CloudRain,
  Droplets,
  FileUp,
  LogOut,
  Map,
  MapPin,
  Moon,
  Mountain,
  Search,
  Shield,
  ShieldAlert,
  Sprout,
  Sun,
} from "lucide-react";
import { api } from "../api/client";
import { AdminPanel } from "../components/admin/AdminPanel";
import { AgronomyPanel } from "../components/agronomy/AgronomyPanel";
import { ValidationCardModal } from "../components/cards/ValidationCardModal";
import { OriginBadge } from "../components/common/OriginBadge";
import { ParcelMap2D } from "../components/map2d/ParcelMap2D";
import { ParcelInspector } from "../components/parcels/ParcelInspector";
import { RainfallPanel } from "../components/rainfall/RainfallPanel";
import { CompareReportsView } from "../components/reports/CompareReportsView";
import { RiskPanel } from "../components/risk/RiskPanel";
import { SimulationPanel } from "../components/simulation/SimulationPanel";
import { TerrainPanel } from "../components/terrain/TerrainPanel";
import { TerrainViewer3D } from "../components/viewer3d/TerrainViewer3D";
import { useAuthStore } from "../store/useAuthStore";
import type {
  DEMInfo,
  DEMMesh,
  ElevationPoint,
  GeoJSONPolygon,
  HydrologyNetwork,
  Parcel,
  RiskSummary,
  SimOverlayLayer,
  SimulationOut,
  TerrainLayerType,
} from "../types/api";

type ActiveTab = "workspace" | "compare_reports" | "admin";
type ViewMode = "2d" | "3d";
type RightTab = "parcel" | "terrain" | "agronomy" | "rainfall" | "simulation" | "risk";

export function WorkspacePage() {
  const { user, refreshToken, darkMode, toggleDarkMode, clearSession } = useAuthStore();
  const [activeTab, setActiveTab] = useState<ActiveTab>("workspace");
  const [viewMode, setViewMode] = useState<ViewMode>("2d");
  const [rightTab, setRightTab] = useState<RightTab>("parcel");
  const [engineLabel, setEngineLabel] = useState("Motor de simulación v1.0.0");

  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [selectedParcelId, setSelectedParcelId] = useState<string | null>(null);
  const [points, setPoints] = useState<ElevationPoint[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [bannerError, setBannerError] = useState<string | null>(null);

  // Estado Fase 2 y 4: DEMs, malla 3D, hidrología espacial y overlay 2D
  const [dems, setDems] = useState<DEMInfo[]>([]);
  const [selectedDemId, setSelectedDemId] = useState<string | null>(null);
  const [demMesh, setDemMesh] = useState<DEMMesh | null>(null);
  const [hydrology, setHydrology] = useState<HydrologyNetwork | null>(null);
  const [showFlowRoutes, setShowFlowRoutes] = useState(true);
  const [loadingMesh, setLoadingMesh] = useState(false);
  const [activeLayer, setActiveLayer] = useState<TerrainLayerType>("elevation");
  const [layerOpacity, setLayerOpacity] = useState(0.75);
  const [overlayBlobUrl, setOverlayBlobUrl] = useState<string | null>(null);

  // Estado Fase 5 y 6: Simulaciones, riesgo y tarjeta Validación #N
  const [simulations, setSimulations] = useState<SimulationOut[]>([]);
  const [selectedSimId, setSelectedSimId] = useState<string | null>(null);
  const [simOverlayLayer, setSimOverlayLayer] = useState<SimOverlayLayer>("none");
  const [simOverlayUrl, setSimOverlayUrl] = useState<string | null>(null);
  const [riskSummary, setRiskSummary] = useState<RiskSummary | null>(null);
  const [validationCardSim, setValidationCardSim] = useState<SimulationOut | null>(null);

  // Modal de guardado tras dibujar polígono
  const [pendingPolygon, setPendingPolygon] = useState<GeoJSONPolygon | null>(null);
  const [newParcelName, setNewParcelName] = useState("");
  const [newParcelDesc, setNewParcelDesc] = useState("");
  const [savingNewParcel, setSavingNewParcel] = useState(false);

  const canCrudParcels = Boolean(user?.role.permissions.crud_parcels);
  const canRegisterAgRain = Boolean(user?.role.permissions.register_ag_rain);
  const canProcessDem = Boolean(user?.role.permissions.process_dem_simulate);
  const isAdmin = user?.role.name === "admin";
  const isProductor = user?.role.name === "productor";

  const loadParcels = useCallback(async () => {
    setLoading(true);
    setBannerError(null);
    try {
      const list = await api.listParcels();
      setParcels(list);
      setSelectedParcelId((prev) => {
        if (prev && list.some((p) => p.id === prev)) return prev;
        return list[0]?.id ?? null;
      });
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : "No se pudieron cargar las parcelas.");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadPoints = useCallback(async (parcelId: string | null) => {
    if (!parcelId) {
      setPoints([]);
      return;
    }
    try {
      const pts = await api.listPoints(parcelId);
      setPoints(pts);
    } catch {
      setPoints([]);
    }
  }, []);

  const loadDems = useCallback(async (parcelId: string | null, preferredDemId?: string) => {
    if (!parcelId) {
      setDems([]);
      setSelectedDemId(null);
      return;
    }
    try {
      const list = await api.listParcelDems(parcelId);
      setDems(list);
      setSelectedDemId((prev) => {
        if (preferredDemId && list.some((d) => d.id === preferredDemId)) return preferredDemId;
        if (prev && list.some((d) => d.id === prev)) return prev;
        return list[0]?.id ?? null;
      });
    } catch {
      setDems([]);
      setSelectedDemId(null);
    }
  }, []);

  const loadSimulations = useCallback(async (parcelId: string | null, preferredId?: string) => {
    if (!parcelId) {
      setSimulations([]);
      setSelectedSimId(null);
      return;
    }
    try {
      const list = await api.listSimulations(parcelId);
      setSimulations(list);
      setSelectedSimId((prev) => {
        if (preferredId && list.some((s) => s.id === preferredId)) return preferredId;
        if (prev && list.some((s) => s.id === prev)) return prev;
        return list[0]?.id ?? null;
      });
    } catch {
      setSimulations([]);
      setSelectedSimId(null);
    }
  }, []);

  useEffect(() => {
    void api.health().then((h) => setEngineLabel(h.engine_display_name)).catch(() => {});
    void loadParcels();
  }, [loadParcels]);

  useEffect(() => {
    setValidationCardSim(null);
    void loadPoints(selectedParcelId);
    void loadDems(selectedParcelId);
    void loadSimulations(selectedParcelId);
  }, [selectedParcelId, loadPoints, loadDems, loadSimulations]);

  // Cargar malla 3D e hidrología espacial al seleccionar DEM
  useEffect(() => {
    if (!selectedDemId) {
      setDemMesh(null);
      setHydrology(null);
      return;
    }
    let cancelled = false;
    setLoadingMesh(true);
    void api
      .getDemMesh(selectedDemId)
      .then((mesh) => {
        if (!cancelled) setDemMesh(mesh);
      })
      .catch(() => {
        if (!cancelled) setDemMesh(null);
      })
      .finally(() => {
        if (!cancelled) setLoadingMesh(false);
      });

    void api
      .getDemHydrology(selectedDemId)
      .then((net) => {
        if (!cancelled) setHydrology(net);
      })
      .catch(() => {
        if (!cancelled) setHydrology(null);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedDemId]);

  // Cargar overlay PNG autenticado para superposición en mapa 2D
  useEffect(() => {
    let activeUrl: string | null = null;
    if (!selectedDemId || activeLayer === "none") {
      setOverlayBlobUrl(null);
      return;
    }
    let cancelled = false;
    void api
      .fetchDemOverlayBlobUrl(selectedDemId, activeLayer)
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        activeUrl = url;
        setOverlayBlobUrl(url);
      })
      .catch(() => {
        if (!cancelled) setOverlayBlobUrl(null);
      });

    return () => {
      cancelled = true;
      if (activeUrl) URL.revokeObjectURL(activeUrl);
    };
  }, [selectedDemId, activeLayer, hydrology]);

  // Cargar resumen de riesgo al seleccionar simulación
  useEffect(() => {
    if (!selectedSimId) {
      setRiskSummary(null);
      return;
    }
    let cancelled = false;
    void api
      .getSimulationRisk(selectedSimId)
      .then((r) => {
        if (!cancelled) setRiskSummary(r);
      })
      .catch(() => {
        if (!cancelled) setRiskSummary(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedSimId]);

  // Cargar overlay PNG de simulación si está activo
  useEffect(() => {
    let activeUrl: string | null = null;
    if (!selectedSimId || simOverlayLayer === "none") {
      setSimOverlayUrl(null);
      return;
    }
    let cancelled = false;
    void api
      .fetchSimulationOverlayBlobUrl(selectedSimId, simOverlayLayer)
      .then((url) => {
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        activeUrl = url;
        setSimOverlayUrl(url);
      })
      .catch(() => {
        if (!cancelled) setSimOverlayUrl(null);
      });
    return () => {
      cancelled = true;
      if (activeUrl) URL.revokeObjectURL(activeUrl);
    };
  }, [selectedSimId, simOverlayLayer, riskSummary]);

  const handleLogout = async () => {
    if (refreshToken) {
      try {
        await api.logout(refreshToken);
      } catch {
        // continuar cierre local
      }
    }
    clearSession();
  };

  const handleConfirmDrawnParcel = async (e: FormEvent) => {
    e.preventDefault();
    if (!pendingPolygon) return;
    setSavingNewParcel(true);
    setBannerError(null);
    try {
      const created = await api.createParcel({
        name: newParcelName,
        description: newParcelDesc || undefined,
        geometry: pendingPolygon,
      });
      setPendingPolygon(null);
      setNewParcelName("");
      setNewParcelDesc("");
      setParcels((prev) => [created, ...prev]);
      setSelectedParcelId(created.id);
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : "Error al guardar la parcela.");
    } finally {
      setSavingNewParcel(false);
    }
  };

  const handleImportPolygonFile = async (file: File | undefined) => {
    if (!file) return;
    setBannerError(null);
    try {
      const created = await api.importParcelPolygon(file);
      setParcels((prev) => [created, ...prev]);
      setSelectedParcelId(created.id);
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : "No se pudo importar el polígono.");
    }
  };

  const filteredParcels = parcels.filter((p) =>
    p.name.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const selectedParcel = parcels.find((p) => p.id === selectedParcelId) ?? null;
  const selectedDem = dems.find((d) => d.id === selectedDemId) ?? null;
  const selectedSimulation = simulations.find((s) => s.id === selectedSimId) ?? null;

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-100 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* Barra superior */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-white">
            <Droplets className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-bold leading-tight">HidroAgro</div>
            <div className="text-[10px] text-slate-500">
              Escurrimiento Superficial · Mapa 2D y Relieve 3D
            </div>
          </div>

          <nav className="ml-5 flex items-center gap-1">
            <button
              type="button"
              onClick={() => setActiveTab("workspace")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === "workspace"
                  ? "bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-teal-300"
                  : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              <Map className="h-3.5 w-3.5" />
              Espacio de análisis
            </button>

            <button
              type="button"
              onClick={() => setActiveTab("compare_reports")}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                activeTab === "compare_reports"
                  ? "bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-teal-300"
                  : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              <BarChart3 className="h-3.5 w-3.5" />
              Comparar y Reportes
            </button>

            {isAdmin && (
              <button
                type="button"
                onClick={() => setActiveTab("admin")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === "admin"
                    ? "bg-brand-50 text-brand-700 dark:bg-brand-900/40 dark:text-teal-300"
                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                }`}
              >
                <Shield className="h-3.5 w-3.5" />
                Administración
              </button>
            )}
          </nav>
        </div>

        <div className="flex items-center gap-3">
          {/* Alternancia 2D <-> 3D en barra superior cuando está en espacio de análisis */}
          {activeTab === "workspace" && (
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-700 dark:bg-slate-800">
              <button
                type="button"
                onClick={() => setViewMode("2d")}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-semibold transition ${
                  viewMode === "2d"
                    ? "bg-white text-brand-700 shadow-sm dark:bg-slate-900 dark:text-teal-300"
                    : "text-slate-600 dark:text-slate-300"
                }`}
              >
                <Map className="h-3.5 w-3.5" />
                Mapa 2D
              </button>
              <button
                type="button"
                onClick={() => {
                  setViewMode("3d");
                  setRightTab("terrain");
                }}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-semibold transition ${
                  viewMode === "3d"
                    ? "bg-white text-brand-700 shadow-sm dark:bg-slate-900 dark:text-teal-300"
                    : "text-slate-600 dark:text-slate-300"
                }`}
              >
                <Box className="h-3.5 w-3.5" />
                Terreno 3D
              </button>
            </div>
          )}

          <div className="hidden text-right sm:block">
            <div className="text-xs font-semibold">{user?.full_name}</div>
            <div className="text-[10px] text-brand-700 dark:text-teal-400">
              {user?.role.display_name}
            </div>
          </div>
          <button
            type="button"
            onClick={toggleDarkMode}
            className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            title="Cambiar modo claro/oscuro"
          >
            {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5" />
            Salir
          </button>
        </div>
      </header>

      {bannerError && (
        <div className="bg-red-600 px-4 py-1.5 text-xs font-medium text-white">{bannerError}</div>
      )}

      {activeTab === "admin" && isAdmin ? (
        <main className="flex-1 overflow-hidden">
          <AdminPanel />
        </main>
      ) : activeTab === "compare_reports" ? (
        <main className="flex-1 overflow-hidden">
          <CompareReportsView
            parcel={selectedParcel}
            dem={selectedDem}
            simulations={simulations}
            canSimulate={canProcessDem}
            onSimulationsChanged={() => void loadSimulations(selectedParcelId)}
          />
        </main>
      ) : (
        <main className="grid flex-1 grid-cols-1 overflow-hidden lg:grid-cols-[280px_1fr_360px]">
          {/* Barra lateral izquierda: parcelas */}
          <aside className="flex flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
            <div className="border-b border-slate-200 p-3 dark:border-slate-800">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-xs font-bold uppercase tracking-wide text-slate-600 dark:text-slate-300">
                  {isProductor ? "Mis parcelas" : `Parcelas (${parcels.length})`}
                </h2>
                {canCrudParcels && (
                  <label className="inline-flex cursor-pointer items-center gap-1 rounded bg-slate-100 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-brand-50 hover:text-brand-700 dark:bg-slate-800 dark:text-slate-200">
                    <FileUp className="h-3 w-3" />
                    Importar
                    <input
                      type="file"
                      accept=".geojson,.json,.zip,.kml"
                      className="hidden"
                      onChange={(e) => {
                        void handleImportPolygonFile(e.target.files?.[0]);
                        e.target.value = "";
                      }}
                    />
                  </label>
                )}
              </div>
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Buscar parcela..."
                  className="w-full rounded-md border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-2 text-xs focus:border-brand-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
            </div>

            <div className="flex-1 space-y-2 overflow-y-auto p-3">
              {loading ? (
                <p className="text-center text-xs text-slate-500">Cargando parcelas...</p>
              ) : filteredParcels.length === 0 ? (
                <p className="text-center text-xs text-slate-500">No se encontraron parcelas.</p>
              ) : (
                filteredParcels.map((p) => {
                  const active = p.id === selectedParcelId;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => setSelectedParcelId(p.id)}
                      className={`w-full rounded-lg border p-3 text-left transition ${
                        active
                          ? "border-brand-600 bg-brand-50/70 shadow-sm dark:border-teal-500 dark:bg-brand-900/25"
                          : "border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950/60 dark:hover:border-slate-700"
                      }`}
                    >
                      <div className="text-xs font-bold leading-snug">{p.name}</div>
                      <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                        <span className="font-semibold text-brand-700 dark:text-teal-400">
                          {p.area_ha.toFixed(2)} ha
                        </span>
                        <span>{p.points_count} pts</span>
                      </div>
                      <div className="mt-1.5">
                        <OriginBadge origin={p.data_origin} />
                      </div>
                    </button>
                  );
                })
              )}
            </div>

            {isProductor && (
              <div className="border-t border-slate-200 bg-teal-50/70 p-3 text-[11px] text-teal-950 dark:border-slate-800 dark:bg-teal-950/40 dark:text-teal-200">
                <div className="font-bold">Alertas para el Productor</div>
                {riskSummary && riskSummary.producer_alerts.length > 0 ? (
                  <ul className="mt-1 list-disc space-y-1 pl-4 text-[10px]">
                    {riskSummary.producer_alerts.slice(0, 3).map((al, i) => (
                      <li key={i}>{al}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-[10px]">
                    Visualizas únicamente tus parcelas asignadas, su relieve 3D y sus resultados
                    estimados de escurrimiento.
                  </p>
                )}
              </div>
            )}
          </aside>

          {/* Lienzo central: Mapa 2D <-> Terreno 3D */}
          <section className="relative h-[55vh] p-2 lg:h-auto">
            {viewMode === "2d" ? (
              <ParcelMap2D
                parcels={parcels}
                selectedParcelId={selectedParcelId}
                points={points}
                activeDem={selectedDem}
                activeLayer={activeLayer}
                simOverlayLayer={simOverlayUrl ? simOverlayLayer : "none"}
                riskSummary={riskSummary}
                overlayUrl={simOverlayLayer !== "none" && simOverlayUrl ? simOverlayUrl : overlayBlobUrl}
                overlayOpacity={layerOpacity}
                hydrology={hydrology}
                showFlowRoutes={showFlowRoutes}
                canDraw={canCrudParcels}
                engineLabel={engineLabel}
                onSelectParcel={setSelectedParcelId}
                onPolygonCreated={(poly) => {
                  setPendingPolygon(poly);
                  setNewParcelName("");
                  setNewParcelDesc("");
                }}
              />
            ) : (
              <TerrainViewer3D
                mesh={demMesh}
                activeLayer={activeLayer}
                hydrology={hydrology}
                risk={riskSummary}
                riskOverlayMode={
                  simOverlayLayer === "flood_risk" || simOverlayLayer === "erosion_index"
                    ? simOverlayLayer
                    : "none"
                }
                showFlowRoutes={showFlowRoutes}
                loading={loadingMesh}
              />
            )}
          </section>

          {/* Panel derecho con pestañas: Parcela | Terreno | Suelo/CN | Lluvia | Simular | Riesgo */}
          <aside className="flex flex-col overflow-hidden border-l border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950/70">
            <div className="grid shrink-0 grid-cols-6 border-b border-slate-200 bg-white text-[10px] font-semibold dark:border-slate-800 dark:bg-slate-900">
              <button
                type="button"
                onClick={() => setRightTab("parcel")}
                className={`flex flex-col items-center justify-center gap-0.5 border-b-2 py-2 transition ${
                  rightTab === "parcel"
                    ? "border-brand-600 text-brand-700 dark:text-teal-300"
                    : "border-transparent text-slate-500 hover:text-slate-700 dark:text-slate-400"
                }`}
              >
                <MapPin className="h-3.5 w-3.5" />
                Parcela
              </button>
              <button
                type="button"
                onClick={() => setRightTab("terrain")}
                className={`flex flex-col items-center justify-center gap-0.5 border-b-2 py-2 transition ${
                  rightTab === "terrain"
                    ? "border-brand-600 text-brand-700 dark:text-teal-300"
                    : "border-transparent text-slate-500 hover:text-slate-700 dark:text-slate-400"
                }`}
              >
                <Mountain className="h-3.5 w-3.5" />
                Terreno
              </button>
              <button
                type="button"
                onClick={() => setRightTab("agronomy")}
                className={`flex flex-col items-center justify-center gap-0.5 border-b-2 py-2 transition ${
                  rightTab === "agronomy"
                    ? "border-brand-600 text-brand-700 dark:text-teal-300"
                    : "border-transparent text-slate-500 hover:text-slate-700 dark:text-slate-400"
                }`}
              >
                <Sprout className="h-3.5 w-3.5" />
                Suelo
              </button>
              <button
                type="button"
                onClick={() => setRightTab("rainfall")}
                className={`flex flex-col items-center justify-center gap-0.5 border-b-2 py-2 transition ${
                  rightTab === "rainfall"
                    ? "border-brand-600 text-brand-700 dark:text-teal-300"
                    : "border-transparent text-slate-500 hover:text-slate-700 dark:text-slate-400"
                }`}
              >
                <CloudRain className="h-3.5 w-3.5" />
                Lluvia
              </button>
              <button
                type="button"
                onClick={() => setRightTab("simulation")}
                className={`flex flex-col items-center justify-center gap-0.5 border-b-2 py-2 transition ${
                  rightTab === "simulation"
                    ? "border-brand-600 text-brand-700 dark:text-teal-300"
                    : "border-transparent text-slate-500 hover:text-slate-700 dark:text-slate-400"
                }`}
              >
                <Activity className="h-3.5 w-3.5" />
                Simular
              </button>
              <button
                type="button"
                onClick={() => setRightTab("risk")}
                className={`flex flex-col items-center justify-center gap-0.5 border-b-2 py-2 transition ${
                  rightTab === "risk"
                    ? "border-brand-600 text-brand-700 dark:text-teal-300"
                    : "border-transparent text-slate-500 hover:text-slate-700 dark:text-slate-400"
                }`}
              >
                <ShieldAlert className="h-3.5 w-3.5" />
                Riesgo
              </button>
            </div>

            <div className="flex-1 overflow-hidden">
              {rightTab === "parcel" && (
                <ParcelInspector
                  parcel={selectedParcel}
                  points={points}
                  canEdit={canCrudParcels}
                  onParcelUpdated={(updated) =>
                    setParcels((prev) => prev.map((p) => (p.id === updated.id ? updated : p)))
                  }
                  onParcelDeleted={(deletedId) => {
                    const remaining = parcels.filter((p) => p.id !== deletedId);
                    setParcels(remaining);
                    setSelectedParcelId((curr) =>
                      curr === deletedId ? (remaining[0]?.id ?? null) : curr,
                    );
                  }}
                  onPointsChanged={() => {
                    void loadPoints(selectedParcelId);
                    void loadParcels();
                  }}
                />
              )}
              {rightTab === "terrain" && (
                <TerrainPanel
                  parcel={selectedParcel}
                  dems={dems}
                  selectedDemId={selectedDemId}
                  hydrology={hydrology}
                  activeLayer={activeLayer}
                  layerOpacity={layerOpacity}
                  showFlowRoutes={showFlowRoutes}
                  canProcessDem={canProcessDem}
                  onSelectDem={setSelectedDemId}
                  onChangeLayer={setActiveLayer}
                  onChangeOpacity={setLayerOpacity}
                  onToggleFlowRoutes={setShowFlowRoutes}
                  onDemsChanged={(newId) => {
                    void loadDems(selectedParcelId, newId);
                  }}
                  onHydrologyUpdated={(net) => setHydrology(net)}
                />
              )}
              {rightTab === "agronomy" && (
                <AgronomyPanel parcel={selectedParcel} canEdit={canRegisterAgRain} />
              )}
              {rightTab === "rainfall" && (
                <RainfallPanel parcel={selectedParcel} canEdit={canRegisterAgRain} />
              )}
              {rightTab === "simulation" && (
                <SimulationPanel
                  parcel={selectedParcel}
                  dem={selectedDem}
                  simulations={simulations}
                  selectedSimId={selectedSimId}
                  simOverlayLayer={simOverlayLayer}
                  canSimulate={canProcessDem}
                  onSelectSim={setSelectedSimId}
                  onChangeSimOverlay={setSimOverlayLayer}
                  onOpenValidationCard={(sim) => setValidationCardSim(sim)}
                  onSimulationsChanged={(newId) => {
                    void loadSimulations(selectedParcelId, newId);
                  }}
                />
              )}
              {rightTab === "risk" && (
                <RiskPanel
                  simulation={selectedSimulation}
                  risk={riskSummary}
                  simOverlayLayer={simOverlayLayer}
                  canEvaluate={canProcessDem}
                  onChangeSimOverlay={setSimOverlayLayer}
                  onRiskUpdated={(updated) => setRiskSummary(updated)}
                />
              )}
            </div>
          </aside>
        </main>
      )}

      {/* Modal Tarjeta Validación #N */}
      {validationCardSim && selectedParcel && (
        <ValidationCardModal
          simulation={validationCardSim}
          parcelName={selectedParcel.name}
          onClose={() => setValidationCardSim(null)}
        />
      )}

      {/* Modal para nombrar y guardar parcela dibujada */}
      {pendingPolygon && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleConfirmDrawnParcel}
            className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-2xl dark:border-slate-800 dark:bg-slate-900"
          >
            <h3 className="text-base font-bold">Guardar nueva parcela</h3>
            <p className="mt-1 text-xs text-slate-500">
              La superficie se calculará automáticamente en la proyección UTM WGS 84
              correspondiente.
            </p>
            <div className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs font-semibold">Nombre de la parcela</label>
                <input
                  required
                  value={newParcelName}
                  onChange={(e) => setNewParcelName(e.target.value)}
                  placeholder="Ej. Parcela San Isidro Norte"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">
                  Descripción (opcional)
                </label>
                <textarea
                  rows={2}
                  value={newParcelDesc}
                  onChange={(e) => setNewParcelDesc(e.target.value)}
                  placeholder="Cultivo, referencia de acceso o notas topográficas..."
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPendingPolygon(null)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium dark:border-slate-700"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={savingNewParcel}
                className="rounded-lg bg-brand-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
              >
                {savingNewParcel ? "Calculando y guardando..." : "Guardar parcela"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
