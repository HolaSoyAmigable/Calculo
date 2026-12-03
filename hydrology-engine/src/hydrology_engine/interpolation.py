"""Interpolación de DEM (IDW, TIN, Kriging ordinario) e importación/exportación GeoTIFF (RF-02)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.features import geometry_mask
from rasterio.io import MemoryFile
from rasterio.transform import Affine, from_origin
from rasterio.warp import Resampling, calculate_default_transform, reproject
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
from scipy.spatial import QhullError, cKDTree
from shapely.geometry import Polygon

from hydrology_engine.crs import (
    CoordinateValidationError,
    epsg_from_lonlat,
    parse_polygon_geojson,
    reproject_geometry,
    validate_coordinate,
)

InterpolationMethod = Literal["idw", "tin", "kriging"]
NODATA_VALUE = -9999.0
MAX_GRID_DIM = 360


@dataclass
class DEMGrid:
    """Modelo Digital de Elevación en coordenadas proyectadas métricas (UTM)."""

    elevation: np.ndarray  # float32 (rows, cols), NaN en celdas sin datos
    transform: Affine
    crs_epsg: str
    resolution_m: float
    bounds_utm: tuple[float, float, float, float]  # (minx, miny, maxx, maxy)
    bounds_wgs84: tuple[float, float, float, float]  # (west, south, east, north)
    warnings: list[str] = field(default_factory=list)

    @property
    def shape(self) -> tuple[int, int]:
        return int(self.elevation.shape[0]), int(self.elevation.shape[1])


def _bounds_utm_to_wgs84(
    bounds_utm: tuple[float, float, float, float],
    crs_epsg: str,
) -> tuple[float, float, float, float]:
    minx, miny, maxx, maxy = bounds_utm
    transformer = Transformer.from_crs(
        CRS.from_string(crs_epsg), CRS.from_string("EPSG:4326"), always_xy=True
    )
    xs = [minx, maxx, maxx, minx]
    ys = [miny, miny, maxy, maxy]
    lons, lats = transformer.transform(xs, ys)
    return (
        round(float(min(lons)), 6),
        round(float(min(lats)), 6),
        round(float(max(lons)), 6),
        round(float(max(lats)), 6),
    )


def _interpolate_idw(
    sample_xy: np.ndarray,
    sample_z: np.ndarray,
    grid_xy: np.ndarray,
    power: float = 2.0,
    k_neighbors: int = 12,
) -> np.ndarray:
    k = min(k_neighbors, len(sample_z))
    tree = cKDTree(sample_xy)
    dists, idxs = tree.query(grid_xy, k=k)
    if k == 1:
        dists = dists[:, np.newaxis]
        idxs = idxs[:, np.newaxis]

    # Evitar división por cero cuando una celda coincide exactamente con un punto medido
    zero_mask = dists == 0.0
    has_zero = np.any(zero_mask, axis=1)
    safe_dists = np.where(zero_mask, 1.0, dists)
    weights = 1.0 / np.power(safe_dists, power)
    z_vals = sample_z[idxs]
    weighted = np.sum(weights * z_vals, axis=1) / np.sum(weights, axis=1)

    if np.any(has_zero):
        first_zero_idx = np.argmax(zero_mask[has_zero], axis=1)
        weighted[has_zero] = z_vals[has_zero, first_zero_idx]
    return weighted.astype(np.float32)


def _interpolate_tin(
    sample_xy: np.ndarray,
    sample_z: np.ndarray,
    grid_xy: np.ndarray,
) -> np.ndarray:
    try:
        linear = LinearNDInterpolator(sample_xy, sample_z)
        out = linear(grid_xy)
    except QhullError:
        # Puntos colineales o duplicados en XY: respaldo estable mediante IDW
        return _interpolate_idw(sample_xy, sample_z, grid_xy, power=2.0)
    nan_mask = np.isnan(out)
    if np.any(nan_mask):
        nearest = NearestNDInterpolator(sample_xy, sample_z)
        out[nan_mask] = nearest(grid_xy[nan_mask])
    return np.asarray(out, dtype=np.float32)


def _spherical_semivariogram(
    h: np.ndarray, nugget: float, sill: float, vrange: float
) -> np.ndarray:
    hr = np.clip(h / max(vrange, 1e-6), 0.0, 1.0)
    gamma = nugget + (sill - nugget) * (1.5 * hr - 0.5 * (hr**3))
    return np.where(h <= 1e-9, 0.0, gamma)


def _interpolate_ordinary_kriging(
    sample_xy: np.ndarray,
    sample_z: np.ndarray,
    grid_xy: np.ndarray,
    k_neighbors: int = 16,
) -> np.ndarray:
    """Kriging ordinario local con variograma esférico estimado automáticamente."""
    n_pts = len(sample_z)
    k = min(k_neighbors, n_pts)

    # Estimar sill (varianza) y rango desde la extensión de la nube de puntos
    variance = float(np.var(sample_z))
    sill = max(variance, 1e-3)
    nugget = 0.05 * sill
    span = float(
        math.hypot(
            float(np.ptp(sample_xy[:, 0])),
            float(np.ptp(sample_xy[:, 1])),
        )
    )
    vrange = max(span * 0.45, 1.0)

    tree = cKDTree(sample_xy)
    dists, idxs = tree.query(grid_xy, k=k)
    if k == 1:
        return sample_z[idxs].astype(np.float32)

    out = np.empty(len(grid_xy), dtype=np.float32)
    for i in range(len(grid_xy)):
        if dists[i, 0] < 1e-6:
            out[i] = float(sample_z[idxs[i, 0]])
            continue
        nbr_xy = sample_xy[idxs[i]]
        nbr_z = sample_z[idxs[i]]

        # Matriz de distancias entre vecinos (k x k)
        diff = nbr_xy[:, np.newaxis, :] - nbr_xy[np.newaxis, :, :]
        pair_d = np.sqrt(np.sum(diff * diff, axis=-1))
        gamma_mat = _spherical_semivariogram(pair_d, nugget, sill, vrange)

        # Sistema de Kriging ordinario (k+1 x k+1)
        A = np.ones((k + 1, k + 1), dtype=np.float64)
        A[:k, :k] = gamma_mat
        A[k, k] = 0.0
        # Regularización mínima para estabilidad numérica con puntos casi colineales
        A[:k, :k] += np.eye(k) * (1e-6 * sill)

        rhs = np.ones(k + 1, dtype=np.float64)
        rhs[:k] = _spherical_semivariogram(dists[i], nugget, sill, vrange)

        try:
            weights = np.linalg.solve(A, rhs)[:k]
            out[i] = float(np.dot(weights, nbr_z))
        except np.linalg.LinAlgError:
            # Fallback IDW en el punto problemático
            w = 1.0 / np.power(np.maximum(dists[i], 1e-6), 2.0)
            out[i] = float(np.sum(w * nbr_z) / np.sum(w))

    return out


def interpolate_dem_from_points(
    points_wgs84: list[tuple[float, float, float]],
    polygon_wgs84: Polygon | dict[str, Any],
    *,
    method: InterpolationMethod = "idw",
    resolution_m: float = 5.0,
    idw_power: float = 2.0,
) -> DEMGrid:
    """Genera un DEM proyectado en UTM mediante interpolación (IDW, TIN o Kriging ordinario).

    Args:
        points_wgs84: lista de tuplas (lon, lat, elevation_m).
        polygon_wgs84: polígono de la parcela en EPSG:4326.
        method: 'idw', 'tin' o 'kriging'.
        resolution_m: tamaño de celda deseado en metros (>0).
        idw_power: exponente de ponderación para IDW (típico 2.0).
    """
    if len(points_wgs84) < 4:
        raise ValueError("Se requieren al menos 4 puntos de elevación para generar un DEM.")
    if resolution_m <= 0.0:
        raise ValueError("La resolución debe ser mayor a 0 metros.")
    if method not in {"idw", "tin", "kriging"}:
        raise ValueError(f"Método de interpolación no soportado: {method}")

    poly = (
        parse_polygon_geojson(polygon_wgs84) if isinstance(polygon_wgs84, dict) else polygon_wgs84
    )
    centroid = poly.centroid
    utm_epsg = epsg_from_lonlat(lon=centroid.x, lat=centroid.y)
    poly_utm = reproject_geometry(poly, src_epsg="EPSG:4326", dst_epsg=utm_epsg)
    if not isinstance(poly_utm, Polygon) or poly_utm.is_empty:
        raise CoordinateValidationError("No se pudo reproyectar el polígono a UTM.")

    transformer = Transformer.from_crs(
        CRS.from_string("EPSG:4326"), CRS.from_string(utm_epsg), always_xy=True
    )

    lons, lats, elevs = [], [], []
    for lon, lat, elev in points_wgs84:
        v_lat, v_lon, v_elev = validate_coordinate(lat=lat, lon=lon, elevation_m=elev)
        assert v_elev is not None
        lons.append(v_lon)
        lats.append(v_lat)
        elevs.append(v_elev)

    xs, ys = transformer.transform(lons, lats)
    sample_xy = np.column_stack(
        (np.asarray(xs, dtype=np.float64), np.asarray(ys, dtype=np.float64))
    )
    sample_z = np.asarray(elevs, dtype=np.float64)

    warnings: list[str] = []
    minx, miny, maxx, maxy = poly_utm.bounds
    width_m = maxx - minx
    height_m = maxy - miny

    eff_res = float(resolution_m)
    cols = max(8, int(math.ceil(width_m / eff_res)))
    rows = max(8, int(math.ceil(height_m / eff_res)))

    if cols > MAX_GRID_DIM or rows > MAX_GRID_DIM:
        scale = max(cols / MAX_GRID_DIM, rows / MAX_GRID_DIM)
        eff_res = round(eff_res * scale, 2)
        cols = max(8, int(math.ceil(width_m / eff_res)))
        rows = max(8, int(math.ceil(height_m / eff_res)))
        warnings.append(
            f"La resolución se ajustó automáticamente a {eff_res} m para mantener la grilla "
            f"dentro de {MAX_GRID_DIM}×{MAX_GRID_DIM} celdas."
        )

    area_ha = float(poly_utm.area) / 10_000.0
    if area_ha > 0 and (len(points_wgs84) / area_ha) < 2.0:
        warnings.append(
            f"Densidad de puntos baja ({len(points_wgs84) / area_ha:.2f} pts/ha): "
            "el relieve interpolado presenta mayor incertidumbre."
        )

    # Ajustar maxx/miny exactos al múltiplo de eff_res
    transform = from_origin(minx, maxy, eff_res, eff_res)
    grid_x = minx + (np.arange(cols) + 0.5) * eff_res
    grid_y = maxy - (np.arange(rows) + 0.5) * eff_res
    xx, yy = np.meshgrid(grid_x, grid_y)
    grid_xy = np.column_stack((xx.ravel(), yy.ravel()))

    if method == "idw":
        z_flat = _interpolate_idw(sample_xy, sample_z, grid_xy, power=idw_power)
    elif method == "tin":
        z_flat = _interpolate_tin(sample_xy, sample_z, grid_xy)
    else:
        z_flat = _interpolate_ordinary_kriging(sample_xy, sample_z, grid_xy)

    dem_array = z_flat.reshape((rows, cols)).astype(np.float32)

    # Enmascarar celdas fuera del polígono de la parcela (invert=False -> True fuera)
    outside_mask = geometry_mask(
        [poly_utm],
        out_shape=(rows, cols),
        transform=transform,
        invert=False,
        all_touched=False,
    )
    # Si el polígono es muy pequeño y todas quedaron enmascaradas, usar all_touched=True
    if np.all(outside_mask):
        outside_mask = geometry_mask(
            [poly_utm],
            out_shape=(rows, cols),
            transform=transform,
            invert=False,
            all_touched=True,
        )
    dem_array[outside_mask] = np.nan

    actual_bounds_utm = (minx, maxy - rows * eff_res, minx + cols * eff_res, maxy)
    bounds_wgs84 = _bounds_utm_to_wgs84(actual_bounds_utm, utm_epsg)

    return DEMGrid(
        elevation=dem_array,
        transform=transform,
        crs_epsg=utm_epsg,
        resolution_m=eff_res,
        bounds_utm=actual_bounds_utm,
        bounds_wgs84=bounds_wgs84,
        warnings=warnings,
    )


def save_dem_geotiff(dem: DEMGrid, output_path: str | Path) -> Path:
    """Guarda un DEMGrid como GeoTIFF comprimido en disco."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows, cols = dem.shape
    data = np.where(np.isfinite(dem.elevation), dem.elevation, NODATA_VALUE).astype(np.float32)

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=rows,
        width=cols,
        count=1,
        dtype="float32",
        crs=dem.crs_epsg,
        transform=dem.transform,
        nodata=NODATA_VALUE,
        compress="deflate",
    ) as dst:
        dst.write(data, 1)
    return path


