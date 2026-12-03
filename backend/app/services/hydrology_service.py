"""Servicio de hidrología espacial: pit filling, dirección D8, acumulación y cauces (RF-05)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from hydrology_engine import (
    ENGINE_DISPLAY_NAME,
    UNCERTAINTY_NOTE,
    analyze_flow_network,
    load_dem_geotiff,
)
from PIL import Image
from sqlalchemy.orm import Session

from app.db.models import DEM
from app.services.dem_service import _apply_colormap

# 8 colores categóricos accesibles (inspirados en Okabe-Ito) para direcciones D8
D8_PALETTE: dict[int, tuple[int, int, int]] = {
    1: (230, 159, 0),  # E  - Naranja
    2: (86, 180, 233),  # SE - Azul cielo
    4: (0, 158, 115),  # S  - Verde azulado
    8: (240, 228, 66),  # SW - Amarillo
    16: (0, 114, 178),  # W  - Azul
    32: (213, 94, 0),  # NW - Bermellón
    64: (204, 121, 167),  # N  - Magenta
    128: (148, 163, 184),  # NE - Gris pizarra claro
}

# Escala logarítmica para acumulación de flujo (azul oscuro -> cian -> amarillo brillante)
FLOW_ACC_STOPS = np.array(
    [
        [15, 23, 42],
        [3, 105, 161],
        [6, 182, 212],
        [52, 211, 153],
        [250, 204, 21],
    ],
    dtype=np.float32,
)


def _render_d8_png(fdir: np.ndarray, valid_mask: np.ndarray) -> Image.Image:
    rows, cols = fdir.shape
    rgba = np.zeros((rows, cols, 4), dtype=np.uint8)
    for code, rgb in D8_PALETTE.items():
        mask = valid_mask & (fdir == code)
        rgba[mask, 0] = rgb[0]
        rgba[mask, 1] = rgb[1]
        rgba[mask, 2] = rgb[2]
        rgba[mask, 3] = 205
    return Image.fromarray(rgba, mode="RGBA")


def _save_single_band_tif(
    path: Path,
    arr: np.ndarray,
    *,
    crs_epsg: str,
    transform: Any,
    dtype: str,
    nodata: int | float,
) -> None:
    rows, cols = arr.shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=rows,
        width=cols,
        count=1,
        dtype=dtype,
        crs=crs_epsg,
        transform=transform,
        nodata=nodata,
        compress="deflate",
    ) as dst:
        dst.write(arr.astype(dtype), 1)


def process_dem_hydrology(
    db: Session,
    *,
    dem: DEM,
    preserve_depressions: bool = False,
    min_real_depression_depth_m: float = 0.25,
    stream_threshold_cells: int | None = None,
) -> dict[str, Any]:
    """Ejecuta D8, acumulación y extracción de cauces sobre un DEM existente."""
    dem_grid = load_dem_geotiff(dem.file_path)
    result = analyze_flow_network(
        dem_grid,
        preserve_depressions=preserve_depressions,
        min_real_depression_depth_m=min_real_depression_depth_m,
        stream_threshold_cells=stream_threshold_cells,
    )

    folder = Path(dem.file_path).parent
    valid = np.isfinite(dem_grid.elevation)

    # Persistir rasters derivados GeoTIFF para reutilizar en Fase 5 (enrutamiento) y Fase 6 (riesgo)
    _save_single_band_tif(
        folder / "flow_dir.tif",
        result.flow_direction,
        crs_epsg=dem_grid.crs_epsg,
        transform=dem_grid.transform,
        dtype="uint8",
        nodata=0,
    )
    _save_single_band_tif(
        folder / "flow_acc.tif",
        result.flow_accumulation,
        crs_epsg=dem_grid.crs_epsg,
        transform=dem_grid.transform,
        dtype="int32",
        nodata=0,
    )

    # Renderizar overlays PNG
    _render_d8_png(result.flow_direction, valid).save(folder / "flow_dir.png")
    log_acc = np.where(valid, np.log1p(result.flow_accumulation.astype(np.float32)), np.nan)
    _apply_colormap(log_acc, FLOW_ACC_STOPS, alpha_val=220).save(folder / "flow_acc.png")

    payload: dict[str, Any] = {
        "dem_id": str(dem.id),
        "data_origin": "estimated",
        "engine_version": ENGINE_DISPLAY_NAME,
        "uncertainty_note": UNCERTAINTY_NOTE,
        "stats": result.stats,
        "streams_geojson": result.streams_geojson,
        "convergences_geojson": result.convergences_geojson,
        "outlets_geojson": result.outlets_geojson,
        "flow_paths_3d": result.flow_paths_3d,
        "cross_section": result.cross_section,
    }

    hydro_path = folder / "hydrology_network.json"
    hydro_path.write_text(json.dumps(payload), encoding="utf-8")

    dem.hydrology_path = str(hydro_path)
    dem.hydrology_stats = result.stats
    db.flush()
    return payload


def load_dem_hydrology(dem: DEM) -> dict[str, Any]:
    if not dem.hydrology_path or not Path(dem.hydrology_path).exists():
        raise FileNotFoundError(
            "Este DEM aún no ha sido procesado hidrológicamente. "
            "Ejecuta POST /dems/{id}/hydrology/process primero."
        )
    return dict(json.loads(Path(dem.hydrology_path).read_text(encoding="utf-8")))
