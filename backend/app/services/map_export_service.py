"""Exportación cartográfica (PNG/PDF) con leyenda, norte, escala y metadatos (RF-07)."""

from __future__ import annotations

import io
from datetime import UTC, datetime
from pathlib import Path

import matplotlib
import numpy as np
import rasterio
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
from shapely.geometry import shape
from sqlalchemy.orm import Session

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from hydrology_engine import (  # noqa: E402
    RISK_CLASS_LABELS,
    UNCERTAINTY_NOTE,
    reproject_geometry,
)

from app.core.config import get_settings  # noqa: E402
from app.db.models import Simulation  # noqa: E402
from app.services.hydrology_service import load_dem_hydrology  # noqa: E402
from app.services.risk_service import (  # noqa: E402
    RISK_PALETTES_RGB,
    load_or_evaluate_risk,
)

LAYER_TITLES: dict[str, str] = {
    "flood_risk": "Mapa de Susceptibilidad a Inundación (5 clases)",
    "erosion_index": "Mapa de Índice Relativo de Erosión Hídrica (LS-RUSLE simplificado)",
    "runoff_volume": "Mapa de Volumen Acumulado de Escurrimiento (m³)",
    "ponding_depth": "Mapa de Profundidad Estimada de Encharcamiento (m)",
    "elevation": "Mapa de Elevación del Terreno (m.s.n.m.)",
    "flow_acc": "Mapa de Acumulación de Flujo (celdas drenantes)",
}


