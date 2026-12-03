export type RoleName = "admin" | "tecnico" | "analista" | "productor" | "consulta";
export type DataOrigin = "measured" | "synthetic_demo" | "estimated";

export interface Role {
  id: number;
  name: RoleName;
  display_name: string;
  description?: string | null;
  permissions: Record<string, boolean>;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  role: Role;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: User;
}

export interface GeoJSONPolygon {
  type: "Polygon";
  coordinates: number[][][];
}

export interface Parcel {
  id: string;
  name: string;
  description: string | null;
  geom_polygon: GeoJSONPolygon;
  area_m2: number;
  area_ha: number;
  utm_epsg: string;
  centroid_lon: number;
  centroid_lat: number;
  owner_id: string | null;
  owner_name: string | null;
  data_origin: DataOrigin;
  points_count: number;
  created_at: string;
  updated_at: string;
}

export interface ElevationPoint {
  id: string;
  parcel_id: string;
  lat: number;
  lon: number;
  elevation_m: number;
  source_format: string;
  data_origin: DataOrigin;
  created_at: string;
}

export interface ImportSummary {
  source_format: string;
  total_rows: number;
  imported_count: number;
  rejected_count: number;
  errors: string[];
}

export interface AuditLogEntry {
  id: string;
  user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  ip_address: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface HealthInfo {
  status: string;
  engine_version: string;
  engine_display_name: string;
}

export type TerrainLayerType =
  | "none"
  | "elevation"
  | "slope_deg"
  | "slope_pct"
  | "depressions"
  | "flow_dir"
  | "flow_acc";
export type InterpolationMethod = "idw" | "tin" | "kriging";

export interface DEMStats {
  rows: number;
  cols: number;
  valid_cells: number;
  resolution_m: number;
  elevation_min_m: number;
  elevation_max_m: number;
  elevation_mean_m: number;
  relief_m: number;
  min_point: { lat: number; lon: number; elevation_m: number; row: number; col: number };
  max_point: { lat: number; lon: number; elevation_m: number; row: number; col: number };
  slope_deg_mean: number;
  slope_deg_max: number;
  slope_pct_mean: number;
  slope_pct_max: number;
  depression_cells: number;
  depression_area_m2: number;
  depression_area_ha: number;
  depression_max_depth_m: number;
  depression_volume_m3: number;
  warnings: string[];
}

export interface DEMInfo {
  id: string;
  parcel_id: string;
  name: string;
  source_type: "interpolated" | "uploaded_geotiff" | string;
  interpolation_method: InterpolationMethod | null;
  resolution_m: number;
  crs_epsg: string;
  bbox_wgs84: [number, number, number, number];
  stats_json: DEMStats;
  hydrology_stats?: HydrologyStats | null;
  data_origin: DataOrigin;
  engine_version: string;
  uncertainty_note: string;
  overlay_urls: Record<string, string>;
  created_at: string;
}

export interface DEMMesh {
  dem_id: string;
  dem_name: string;
  data_origin: DataOrigin;
  engine_version: string;
  uncertainty_note: string;
  nx: number;
  ny: number;
  step: number;
  width_m: number;
  height_m: number;
  resolution_m: number;
  elevation_min_m: number;
  elevation_max_m: number;
  slope_deg_max: number;
  slope_pct_max: number;
  depression_max_depth_m: number;
  min_cell: { row: number; col: number; elevation_m: number; lat: number; lon: number };
  max_cell: { row: number; col: number; elevation_m: number; lat: number; lon: number };
  elevations: Array<number | null>;
  slope_deg: Array<number | null>;
  slope_pct: Array<number | null>;
  depression_depth_m: Array<number | null>;
}

// Fase 3: Agronomía y Precipitación
export type SoilTexture =
  | "arenoso"
  | "franco_arenoso"
  | "franco"
  | "limoso"
  | "franco_limoso"
  | "franco_arcilloso"
  | "arcillo_limoso"
  | "arcilloso";
export type HSGGroup = "A" | "B" | "C" | "D";
export type SurfaceCondition =
  | "suelo_desnudo"
  | "vegetacion"
  | "rastrojo"
  | "pastizal"
  | "caminos"
  | "otra";
export type TillageType = "convencional" | "conservacion" | "cero_labranza";

export interface SoilProperty {
  id: string;
  parcel_id: string;
  texture: SoilTexture;
  hsg_group: HSGGroup;
  infiltration_rate_mm_h: number;
  permeability_cm_h: number;
  area_fraction: number;
  notes: string | null;
  updated_at: string;
}

export interface LandCover {
  id: string;
  parcel_id: string;
  crop_type: string;
  surface_condition: SurfaceCondition;
  vegetation_cover_pct: number;
  area_fraction: number;
  resolved_cn: number;
  updated_at: string;
}

export interface AgriculturalPractice {
  id: string;
  parcel_id: string;
  tillage_type: TillageType;
  has_terraces: boolean;
  contour_farming: boolean;
  notes: string | null;
  updated_at: string;
}

export interface ParcelAgronomySummary {
  parcel_id: string;
  dominant_hsg: HSGGroup;
  practice_key: string;
  composite_cn: number;
  soils: SoilProperty[];
  land_covers: LandCover[];
  practice: AgriculturalPractice | null;
  warnings: string[];
}

export interface ParcelHistoryEntry {
  id: string;
  parcel_id: string;
  user_id: string | null;
  user_name: string | null;
  entity_type: string;
  field_name: string;
  old_value: unknown;
  new_value: unknown;
  changed_at: string;
}

export interface CNLookupEntry {
  id: number;
  surface_condition: SurfaceCondition;
  practice: string;
  hsg_group: HSGGroup;
  cn_value: number;
  description: string | null;
  is_default: boolean;
}

export interface WeatherStation {
  id: string;
  name: string;
  code: string;
  lat: number;
  lon: number;
  elevation_m: number;
  data_origin: DataOrigin;
  created_at: string;
}

export interface RainfallEvent {
  id: string;
  station_id: string | null;
  station_name: string | null;
  parcel_id: string | null;
  name: string | null;
  total_depth_mm: number;
  intensity_mm_h: number;
  duration_min: number;
  start_time: string;
  end_time: string;
  distribution_type: string;
  source_format: string;
  data_origin: DataOrigin;
  created_at: string;
}

export interface RainfallSummaryBucket {
  period: string;
  event_count: number;
  total_depth_mm: number;
  avg_intensity_mm_h: number;
  max_depth_mm: number;
  max_intensity_mm_h: number;
}

// Fase 4: Hidrología espacial (D8, acumulación, cauces)
export interface HydrologyStats {
  pit_filled: boolean;
  preserve_depressions: boolean;
  min_real_depression_depth_m: number;
  preserved_sinks_count: number;
  stream_threshold_cells: number;
  stream_cells_count: number;
  stream_segments_count: number;
  convergences_count: number;
  outlets_count: number;
  max_accumulation_cells: number;
  max_drainage_area_ha: number;
  main_channel_length_m: number;
  main_channel_slope_m_m: number;
  main_channel_slope_pct: number;
}

export interface FlowPath3D {
  is_main_channel: boolean;
  points: Array<{ u: number; v: number; elevation_m: number }>;
}

export interface HydrologyNetwork {
  dem_id: string;
  data_origin: DataOrigin;
  engine_version: string;
  uncertainty_note: string;
  stats: HydrologyStats;
  streams_geojson: GeoJSON.FeatureCollection;
  convergences_geojson: GeoJSON.FeatureCollection;
  outlets_geojson: GeoJSON.FeatureCollection;
  flow_paths_3d: FlowPath3D[];
  cross_section: {
    center_row: number;
    center_col: number;
    distances_m: number[];
    elevations_m: number[];
    bottom_elevation_m: number | null;
    bank_elevation_m: number | null;
  };
}

// Fase 5: Simulación hidrológica (RF-06)
export type ScenarioType = "low" | "medium" | "high" | "return_period" | "recorded_event" | "custom";
export type AMCCondition = "I" | "II" | "III";
export type TCMethod = "kirpich" | "scs_lag";
export type DistributionType = "uniform" | "alternating_blocks" | "scs_type_ii";

export interface SCSCNMetrics {
  cn_input: number;
  cn_adjusted: number;
  amc: AMCCondition;
  slope_adjusted: boolean;
  lambda_ratio: number;
  precipitation_mm: number;
  retention_s_mm: number;
  initial_abstraction_mm: number;
  effective_initial_abstraction_mm: number;
  runoff_mm: number;
  continuing_infiltration_mm: number;
  total_infiltration_and_abstractions_mm: number;
  runoff_coefficient: number;
  runoff_volume_m3: number;
  infiltration_volume_m3: number;
}

export interface RationalMetrics {
  peak_discharge_m3_s: number;
  runoff_coefficient_c: number;
  intensity_mm_h: number;
  area_ha: number;
  tc_method: TCMethod;
  tc_min: number;
  storm_duration_min: number;
  max_recommended_area_ha: number;
  area_valid: boolean;
  duration_valid: boolean;
  is_applicable: boolean;
  warnings: string[];
}

export interface HydrographData {
  model_name: string;
  dt_min: number;
  times_min: number[];
  rainfall_inc_mm: number[];
  effective_rainfall_inc_mm: number[];
  discharge_m3_s: number[];
  peak_discharge_m3_s: number;
  time_to_peak_min: number;
  total_runoff_volume_m3: number;
}

export interface CrossSectionData {
  distances_m: number[];
  elevations_m: number[];
  bottom_elevation_m: number | null;
  bank_elevation_m: number | null;
  water_depth_m: number;
  water_level_m: number;
  wetted_area_m2: number;
  velocity_m_s: number;
  manning_n: number;
}

export interface SimulationSummaryMetrics {
  area_ha: number;
  dominant_hsg: string;
  practice_key: string;
  scs_cn: SCSCNMetrics;
  rational: RationalMetrics;
  routing: {
    max_accumulated_volume_m3: number;
    max_accumulated_peak_m3_s: number;
    ponding_area_ha: number;
    ponding_volume_m3: number;
    ponding_max_depth_m: number;
  };
  hydrograph_peak_m3_s: number;
  hydrograph_time_to_peak_min: number;
  water_depth_m: number;
  velocity_m_s: number;
  main_channel_length_m: number;
  main_channel_slope_pct: number;
}

export interface SimulationOut {
  id: string;
  parcel_id: string;
  dem_id: string;
  rainfall_event_id: string | null;
  validation_number: number;
  name: string;
  scenario_type: ScenarioType;
  agricultural_period: string | null;
  amc_condition: AMCCondition;
  lambda_ratio: number;
  tc_method: TCMethod;
  distribution_type: DistributionType;
  parameters_json: Record<string, unknown>;
  summary_metrics: SimulationSummaryMetrics;
  hydrograph_json: HydrographData;
  cross_section_json: CrossSectionData;
  warnings_json: string[];
  engine_version: string;
  status: string;
  data_origin: DataOrigin;
  uncertainty_note: string;
  overlay_urls: Record<string, string>;
  created_at: string;
  completed_at: string | null;
}

export interface ValidationCardData {
  simulation_id: string;
  validation_number: number;
  title: string;
  parcel_name: string;
  scenario_type: string;
  data_origin: DataOrigin;
  engine_version: string;
  uncertainty_note: string;
  metrics: SimulationSummaryMetrics;
  cross_section: CrossSectionData;
  hydrograph: HydrographData;
  warnings: string[];
  created_at: string;
}

// Fase 6: Riesgo de inundación, erosión y mapas temáticos (RF-07, RF-08)
export type RiskPalette = "accessible" | "hydro_blue" | "thermal";
export type SimOverlayLayer =
  | "none"
  | "runoff_volume"
  | "ponding_depth"
  | "flood_risk"
  | "erosion_index";

export interface RiskClassStat {
  class_code: number;
  key: string;
  label: string;
  cells: number;
  area_m2: number;
  area_ha: number;
  percentage: number;
}

export interface RiskDomainStats {
  is_relative_index?: boolean;
  vegetation_cover_pct?: number;
  thresholds: number[];
  total_area_ha: number;
  high_risk_area_ha: number;
  high_risk_pct: number;
  class_stats: RiskClassStat[];
  attention_alerts: string[];
}

export interface NeighborImpact {
  neighbor_parcel_id: string;
  neighbor_parcel_name: string;
  distance_m: number;
  outlets_affecting_count: number;
  estimated_inflow_volume_m3: number;
  estimated_inflow_peak_m3_s: number;
  alert_message: string;
}

export interface RiskSummary {
  simulation_id: string;
  parcel_id: string;
  parcel_name: string;
  palette: RiskPalette;
  palette_hex: string[];
  data_origin: DataOrigin;
  engine_version: string;
  uncertainty_note: string;
  flood: RiskDomainStats;
  erosion: RiskDomainStats;
  neighbor_impacts: NeighborImpact[];
  producer_alerts: string[];
  mesh_risk_classes: {
    nx: number;
    ny: number;
    flood_classes: number[];
    erosion_classes: number[];
  };
  overlay_urls: Record<string, string>;
}

// Fase 7: Comparación de escenarios (RF-09) y Reportes PDF/Excel (RF-10)
export type ReportType =
  | "completo"
  | "topografia"
  | "precipitacion"
  | "hidrologia"
  | "escurrimiento"
  | "riesgo";
export type ReportFormat = "pdf" | "xlsx";

export interface ScenarioComparisonItem {
  simulation_id: string;
  validation_number: number;
  name: string;
  scenario_type: string;
  agricultural_period: string | null;
  amc_condition: string;
  precipitation_mm: number;
  duration_min: number;
  intensity_mm_h: number;
  cn_adjusted: number;
  runoff_mm: number;
  infiltration_mm: number;
  runoff_volume_m3: number;
  peak_discharge_m3_s: number;
  rational_peak_m3_s: number;
  ponding_area_ha: number;
  flood_high_risk_ha: number;
  flood_high_risk_pct: number;
  erosion_high_risk_ha: number;
  erosion_high_risk_pct: number;
  water_depth_m: number;
  delta_runoff_vol_pct: number;
  hydrograph: HydrographData;
  created_at: string;
}

export interface CompareScenariosOut {
  parcel_id: string;
  parcel_name: string;
  baseline_simulation_id: string;
  data_origin: DataOrigin;
  engine_version: string;
  uncertainty_note: string;
  items: ScenarioComparisonItem[];
  period_summary: Array<{
    agricultural_period: string;
    simulations_count: number;
    avg_runoff_mm: number;
    max_volume_m3: number;
    avg_flood_high_risk_pct: number;
  }>;
}

export interface ReportOut {
  id: string;
  parcel_id: string;
  parcel_name: string | null;
  simulation_id: string | null;
  report_type: ReportType;
  file_format: ReportFormat;
  file_name: string;
  engine_version: string;
  download_url: string;
  created_at: string;
}
