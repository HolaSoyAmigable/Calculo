"""Servicio de susceptibilidad a inundación, índice de erosión e impacto a vecinos (RF-08)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from hydrology_engine import (
    DEFAULT_CLASS_THRESHOLDS,
    ENGINE_DISPLAY_NAME,
    UNCERTAINTY_NOTE,
    compute_erosion_index,
    compute_flood_susceptibility,
    compute_slope,
    load_dem_geotiff,
    reproject_geometry,
)
from PIL import Image
from shapely.geometry import Point, shape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import LandCover, Parcel, Simulation, SimulationResult
from app.services.hydrology_service import load_dem_hydrology

# Paletas discretas de 5 clases (1=Muy baja .. 5=Muy alta), todas aptas para daltonismo
RISK_PALETTES_RGB: dict[str, list[tuple[int, int, int]]] = {
    # Azul -> Cian -> Amarillo -> Naranja -> Magenta (evita rojo-verde)
    "accessible": [
        (37, 99, 235),
        (6, 182, 212),
        (250, 204, 21),
        (249, 115, 22),
        (192, 38, 211),
    ],
    # Hidrológica monocromática azul-violeta
    "hydro_blue": [
        (186, 230, 253),
        (56, 189, 248),
        (14, 165, 233),
        (37, 99, 235),
        (109, 40, 217),
    ],
    # Térmica Viridis-Plasma de alto contraste
    "thermal": [
        (49, 104, 142),
        (53, 183, 121),
        (253, 231, 37),
        (249, 115, 22),
        (185, 28, 28),
    ],
}


def palette_hex_list(palette: str) -> list[str]:
    colors = RISK_PALETTES_RGB.get(palette, RISK_PALETTES_RGB["accessible"])
    return [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in colors]


def _render_class_png(class_grid: np.ndarray, palette: str = "accessible") -> Image.Image:
    colors = RISK_PALETTES_RGB.get(palette, RISK_PALETTES_RGB["accessible"])
    rows, cols = class_grid.shape
    rgba = np.zeros((rows, cols, 4), dtype=np.uint8)
    for idx, (r, g, b) in enumerate(colors, start=1):
        mask = class_grid == idx
        rgba[mask, 0] = r
        rgba[mask, 1] = g
        rgba[mask, 2] = b
        rgba[mask, 3] = 222
    return Image.fromarray(rgba, mode="RGBA")


def _save_uint8_tif(path: Path, arr: np.ndarray, crs_epsg: str, transform: Any) -> None:
    rows, cols = arr.shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=rows,
        width=cols,
        count=1,
        dtype="uint8",
        crs=crs_epsg,
        transform=transform,
        nodata=0,
        compress="deflate",
    ) as dst:
        dst.write(arr.astype(np.uint8), 1)


def detect_neighbor_impacts(db: Session, sim: Simulation) -> list[dict[str, Any]]:
    """Detecta parcelas vecinas que podrían recibir escurrimiento desde salidas de esta parcela."""
    parcel = sim.parcel
    utm_epsg = parcel.utm_epsg
    hydro_net = load_dem_hydrology(sim.dem)
    outlets = hydro_net.get("outlets_geojson", {}).get("features", [])
    if not outlets:
        return []

    other_parcels = db.scalars(select(Parcel).where(Parcel.id != parcel.id)).all()
    if not other_parcels:
        return []

    total_vol = float(sim.summary_metrics.get("scs_cn", {}).get("runoff_volume_m3", 0.0))
    peak_q = float(sim.summary_metrics.get("hydrograph_peak_m3_s", 0.0))
    total_acc_out = sum(max(1, int(o["properties"].get("accumulation_cells", 1))) for o in outlets)

    # Convertir salidas a UTM
    outlet_pts_utm = []
    for o in outlets:
        lon, lat = o["geometry"]["coordinates"]
        pt_utm = reproject_geometry(Point(lon, lat), src_epsg="EPSG:4326", dst_epsg=utm_epsg)
        acc = max(1, int(o["properties"].get("accumulation_cells", 1)))
        outlet_pts_utm.append((pt_utm, acc))

    impacts: list[dict[str, Any]] = []
    buffer_m = 45.0  # radio de influencia inmediata aguas abajo en frontera de parcela

    for other in other_parcels:
        # Filtro rápido por distancia de centroides (< 5 km)
        if (
            abs(other.centroid_lat - parcel.centroid_lat) > 0.05
            or abs(other.centroid_lon - parcel.centroid_lon) > 0.05
        ):
            continue

        other_poly_utm = reproject_geometry(
            shape(other.geom_polygon), src_epsg="EPSG:4326", dst_epsg=utm_epsg
        )
        affecting = []
        min_dist = float("inf")
        for pt_utm, acc in outlet_pts_utm:
            d = float(pt_utm.distance(other_poly_utm))
            if d <= buffer_m:
                affecting.append(acc)
                min_dist = min(min_dist, d)

        if affecting:
            share = min(1.0, sum(affecting) / max(1, total_acc_out))
            est_vol = round(total_vol * share, 1)
            est_q = round(peak_q * share, 4)
            impacts.append(
                {
                    "neighbor_parcel_id": str(other.id),
                    "neighbor_parcel_name": other.name,
                    "distance_m": round(min_dist, 1),
                    "outlets_affecting_count": len(affecting),
                    "estimated_inflow_volume_m3": est_vol,
                    "estimated_inflow_peak_m3_s": est_q,
                    "alert_message": (
                        f"Posible descarga hacia parcela colindante '{other.name}' "
                        f"(a {min_dist:.1f} m del punto de salida): ~{est_vol:.0f} m³ estimados "
                        f"(Qp ≈ {est_q:.3f} m³/s)."
                    ),
                }
            )

    impacts.sort(key=lambda x: x["estimated_inflow_volume_m3"], reverse=True)
    return impacts


def _upsert_sim_result(
    db: Session,
    *,
    sim_id: Any,
    layer_type: str,
    file_path: Path,
    preview_png_path: Path,
    stats_json: dict[str, Any],
) -> None:
    existing = db.scalar(
        select(SimulationResult).where(
            SimulationResult.simulation_id == sim_id,
            SimulationResult.layer_type == layer_type,
        )
    )
    if existing is None:
        db.add(
            SimulationResult(
                simulation_id=sim_id,
                layer_type=layer_type,
                file_path=str(file_path),
                preview_png_path=str(preview_png_path),
                stats_json=stats_json,
                data_origin="estimated",
            )
        )
    else:
        existing.file_path = str(file_path)
        existing.preview_png_path = str(preview_png_path)
        existing.stats_json = stats_json


def evaluate_simulation_risk(
    db: Session,
    *,
    sim: Simulation,
    flood_thresholds: list[float] | None = None,
    erosion_thresholds: list[float] | None = None,
    palette: str = "accessible",
) -> dict[str, Any]:
    """Evalúa susceptibilidad a inundación, índice de erosión y afectación a vecinos (RF-08)."""
    settings = get_settings()
    dem = sim.dem
    dem_grid = load_dem_geotiff(dem.file_path)
    dem_folder = Path(dem.file_path).parent
    sim_folder = Path(settings.storage_dir) / "simulations" / str(sim.id)
    sim_folder.mkdir(parents=True, exist_ok=True)

    slope_deg, _ = compute_slope(dem_grid.elevation, dem_grid.resolution_m)

    with rasterio.open(dem_folder / "flow_acc.tif") as src_acc:
        facc = src_acc.read(1)
    with rasterio.open(sim_folder / "runoff_volume.tif") as src_vol:
        acc_vol = src_vol.read(1).astype(np.float32)
        acc_vol = np.where(acc_vol <= -9000.0, np.nan, acc_vol)
    with rasterio.open(sim_folder / "ponding_depth.tif") as src_pond:
        pond_m = src_pond.read(1).astype(np.float32)
        pond_m = np.where(pond_m <= -9000.0, np.nan, pond_m)

    # Cobertura vegetal promedio ponderada de la parcela para factor C de erosión
    covers = db.scalars(select(LandCover).where(LandCover.parcel_id == sim.parcel_id)).all()
    if covers:
        total_w = sum(c.area_fraction for c in covers) or 1.0
        avg_veg_pct = sum(c.vegetation_cover_pct * c.area_fraction for c in covers) / total_w
    else:
        avg_veg_pct = 65.0

    flood_res = compute_flood_susceptibility(
        slope_deg=slope_deg,
        flow_accumulation=facc,
        accumulated_volume_m3=acc_vol,
        ponding_depth_m=pond_m,
        cell_size_m=dem_grid.resolution_m,
        thresholds=flood_thresholds or list(DEFAULT_CLASS_THRESHOLDS),
    )
    erosion_res = compute_erosion_index(
        slope_deg=slope_deg,
        flow_accumulation=facc,
        cell_size_m=dem_grid.resolution_m,
        vegetation_cover_pct=avg_veg_pct,
        thresholds=erosion_thresholds or list(DEFAULT_CLASS_THRESHOLDS),
    )

    # Guardar GeoTIFF y PNG coloreados
    flood_tif = sim_folder / "flood_risk.tif"
    flood_png = sim_folder / "flood_risk.png"
    erosion_tif = sim_folder / "erosion_index.tif"
    erosion_png = sim_folder / "erosion_index.png"

    _save_uint8_tif(flood_tif, flood_res.class_grid, dem_grid.crs_epsg, dem_grid.transform)
    _render_class_png(flood_res.class_grid, palette=palette).save(flood_png)
    _save_uint8_tif(erosion_tif, erosion_res.class_grid, dem_grid.crs_epsg, dem_grid.transform)
    _render_class_png(erosion_res.class_grid, palette=palette).save(erosion_png)

    # Grilla submuestreada alineada con la malla 3D del DEM (max_dim=120)
    rows, cols = dem_grid.shape
    step = max(1, int(math.ceil(max(rows, cols) / 120)))
    flood_sub = flood_res.class_grid[::step, ::step]
    erosion_sub = erosion_res.class_grid[::step, ::step]

    neighbor_impacts = detect_neighbor_impacts(db, sim)

    # Alertas resumidas en lenguaje claro para el Productor agrícola
    producer_alerts: list[str] = []
    if flood_res.high_risk_area_ha > 0:
        producer_alerts.append(
            f"Inundación / Encharcamiento: {flood_res.high_risk_area_ha:.2f} ha "
            f"({flood_res.high_risk_pct:.1f}%) requieren atención en partes bajas y cauces."
        )
    if erosion_res.high_risk_area_ha > 0:
        producer_alerts.append(
            f"Erosión potencial (índice relativo): {erosion_res.high_risk_area_ha:.2f} ha "
            f"({erosion_res.high_risk_pct:.1f}%) en zonas de mayor pendiente."
        )
    for imp in neighbor_impacts:
        producer_alerts.append(imp["alert_message"])
    if not producer_alerts:
        producer_alerts.append("Sin alertas críticas de inundación o erosión bajo este escenario.")

    prefix = settings.api_v1_prefix
    payload: dict[str, Any] = {
        "simulation_id": str(sim.id),
        "parcel_id": str(sim.parcel_id),
        "parcel_name": sim.parcel.name,
        "palette": palette,
        "palette_hex": palette_hex_list(palette),
        "data_origin": "estimated",
        "engine_version": ENGINE_DISPLAY_NAME,
        "uncertainty_note": UNCERTAINTY_NOTE,
        "flood": {
            "thresholds": flood_res.thresholds,
            "total_area_ha": flood_res.total_area_ha,
            "high_risk_area_ha": flood_res.high_risk_area_ha,
            "high_risk_pct": flood_res.high_risk_pct,
            "class_stats": flood_res.class_stats,
            "attention_alerts": flood_res.attention_alerts,
        },
        "erosion": {
            "is_relative_index": True,
            "vegetation_cover_pct": round(avg_veg_pct, 1),
            "thresholds": erosion_res.thresholds,
            "total_area_ha": erosion_res.total_area_ha,
            "high_risk_area_ha": erosion_res.high_risk_area_ha,
            "high_risk_pct": erosion_res.high_risk_pct,
            "class_stats": erosion_res.class_stats,
            "attention_alerts": erosion_res.attention_alerts,
        },
        "neighbor_impacts": neighbor_impacts,
        "producer_alerts": producer_alerts,
        "mesh_risk_classes": {
            "nx": int(flood_sub.shape[1]),
            "ny": int(flood_sub.shape[0]),
            "flood_classes": [int(v) for v in flood_sub.ravel()],
            "erosion_classes": [int(v) for v in erosion_sub.ravel()],
        },
        "overlay_urls": {
            "flood_risk": f"{prefix}/simulations/{sim.id}/overlay/flood_risk.png",
            "erosion_index": f"{prefix}/simulations/{sim.id}/overlay/erosion_index.png",
        },
    }

    (sim_folder / "risk_summary.json").write_text(json.dumps(payload), encoding="utf-8")

    _upsert_sim_result(
        db,
        sim_id=sim.id,
        layer_type="flood_risk",
        file_path=flood_tif,
        preview_png_path=flood_png,
        stats_json=payload["flood"],
    )
    _upsert_sim_result(
        db,
        sim_id=sim.id,
        layer_type="erosion_index",
        file_path=erosion_tif,
        preview_png_path=erosion_png,
        stats_json=payload["erosion"],
    )
    db.flush()
    return payload


def load_or_evaluate_risk(
    db: Session, sim: Simulation, *, commit: bool = True
) -> dict[str, Any]:
    settings = get_settings()
    path = Path(settings.storage_dir) / "simulations" / str(sim.id) / "risk_summary.json"
    if path.exists():
        return dict(json.loads(path.read_text(encoding="utf-8")))
    data = evaluate_simulation_risk(db, sim=sim)
    if commit:
        db.commit()
    return data
