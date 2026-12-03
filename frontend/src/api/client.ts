import { useAuthStore } from "../store/useAuthStore";
import type {
  AgriculturalPractice,
  AMCCondition,
  AuditLogEntry,
  CNLookupEntry,
  CompareScenariosOut,
  DataOrigin,
  DEMInfo,
  DEMMesh,
  DistributionType,
  ElevationPoint,
  GeoJSONPolygon,
  HealthInfo,
  HSGGroup,
  HydrologyNetwork,
  ImportSummary,
  InterpolationMethod,
  LandCover,
  Parcel,
  ParcelAgronomySummary,
  ParcelHistoryEntry,
  RainfallEvent,
  RainfallSummaryBucket,
  ReportFormat,
  ReportOut,
  ReportType,
  RiskPalette,
  RiskSummary,
  RoleName,
  ScenarioType,
  SimulationOut,
  SoilProperty,
  SoilTexture,
  SurfaceCondition,
  TCMethod,
  TillageType,
  TokenResponse,
  User,
  ValidationCardData,
  WeatherStation,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

let refreshInFlight: Promise<string | null> | null = null;

async function tryRefresh(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;

  const { refreshToken, setSession, clearSession } = useAuthStore.getState();
  if (!refreshToken) return null;

  refreshInFlight = (async () => {
    try {
      const resp = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!resp.ok) {
        clearSession();
        return null;
      }
      const data = (await resp.json()) as TokenResponse;
      setSession(data.access_token, data.refresh_token, data.user);
      return data.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

async function fetchBlob(path: string, errorLabel: string, retry = true): Promise<Blob> {
  const { accessToken } = useAuthStore.getState();
  const headers = new Headers();
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  const resp = await fetch(`${API_BASE}${path}`, { headers });
  if (resp.status === 401 && retry) {
    const newToken = await tryRefresh();
    if (newToken) {
      return fetchBlob(path, errorLabel, false);
    }
  }
  if (!resp.ok) throw new ApiError(`${errorLabel} (${resp.status})`, resp.status);
  return resp.blob();
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  retry = true,
): Promise<T> {
  const { accessToken } = useAuthStore.getState();
  const headers = new Headers(options.headers ?? {});

  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (resp.status === 401 && retry && !path.startsWith("/auth/login")) {
    const newToken = await tryRefresh();
    if (newToken) {
      return request<T>(path, options, false);
    }
  }

  if (!resp.ok) {
    let detail = `Error HTTP ${resp.status}`;
    try {
      const errBody = (await resp.json()) as { detail?: string | Array<{ msg: string }> };
      if (typeof errBody.detail === "string") {
        detail = errBody.detail;
      } else if (Array.isArray(errBody.detail)) {
        detail = errBody.detail.map((d) => d.msg).join("; ");
      }
    } catch {
      // ignore json parse error
    }
    throw new ApiError(detail, resp.status);
  }

  if (resp.status === 204) {
    return undefined as T;
  }
  return (await resp.json()) as T;
}

export const api = {
  health: () => request<HealthInfo>("/health", {}, false),

  login: (email: string, password: string) =>
    request<TokenResponse>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password }),
      },
      false,
    ),

  logout: (refreshToken: string) =>
    request<void>("/auth/logout", {
      method: "POST",
      body: JSON.stringify({ refresh_token: refreshToken }),
    }),

  me: () => request<User>("/auth/me"),

  // Parcelas
  listParcels: () => request<Parcel[]>("/parcels"),

  createParcel: (payload: {
    name: string;
    description?: string;
    geometry: GeoJSONPolygon;
    data_origin?: DataOrigin;
  }) =>
    request<Parcel>("/parcels", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateParcel: (
    id: string,
    payload: {
      name?: string;
      description?: string;
      geometry?: GeoJSONPolygon;
    },
  ) =>
    request<Parcel>(`/parcels/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteParcel: (id: string) =>
    request<void>(`/parcels/${id}`, { method: "DELETE" }),

  importParcelPolygon: (file: File, name?: string, dataOrigin: DataOrigin = "measured") => {
    const fd = new FormData();
    fd.append("file", file);
    if (name) fd.append("name", name);
    fd.append("data_origin", dataOrigin);
    return request<Parcel>("/parcels/import-polygon", { method: "POST", body: fd });
  },

  // Puntos de elevación
  listPoints: (parcelId: string) =>
    request<ElevationPoint[]>(`/parcels/${parcelId}/points`),

  addPoint: (
    parcelId: string,
    payload: { lat: number; lon: number; elevation_m: number; data_origin?: DataOrigin },
  ) =>
    request<ElevationPoint>(`/parcels/${parcelId}/points`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deletePoint: (parcelId: string, pointId: string) =>
    request<void>(`/parcels/${parcelId}/points/${pointId}`, { method: "DELETE" }),

  importPoints: (parcelId: string, file: File, dataOrigin: DataOrigin = "measured") => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("data_origin", dataOrigin);
    return request<ImportSummary>(`/parcels/${parcelId}/points/import`, {
      method: "POST",
      body: fd,
    });
  },

  // Administración
  listUsers: () => request<User[]>("/users"),
  createUser: (payload: {
    email: string;
    full_name: string;
    password: string;
    role_name: RoleName;
  }) =>
    request<User>("/users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateUser: (
    id: string,
    payload: { full_name?: string; role_name?: RoleName; is_active?: boolean; password?: string },
  ) =>
    request<User>(`/users/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  listAuditLog: () => request<AuditLogEntry[]>("/audit-log?limit=100"),

  // Terreno y DEM (Fase 2)
  listParcelDems: (parcelId: string) => request<DEMInfo[]>(`/parcels/${parcelId}/dems`),

  interpolateDem: (
    parcelId: string,
    payload: {
      name?: string;
      method: InterpolationMethod;
      resolution_m: number;
      idw_power?: number;
    },
  ) =>
    request<DEMInfo>(`/parcels/${parcelId}/dems/interpolate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadDem: (parcelId: string, file: File, name?: string, dataOrigin: DataOrigin = "measured") => {
    const fd = new FormData();
    fd.append("file", file);
    if (name) fd.append("name", name);
    fd.append("data_origin", dataOrigin);
    return request<DEMInfo>(`/parcels/${parcelId}/dems/upload`, {
      method: "POST",
      body: fd,
    });
  },

  getDemMesh: (demId: string) => request<DEMMesh>(`/dems/${demId}/mesh`),

  processDemHydrology: (
    demId: string,
    payload: {
      preserve_depressions: boolean;
      min_real_depression_depth_m?: number;
      stream_threshold_cells?: number | null;
    },
  ) =>
    request<HydrologyNetwork>(`/dems/${demId}/hydrology/process`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getDemHydrology: (demId: string) => request<HydrologyNetwork>(`/dems/${demId}/hydrology`),

  deleteDem: (demId: string) => request<void>(`/dems/${demId}`, { method: "DELETE" }),

  fetchDemOverlayBlobUrl: async (demId: string, layer: string): Promise<string> => {
    const blob = await fetchBlob(`/dems/${demId}/overlay/${layer}.png`, `No se pudo cargar capa ${layer}`);
    return URL.createObjectURL(blob);
  },

  // Agronomía y CN (Fase 3 - RF-03)
  getParcelAgronomy: (parcelId: string) =>
    request<ParcelAgronomySummary>(`/parcels/${parcelId}/agronomy`),

  addSoil: (
    parcelId: string,
    payload: {
      texture: SoilTexture;
      hsg_group?: HSGGroup;
      infiltration_rate_mm_h?: number;
      permeability_cm_h?: number;
      area_fraction: number;
      notes?: string;
    },
  ) =>
    request<SoilProperty>(`/parcels/${parcelId}/soil`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteSoil: (parcelId: string, soilId: string) =>
    request<void>(`/parcels/${parcelId}/soil/${soilId}`, { method: "DELETE" }),

  addLandCover: (
    parcelId: string,
    payload: {
      crop_type: string;
      surface_condition: SurfaceCondition;
      vegetation_cover_pct: number;
      area_fraction: number;
    },
  ) =>
    request<LandCover>(`/parcels/${parcelId}/land-cover`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteLandCover: (parcelId: string, coverId: string) =>
    request<void>(`/parcels/${parcelId}/land-cover/${coverId}`, { method: "DELETE" }),

  upsertPractices: (
    parcelId: string,
    payload: {
      tillage_type: TillageType;
      has_terraces: boolean;
      contour_farming: boolean;
      notes?: string;
    },
  ) =>
    request<AgriculturalPractice>(`/parcels/${parcelId}/practices`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  listParcelHistory: (parcelId: string) =>
    request<ParcelHistoryEntry[]>(`/parcels/${parcelId}/history`),

  listCnTable: () => request<CNLookupEntry[]>("/cn-table"),
  updateCnEntry: (entryId: number, cn_value: number) =>
    request<CNLookupEntry>(`/cn-table/${entryId}`, {
      method: "PATCH",
      body: JSON.stringify({ cn_value }),
    }),

  // Estaciones y Precipitación (Fase 3 - RF-04)
  listWeatherStations: () => request<WeatherStation[]>("/weather-stations"),
  createWeatherStation: (payload: {
    name: string;
    code: string;
    lat: number;
    lon: number;
    elevation_m: number;
  }) =>
    request<WeatherStation>("/weather-stations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listRainfallEvents: (params?: { parcelId?: string; stationId?: string }) => {
    const qs = new URLSearchParams();
    if (params?.parcelId) qs.set("parcel_id", params.parcelId);
    if (params?.stationId) qs.set("station_id", params.stationId);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<RainfallEvent[]>(`/rainfall-events${suffix}`);
  },

  createRainfallEvent: (payload: {
    station_id?: string | null;
    parcel_id?: string | null;
    name?: string;
    total_depth_mm: number;
    intensity_mm_h?: number;
    duration_min?: number;
    start_time: string;
    end_time: string;
  }) =>
    request<RainfallEvent>("/rainfall-events", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  importRainfallEvents: (
    file: File,
    opts?: { stationId?: string; parcelId?: string },
  ) => {
    const fd = new FormData();
    fd.append("file", file);
    if (opts?.stationId) fd.append("station_id", opts.stationId);
    if (opts?.parcelId) fd.append("parcel_id", opts.parcelId);
    return request<ImportSummary>("/rainfall-events/import", { method: "POST", body: fd });
  },

  getRainfallSummary: (
    groupBy: "day" | "month" | "year",
    opts?: { parcelId?: string; stationId?: string },
  ) => {
    const qs = new URLSearchParams({ group_by: groupBy });
    if (opts?.parcelId) qs.set("parcel_id", opts.parcelId);
    if (opts?.stationId) qs.set("station_id", opts.stationId);
    return request<RainfallSummaryBucket[]>(`/rainfall-events/summary?${qs.toString()}`);
  },

  deleteRainfallEvent: (eventId: string) =>
    request<void>(`/rainfall-events/${eventId}`, { method: "DELETE" }),

  // Simulaciones (Fase 5 - RF-06)
  listSimulations: (parcelId?: string) =>
    request<SimulationOut[]>(parcelId ? `/simulations?parcel_id=${parcelId}` : "/simulations"),

  createSimulation: (payload: {
    parcel_id: string;
    dem_id: string;
    name?: string;
    scenario_type: ScenarioType;
    agricultural_period?: string;
    rainfall_event_id?: string | null;
    return_period_years?: number;
    precipitation_mm?: number;
    duration_min?: number;
    cn_override?: number;
    amc_condition?: AMCCondition;
    lambda_ratio?: number;
    adjust_cn_for_slope?: boolean;
    tc_method?: TCMethod;
    distribution_type?: DistributionType;
  }) =>
    request<SimulationOut>("/simulations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getValidationCard: (simId: string) =>
    request<ValidationCardData>(`/simulations/${simId}/validation-card`),

  deleteSimulation: (simId: string) =>
    request<void>(`/simulations/${simId}`, { method: "DELETE" }),

  fetchSimulationOverlayBlobUrl: async (simId: string, layer: string): Promise<string> => {
    const blob = await fetchBlob(
      `/simulations/${simId}/overlay/${layer}.png`,
      `No se pudo cargar capa ${layer}`,
    );
    return URL.createObjectURL(blob);
  },

  // Riesgo y exportación cartográfica (Fase 6 - RF-07, RF-08)
  getSimulationRisk: (simId: string) => request<RiskSummary>(`/simulations/${simId}/risk`),

  evaluateSimulationRisk: (
    simId: string,
    payload: {
      flood_thresholds?: number[];
      erosion_thresholds?: number[];
      palette: RiskPalette;
    },
  ) =>
    request<RiskSummary>(`/simulations/${simId}/risk`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  downloadExportMap: async (
    simId: string,
    layer: string,
    format: "png" | "pdf",
    palette: RiskPalette = "accessible",
  ): Promise<void> => {
    const blob = await fetchBlob(
      `/simulations/${simId}/export-map?layer=${encodeURIComponent(layer)}&format=${format}&palette=${palette}`,
      "Error al exportar mapa",
    );
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = `mapa_${layer}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(objUrl);
  },

  // Comparación de escenarios y Reportes PDF/Excel (Fase 7 - RF-09, RF-10)
  runStandardScenarios: (payload: {
    parcel_id: string;
    dem_id: string;
    agricultural_period?: string;
    amc_condition?: AMCCondition;
  }) =>
    request<SimulationOut[]>("/simulations/run-standard-scenarios", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  compareSimulations: (simulationIds: string[]) =>
    request<CompareScenariosOut>("/simulations/compare", {
      method: "POST",
      body: JSON.stringify({ simulation_ids: simulationIds }),
    }),

  exportReport: (payload: {
    parcel_id: string;
    simulation_id?: string | null;
    report_type: ReportType;
    file_format: ReportFormat;
  }) =>
    request<ReportOut>("/reports/export", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listReports: (parcelId?: string) =>
    request<ReportOut[]>(parcelId ? `/reports?parcel_id=${parcelId}` : "/reports"),

  downloadReportFile: async (reportId: string, fileName: string): Promise<void> => {
    const blob = await fetchBlob(`/reports/${reportId}/download`, "Error al descargar reporte");
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(objUrl);
  },
};
