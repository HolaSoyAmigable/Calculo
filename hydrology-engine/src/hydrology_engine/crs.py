"""Utilidades de sistemas de referencia de coordenadas (CRS), validación y cálculo métrico en UTM.

Convención del proyecto:
- Almacenamiento vectorial: WGS 84 (EPSG:4326), orden (lon, lat).
- Cálculos métricos (superficie, distancias, DEM, pendientes): zona UTM WGS 84
  determinada automáticamente a partir del centroide de la geometría.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from pyproj import CRS, Transformer
from shapely import transform as shapely_transform
from shapely.geometry import Polygon, shape
from shapely.geometry.base import BaseGeometry

MIN_LAT = -90.0
MAX_LAT = 90.0
MIN_LON = -180.0
MAX_LON = 180.0
MIN_ELEVATION_M = -500.0
MAX_ELEVATION_M = 9000.0


class CoordinateValidationError(ValueError):
    """Error lanzado cuando una coordenada o elevación excede rangos físicos válidos."""


@dataclass(frozen=True, slots=True)
class AreaResult:
    """Resultado métrico del cálculo de superficie de una parcela."""

    area_m2: float
    area_ha: float
    utm_epsg: str
    centroid_lon: float
    centroid_lat: float


def validate_coordinate(
    lat: float,
    lon: float,
    elevation_m: float | None = None,
) -> tuple[float, float, float | None]:
    """Valida rangos geográficos WGS 84 y elevación plausible (m.s.n.m.)."""
    if not math.isfinite(lat) or not (MIN_LAT <= lat <= MAX_LAT):
        raise CoordinateValidationError(f"Latitud fuera de rango [{MIN_LAT}, {MAX_LAT}]: {lat}")
    if not math.isfinite(lon) or not (MIN_LON <= lon <= MAX_LON):
        raise CoordinateValidationError(f"Longitud fuera de rango [{MIN_LON}, {MAX_LON}]: {lon}")
    if elevation_m is not None and (
        not math.isfinite(elevation_m) or not (MIN_ELEVATION_M <= elevation_m <= MAX_ELEVATION_M)
    ):
        raise CoordinateValidationError(
            f"Elevación fuera de rango plausible [{MIN_ELEVATION_M}, {MAX_ELEVATION_M}] m: "
            f"{elevation_m}"
        )
    return float(lat), float(lon), (None if elevation_m is None else float(elevation_m))


def epsg_from_lonlat(lon: float, lat: float) -> str:
    """Determina el código EPSG de la zona UTM WGS 84 para un punto (lon, lat)."""
    validate_coordinate(lat=lat, lon=lon)
    # Caso borde lon == 180 -> zona 60
    zone = min(60, max(1, math.floor((lon + 180.0) / 6.0) + 1))
    epsg_num = (32600 + zone) if lat >= 0.0 else (32700 + zone)
    return f"EPSG:{epsg_num}"


def reproject_geometry(
    geom: BaseGeometry,
    src_epsg: str = "EPSG:4326",
    dst_epsg: str = "EPSG:32614",
) -> BaseGeometry:
    """Reproyecta una geometría Shapely entre dos CRS conservando orden (x, y)."""
    transformer = Transformer.from_crs(
        CRS.from_string(src_epsg),
        CRS.from_string(dst_epsg),
        always_xy=True,
    )

    def _transform_coords(coords: np.ndarray) -> np.ndarray:
        x_new, y_new = transformer.transform(coords[:, 0], coords[:, 1])
        return np.column_stack((x_new, y_new))

    return shapely_transform(geom, _transform_coords)


def parse_polygon_geojson(geojson: dict[str, Any]) -> Polygon:
    """Convierte un diccionario GeoJSON Polygon (o Feature con Polygon) a Shapely Polygon válido."""
    raw_geom = geojson.get("geometry", geojson)
    geom = shape(raw_geom)
    if not isinstance(geom, Polygon):
        raise CoordinateValidationError(
            f"Se esperaba una geometría de tipo Polygon, se recibió: {geom.geom_type}"
        )
    if geom.is_empty:
        raise CoordinateValidationError("El polígono no puede estar vacío.")
    if not geom.is_valid:
        geom = geom.buffer(0)
        if not isinstance(geom, Polygon) or geom.is_empty or not geom.is_valid:
            raise CoordinateValidationError(
                "El polígono contiene auto-intersecciones o geometría inválida."
            )

    # Validar todos los vértices exteriores
    for lon, lat in geom.exterior.coords:
        validate_coordinate(lat=lat, lon=lon)
    return geom


def compute_polygon_area_utm(polygon_wgs84: Polygon | dict[str, Any]) -> AreaResult:
    """Calcula superficie exacta (m² y ha) reproyectando el polígono a su zona UTM WGS 84."""
    poly = (
        parse_polygon_geojson(polygon_wgs84) if isinstance(polygon_wgs84, dict) else polygon_wgs84
    )
    if not isinstance(poly, Polygon) or poly.is_empty:
        raise CoordinateValidationError("Polígono inválido para el cálculo de superficie.")

    centroid = poly.centroid
    utm_epsg = epsg_from_lonlat(lon=centroid.x, lat=centroid.y)
    poly_utm = reproject_geometry(poly, src_epsg="EPSG:4326", dst_epsg=utm_epsg)
    area_m2 = float(poly_utm.area)
    if area_m2 <= 0.0:
        raise CoordinateValidationError("El polígono tiene superficie nula.")

    return AreaResult(
        area_m2=round(area_m2, 2),
        area_ha=round(area_m2 / 10_000.0, 4),
        utm_epsg=utm_epsg,
        centroid_lon=round(float(centroid.x), 6),
        centroid_lat=round(float(centroid.y), 6),
    )