def load_dem_geotiff(
    source: bytes | str | Path,
    *,
    clip_polygon_wgs84: Polygon | dict[str, Any] | None = None,
) -> DEMGrid:
    """Carga un DEM GeoTIFF desde archivo o bytes, reproyectando a UTM métrico si es necesario."""
    warnings: list[str] = []

    if isinstance(source, (str, Path)):
        raw_bytes = Path(source).read_bytes()
    else:
        raw_bytes = source

    with MemoryFile(raw_bytes) as mem:
        with mem.open() as src:
            if src.crs is None:
                raise ValueError(
                    "El GeoTIFF no contiene información de CRS (sistema de referencia)."
                )

            src_data = src.read(1).astype(np.float32)
            nodata = src.nodata
            if nodata is not None:
                src_data = np.where(np.isclose(src_data, nodata), np.nan, src_data)

            # Determinar CRS destino UTM métrico
            src_crs = CRS.from_user_input(src.crs)
            if src_crs.is_projected and src_crs.axis_info[0].unit_name.lower() in {
                "metre",
                "meter",
            }:
                dst_epsg = f"EPSG:{src_crs.to_epsg()}" if src_crs.to_epsg() else src_crs.to_string()
                elev = src_data
                transform = src.transform
                res_m = float(abs(transform.a))
            else:
                # Calcular centroide en WGS84 para elegir zona UTM apropiada
                to_wgs = Transformer.from_crs(src_crs, CRS.from_string("EPSG:4326"), always_xy=True)
                cx = (src.bounds.left + src.bounds.right) / 2.0
                cy = (src.bounds.bottom + src.bounds.top) / 2.0
                clon, clat = to_wgs.transform(cx, cy)
                dst_epsg = epsg_from_lonlat(lon=float(clon), lat=float(clat))
                dst_crs = CRS.from_string(dst_epsg)

                dst_transform, dst_width, dst_height = calculate_default_transform(
                    src.crs, dst_crs, src.width, src.height, *src.bounds
                )
                elev = np.full((dst_height, dst_width), np.nan, dtype=np.float32)
                reproject(
                    source=src_data,
                    destination=elev,
                    src_transform=src.transform,
                    src_crs=src.crs,
                    src_nodata=np.nan,
                    dst_transform=dst_transform,
                    dst_crs=dst_crs,
                    dst_nodata=np.nan,
                    resampling=Resampling.bilinear,
                )
                transform = dst_transform
                res_m = float(abs(transform.a))
                warnings.append(f"DEM reproyectado automáticamente de {src.crs} a {dst_epsg}.")

    rows, cols = elev.shape
    if clip_polygon_wgs84 is not None:
        poly = (
            parse_polygon_geojson(clip_polygon_wgs84)
            if isinstance(clip_polygon_wgs84, dict)
            else clip_polygon_wgs84
        )
        poly_utm = reproject_geometry(poly, src_epsg="EPSG:4326", dst_epsg=dst_epsg)
        outside = geometry_mask(
            [poly_utm],
            out_shape=(rows, cols),
            transform=transform,
            invert=False,
            all_touched=False,
        )
        # Solo recortar si el polígono intersecta el raster
        if not np.all(outside):
            elev = np.where(outside, np.nan, elev)
        else:
            warnings.append(
                "El polígono de la parcela no intersecta la extensión del GeoTIFF; "
                "se conservó el DEM completo."
            )

    if not np.any(np.isfinite(elev)):
        raise ValueError("El GeoTIFF no contiene celdas válidas de elevación.")

    minx = float(transform.c)
    maxy = float(transform.f)
    maxx = minx + cols * float(abs(transform.a))
    miny = maxy - rows * float(abs(transform.e))
    bounds_utm = (minx, miny, maxx, maxy)
    bounds_wgs84 = _bounds_utm_to_wgs84(bounds_utm, dst_epsg)

    return DEMGrid(
        elevation=elev.astype(np.float32),
        transform=transform,
        crs_epsg=dst_epsg,
        resolution_m=round(res_m, 3),
        bounds_utm=bounds_utm,
        bounds_wgs84=bounds_wgs84,
        warnings=warnings,
    )