def render_cartographic_map(
    db: Session,
    *,
    sim: Simulation,
    layer: str = "flood_risk",
    fmt: str = "png",
    palette: str = "accessible",
) -> tuple[bytes, str]:
    """Renderiza un mapa cartográfico completo en PNG o PDF y devuelve (bytes, media_type)."""
    if fmt not in {"png", "pdf"}:
        raise ValueError("El formato de exportación debe ser 'png' o 'pdf'.")
    if layer not in LAYER_TITLES:
        raise ValueError(f"Capa no soportada para exportación: {layer}")

    settings = get_settings()
    sim_folder = Path(settings.storage_dir) / "simulations" / str(sim.id)
    dem_folder = Path(sim.dem.file_path).parent

    risk_data = load_or_evaluate_risk(db, sim)
    hydro_net = load_dem_hydrology(sim.dem)

    # Seleccionar GeoTIFF fuente
    tif_map = {
        "flood_risk": sim_folder / "flood_risk.tif",
        "erosion_index": sim_folder / "erosion_index.tif",
        "runoff_volume": sim_folder / "runoff_volume.tif",
        "ponding_depth": sim_folder / "ponding_depth.tif",
        "elevation": dem_folder / "dem.tif",
        "flow_acc": dem_folder / "flow_acc.tif",
    }
    tif_path = tif_map[layer]
    if not tif_path.exists():
        raise FileNotFoundError(f"Raster no disponible para la capa '{layer}'.")

    with rasterio.open(tif_path) as src:
        raw = src.read(1).astype(np.float64)
        bounds = src.bounds
        nodata = src.nodata

    if nodata is not None:
        raw = np.where(np.isclose(raw, nodata), np.nan, raw)
    if layer in {"flood_risk", "erosion_index"}:
        raw = np.where(raw <= 0, np.nan, raw)

    fig, ax = plt.subplots(figsize=(9.5, 7.2), dpi=220)
    try:
        fig.patch.set_facecolor("#ffffff")
        ax.set_facecolor("#f1f5f9")

        extent = (bounds.left, bounds.right, bounds.bottom, bounds.top)

        if layer in {"flood_risk", "erosion_index"}:
            rgb_list = RISK_PALETTES_RGB.get(palette, RISK_PALETTES_RGB["accessible"])
            norm_colors = [(r / 255.0, g / 255.0, b / 255.0) for r, g, b in rgb_list]
            cmap = ListedColormap(norm_colors)
            norm = BoundaryNorm([0.5, 1.5, 2.5, 3.5, 4.5, 5.5], cmap.N)
            ax.imshow(
                raw, extent=extent, origin="upper", cmap=cmap, norm=norm, interpolation="nearest"
            )

            stats_list = (
                risk_data["flood"]["class_stats"]
                if layer == "flood_risk"
                else risk_data["erosion"]["class_stats"]
            )
            handles = [
                Patch(
                    facecolor=norm_colors[idx],
                    edgecolor="#334155",
                    label=(
                        f"{label} — {stats_list[idx]['area_ha']:.2f} ha "
                        f"({stats_list[idx]['percentage']:.1f}%)"
                    ),
                )
                for idx, (_, _, label) in enumerate(RISK_CLASS_LABELS)
            ]
            ax.legend(
                handles=handles,
                title="Nivel de susceptibilidad",
                loc="lower right",
                fontsize=8,
                title_fontsize=8.5,
                framealpha=0.95,
                edgecolor="#94a3b8",
            )
        else:
            plot_arr = (
                np.log1p(np.maximum(0.0, raw)) if layer in {"runoff_volume", "flow_acc"} else raw
            )
            cmap_name = (
                "viridis"
                if layer == "elevation"
                else "cividis"
                if layer == "ponding_depth"
                else "plasma"
            )
            im = ax.imshow(
                plot_arr, extent=extent, origin="upper", cmap=cmap_name, interpolation="nearest"
            )
            cbar = fig.colorbar(im, ax=ax, shrink=0.78, pad=0.02)
            cbar.ax.tick_params(labelsize=8)
            cbar.set_label(
                "ln(1 + valor)" if layer in {"runoff_volume", "flow_acc"} else layer,
                fontsize=8.5,
            )

        # Superponer contorno de la parcela en UTM (Polygon o MultiPolygon)
        poly_utm = reproject_geometry(
            shape(sim.parcel.geom_polygon), src_epsg="EPSG:4326", dst_epsg=sim.dem.crs_epsg
        )
        poly_geoms = list(poly_utm.geoms) if hasattr(poly_utm, "geoms") else [poly_utm]
        for pg in poly_geoms:
            if hasattr(pg, "exterior"):
                px, py = pg.exterior.xy
                ax.plot(px, py, color="#0f172a", linewidth=1.6)

        # Superponer rutas de escurrimiento en UTM (LineString o MultiLineString)
        for feat in hydro_net.get("streams_geojson", {}).get("features", []):
            line_utm = reproject_geometry(
                shape(feat["geometry"]), src_epsg="EPSG:4326", dst_epsg=sim.dem.crs_epsg
            )
            is_main = bool(feat["properties"].get("is_main_channel"))
            line_geoms = list(line_utm.geoms) if hasattr(line_utm, "geoms") else [line_utm]
            for lg in line_geoms:
                lx, ly = lg.xy
                ax.plot(
                    lx,
                    ly,
                    color="#16a34a" if is_main else "#0284c7",
                    linewidth=2.0 if is_main else 1.0,
                    alpha=0.9,
                )

        # Flecha de Norte (esquina superior derecha)
        ax.annotate(
            "N",
            xy=(0.95, 0.94),
            xytext=(0.95, 0.83),
            xycoords="axes fraction",
            textcoords="axes fraction",
            ha="center",
            va="center",
            fontsize=11,
            fontweight="bold",
            color="#0f172a",
            arrowprops={"facecolor": "#0f172a", "width": 3, "headwidth": 10, "headlength": 10},
            bbox={
                "boxstyle": "round,pad=0.25",
                "facecolor": "white",
                "edgecolor": "#cbd5e1",
                "alpha": 0.9,
            },
        )

        # Barra de escala gráfica en metros (esquina inferior izquierda)
        span_x = bounds.right - bounds.left
        raw_bar = span_x * 0.22
        nice_steps = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000]
        bar_len = min(nice_steps, key=lambda s: abs(s - raw_bar))
        x0 = bounds.left + span_x * 0.05
        y0 = bounds.bottom + (bounds.top - bounds.bottom) * 0.06
        ax.plot([x0, x0 + bar_len], [y0, y0], color="#0f172a", linewidth=4)
        ax.text(
            x0 + bar_len / 2.0,
            y0 + (bounds.top - bounds.bottom) * 0.025,
            f"{bar_len} m",
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
            color="#0f172a",
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.8, "pad": 1.5},
        )

        ax.set_title(
            f"{LAYER_TITLES[layer]}\n"
            f"{sim.parcel.name} ({sim.parcel.area_ha:.2f} ha) · "
            f"Validación #{sim.validation_number}: {sim.name}",
            fontsize=10.5,
            fontweight="bold",
            pad=10,
        )
        ax.set_xlabel(f"Este UTM ({sim.dem.crs_epsg}) [m]", fontsize=8.5)
        ax.set_ylabel(f"Norte UTM ({sim.dem.crs_epsg}) [m]", fontsize=8.5)
        ax.tick_params(labelsize=7.5)
        ax.grid(True, linestyle=":", alpha=0.4, color="#64748b")

        # Metadatos y nota de incertidumbre al pie
        date_str = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        p_mm = sim.parameters_json.get("precipitation_mm")
        cn_val = sim.parameters_json.get("cn_adjusted")
        meta_text = (
            f"RESULTADO ESTIMADO · {sim.engine_version} · Fecha: {date_str} · "
            f"P={p_mm} mm, CN={cn_val}, AMC {sim.amc_condition}\n{UNCERTAINTY_NOTE}"
        )
        fig.text(
            0.5,
            0.015,
            meta_text,
            ha="center",
            va="bottom",
            fontsize=7.0,
            color="#334155",
            bbox={"facecolor": "#f8fafc", "edgecolor": "#cbd5e1", "pad": 4},
        )

        fig.tight_layout(rect=(0.0, 0.075, 1.0, 1.0))

        buf = io.BytesIO()
        fig.savefig(buf, format=fmt, dpi=220)
        media_type = "image/png" if fmt == "png" else "application/pdf"
        return buf.getvalue(), media_type
    finally:
        plt.close(fig)
