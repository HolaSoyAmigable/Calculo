"""Motor hidrológico y geoespacial puro (sin dependencias web).

Expone versión semántica utilizada en mapas, tarjetas de validación y reportes.
"""

from hydrology_engine.cn_mapping import (
    DEFAULT_CN_RULES,
    SOIL_TEXTURE_DEFAULTS,
    CNRule,
    compute_composite_cn,
    infer_hsg_from_texture,
    lookup_cn,
    resolve_practice_key,
)
from hydrology_engine.crs import (
    AreaResult,
    CoordinateValidationError,
    compute_polygon_area_utm,
    epsg_from_lonlat,
    reproject_geometry,
    validate_coordinate,
)
from hydrology_engine.flow import (
    D8_DIRECTIONS,
    FlowAnalysisResult,
    analyze_flow_network,
    compute_d8_flow_direction,
    compute_flow_accumulation,
    preprocess_dem_hydrology,
)
from hydrology_engine.interpolation import (
    DEMGrid,
    interpolate_dem_from_points,
    load_dem_geotiff,
    save_dem_geotiff,
)
from hydrology_engine.rational import (
    RationalResult,
    TCMethod,
    compute_rational_method,
    compute_time_of_concentration,
)
from hydrology_engine.risk import (
    DEFAULT_CLASS_THRESHOLDS,
    RISK_CLASS_LABELS,
    RiskMapResult,
    classify_index,
    compute_erosion_index,
    compute_flood_susceptibility,
)
from hydrology_engine.routing import (
    DistributedHydrologyModel,
    DistributionType,
    HydrographResult,
    SCSUnitHydrographModel,
    SpatialRoutingResult,
    estimate_channel_water_depth_manning,
    route_runoff_spatial,
)
from hydrology_engine.scs_cn import (
    AMCCondition,
    SCSCNResult,
    adjust_cn_amc,
    adjust_cn_for_slope,
    compute_scs_cn,
)
from hydrology_engine.terrain import (
    TerrainAnalysis,
    analyze_terrain,
    build_mesh_payload,
    compute_slope,
    priority_flood_fill,
)

__version__ = "1.0.0"
ENGINE_DISPLAY_NAME = f"Motor de simulación v{__version__}"
UNCERTAINTY_NOTE = (
    "NOTA DE INCERTIDUMBRE: Los resultados estimados dependen de la resolución del DEM, "
    "el método de interpolación, la calidad de los datos de precipitación y los parámetros "
    "de suelo y cobertura vegetal."
)

__all__ = [
    "__version__",
    "ENGINE_DISPLAY_NAME",
    "UNCERTAINTY_NOTE",
    "AreaResult",
    "CoordinateValidationError",
    "compute_polygon_area_utm",
    "epsg_from_lonlat",
    "reproject_geometry",
    "validate_coordinate",
    "DEMGrid",
    "interpolate_dem_from_points",
    "load_dem_geotiff",
    "save_dem_geotiff",
    "TerrainAnalysis",
    "analyze_terrain",
    "build_mesh_payload",
    "compute_slope",
    "priority_flood_fill",
    "CNRule",
    "DEFAULT_CN_RULES",
    "SOIL_TEXTURE_DEFAULTS",
    "infer_hsg_from_texture",
    "resolve_practice_key",
    "lookup_cn",
    "compute_composite_cn",
    "D8_DIRECTIONS",
    "FlowAnalysisResult",
    "preprocess_dem_hydrology",
    "compute_d8_flow_direction",
    "compute_flow_accumulation",
    "analyze_flow_network",
    "AMCCondition",
    "SCSCNResult",
    "adjust_cn_amc",
    "adjust_cn_for_slope",
    "compute_scs_cn",
    "TCMethod",
    "RationalResult",
    "compute_time_of_concentration",
    "compute_rational_method",
    "DistributionType",
    "HydrographResult",
    "SpatialRoutingResult",
    "DistributedHydrologyModel",
    "SCSUnitHydrographModel",
    "route_runoff_spatial",
    "estimate_channel_water_depth_manning",
    "DEFAULT_CLASS_THRESHOLDS",
    "RISK_CLASS_LABELS",
    "RiskMapResult",
    "classify_index",
    "compute_flood_susceptibility",
    "compute_erosion_index",
]
