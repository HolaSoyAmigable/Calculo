"""Servicio de persistencia, renderizado de overlays PNG y procesamiento de DEMs (RF-02)."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any

import numpy as np
from hydrology_engine import (
    ENGINE_DISPLAY_NAME,
    DEMGrid,
    analyze_terrain,
    build_mesh_payload,
    interpolate_dem_from_points,
    load_dem_geotiff,
    save_dem_geotiff,
)
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import DEM, ElevationPoint, Parcel

# Paletas accesibles (daltonismo-safe) como puntos de control RGB (0..255)
VIRIDIS_STOPS = np.array(
    [
        [68, 1, 84],
        [59, 82, 139],
        [33, 145, 140],
        [94, 201, 98],
        [253, 231, 37],
    ],
    dtype=np.float32,
)

# Cividis / Ámbar-Magenta accesible para pendientes (bajo azul oscuro -> alto amarillo-naranja)
SLOPE_STOPS = np.array(
    [
        [0, 32, 76],
        [65, 77, 107],
        [124, 123, 120],
        [188, 175, 111],
        [253, 231, 37],
    ],
    dtype=np.float32,
)

# Azul-Cian brillante para profundidad de depresiones (transparente donde no hay depresión)
DEPRESSION_STOPS = np.array(
    [
        [56, 189, 248],
        [14, 165, 233],
        [37, 99, 235],
        [30, 58, 138],
    ],
    dtype=np.float32,
)


def _apply_colormap(
    arr: np.ndarray,
    stops: np.ndarray,
    *,
    vmin: float | None = None,
    vmax: float | None = None,
    transparent_below: float | None = None,
    alpha_val: int = 215,
) -> Image.Image:
    rows, cols = arr.shape
    rgba = np.zeros((rows, cols, 4), dtype=np.uint8)

    valid = np.isfinite(arr)
    if transparent_below is not None:
        valid = valid & (arr > transparent_below)
    if not np.any(valid):
        return Image.fromarray(rgba, mode="RGBA")

    vals = arr[valid].astype(np.float32)
    lo = float(np.min(vals)) if vmin is None else vmin
    hi = float(np.max(vals)) if vmax is None else vmax
    span = max(hi - lo, 1e-6)
    norm = np.clip((vals - lo) / span, 0.0, 1.0)

    n_stops = len(stops)
    scaled = norm * (n_stops - 1)
    idx0 = np.floor(scaled).astype(np.int32)
    idx1 = np.minimum(idx0 + 1, n_stops - 1)
    frac = (scaled - idx0)[:, np.newaxis]

    rgb = stops[idx0] * (1.0 - frac) + stops[idx1] * frac
    rgba[valid, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[valid, 3] = alpha_val
    return Image.fromarray(rgba, mode="RGBA")


def _dem_dir(dem_id: uuid.UUID) -> Path:
    settings = get_settings()
    base = Path(settings.storage_dir) / "dems" / str(dem_id)
    base.mkdir(parents=True, exist_ok=True)
    return base


def _persist_dem_artifacts(
    db: Session,
    *,
    parcel: Parcel,
    dem_grid: DEMGrid,
    name: str,
    source_type: str,
    interpolation_method: str | None,
    data_origin: str,
) -> DEM:
    dem_id = uuid.uuid4()
    folder = _dem_dir(dem_id)
    tif_path = folder / "dem.tif"
    mesh_path = folder / "mesh.json"

    save_dem_geotiff(dem_grid, tif_path)
    analysis = analyze_terrain(dem_grid)

    # Renderizar overlays PNG en paletas accesibles
    _apply_colormap(analysis.elevation, VIRIDIS_STOPS).save(folder / "elevation.png")
    _apply_colormap(
        analysis.slope_deg,
        SLOPE_STOPS,
        vmin=0.0,
        vmax=max(15.0, float(analysis.stats["slope_deg_max"])),
    ).save(folder / "slope_deg.png")
    _apply_colormap(
        analysis.slope_pct,
        SLOPE_STOPS,
        vmin=0.0,
        vmax=max(25.0, float(analysis.stats["slope_pct_max"])),
    ).save(folder / "slope_pct.png")
    _apply_colormap(
        analysis.depression_depth_m,
        DEPRESSION_STOPS,
        vmin=0.01,
        vmax=max(0.5, float(analysis.stats["depression_max_depth_m"])),
        transparent_below=0.01,
        alpha_val=230,
    ).save(folder / "depressions.png")

    mesh_payload = build_mesh_payload(dem_grid, analysis, max_dim=120)
    mesh_path.write_text(json.dumps(mesh_payload), encoding="utf-8")

    dem_model = DEM(
        id=dem_id,
        parcel_id=parcel.id,
        name=name[:180],
        source_type=source_type,
        interpolation_method=interpolation_method,
        resolution_m=dem_grid.resolution_m,
        crs_epsg=dem_grid.crs_epsg,
        file_path=str(tif_path),
        mesh_path=str(mesh_path),
        bbox_wgs84=list(dem_grid.bounds_wgs84),
        stats_json=analysis.stats,
        data_origin=data_origin,
        engine_version=ENGINE_DISPLAY_NAME,
    )
    db.add(dem_model)
    db.flush()
    return dem_model


def create_interpolated_dem(
    db: Session,
    *,
    parcel: Parcel,
    method: str = "idw",
    resolution_m: float = 5.0,
    idw_power: float = 2.0,
    name: str | None = None,
) -> DEM:
    points = db.scalars(select(ElevationPoint).where(ElevationPoint.parcel_id == parcel.id)).all()
    if len(points) < 4:
        raise ValueError(
            f"La parcela tiene solo {len(points)} puntos de elevación; "
            "se requieren al menos 4 para interpolar un DEM."
        )

    pts_tuples = [(p.lon, p.lat, p.elevation_m) for p in points]
    dem_grid = interpolate_dem_from_points(
        pts_tuples,
        parcel.geom_polygon,
        method=method,  # type: ignore[arg-type]
        resolution_m=resolution_m,
        idw_power=idw_power,
    )
    label_method = method.upper()
    dem_name = (name or "").strip() or f"DEM {label_method} ({dem_grid.resolution_m} m)"
    origin = "synthetic_demo" if parcel.data_origin == "synthetic_demo" else "estimated"

    return _persist_dem_artifacts(
        db,
        parcel=parcel,
        dem_grid=dem_grid,
        name=dem_name,
        source_type="interpolated",
        interpolation_method=method,
        data_origin=origin,
    )


def create_uploaded_dem(
    db: Session,
    *,
    parcel: Parcel,
    file_bytes: bytes,
    filename: str,
    name: str | None = None,
    data_origin: str = "measured",
) -> DEM:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext not in {"tif", "tiff"}:
        raise ValueError("Solo se admiten archivos GeoTIFF (.tif o .tiff).")

    dem_grid = load_dem_geotiff(file_bytes, clip_polygon_wgs84=parcel.geom_polygon)
    dem_name = (name or "").strip() or filename.rsplit(".", 1)[0]
    return _persist_dem_artifacts(
        db,
        parcel=parcel,
        dem_grid=dem_grid,
        name=dem_name,
        source_type="uploaded_geotiff",
        interpolation_method=None,
        data_origin=data_origin,
    )


def get_dem_overlay_path(dem: DEM, layer: str) -> Path:
    allowed = {"elevation", "slope_deg", "slope_pct", "depressions", "flow_dir", "flow_acc"}
    if layer not in allowed:
        raise ValueError(f"Capa raster no soportada: {layer}")
    folder = Path(dem.file_path).parent
    path = folder / f"{layer}.png"
    if not path.exists():
        raise FileNotFoundError(f"Overlay '{layer}' no encontrado para el DEM {dem.id}")
    return path


def get_dem_mesh(dem: DEM) -> dict[str, Any]:
    if not dem.mesh_path or not Path(dem.mesh_path).exists():
        raise FileNotFoundError(f"Malla 3D no encontrada para el DEM {dem.id}")
    return dict(json.loads(Path(dem.mesh_path).read_text(encoding="utf-8")))


def delete_dem_artifacts(dem: DEM) -> None:
    folder = Path(dem.file_path).parent
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
