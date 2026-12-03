"""Servicio de generación de reportes técnicos completos en PDF (ReportLab) y Excel (RF-10)."""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import matplotlib
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from hydrology_engine import ENGINE_DISPLAY_NAME, UNCERTAINTY_NOTE  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.models import DEM, Parcel, RainfallEvent, Report, Simulation  # noqa: E402
from app.services.agronomy_service import compute_parcel_agronomy  # noqa: E402
from app.services.map_export_service import render_cartographic_map  # noqa: E402
from app.services.risk_service import load_or_evaluate_risk  # noqa: E402

ORIGIN_LABELS: dict[str, str] = {
    "measured": "DATO MEDIDO",
    "synthetic_demo": "DEMO SINTÉTICO",
    "estimated": "RESULTADO ESTIMADO",
}


def _reports_dir() -> Path:
    settings = get_settings()
    folder = Path(settings.storage_dir) / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _render_hydrograph_chart_png(sim: Simulation) -> bytes:
    hg = sim.hydrograph_json or {}
    times = hg.get("times_min", [])
    rain = hg.get("rainfall_inc_mm", [])
    q = hg.get("discharge_m3_s", [])

    fig, ax1 = plt.subplots(figsize=(7.0, 3.2), dpi=180)
    try:
        ax1.plot(times, q, color="#0f766e", linewidth=2.2, label="Caudal Q (m³/s)")
        ax1.fill_between(times, q, color="#0f766e", alpha=0.18)
        ax1.set_xlabel("Tiempo (min)", fontsize=8.5)
        ax1.set_ylabel("Caudal Q (m³/s)", color="#0f766e", fontsize=8.5)
        ax1.tick_params(axis="both", labelsize=8)
        ax1.grid(True, linestyle=":", alpha=0.5)

        ax2 = ax1.twinx()
        dt = max(1.0, float(hg.get("dt_min", 5.0)))
        ax2.bar(times, rain, width=dt * 0.72, color="#0284c7", alpha=0.45, label="Lluvia (mm)")
        ax2.set_ylabel("Precipitación (mm)", color="#0284c7", fontsize=8.5)
        ax2.set_ylim(max(5.0, max(rain, default=1.0) * 2.4), 0.0)
        ax2.tick_params(axis="y", labelsize=8)

        ax1.set_title(
            f"Hietograma e Hidrograma SCS — Validación #{sim.validation_number} "
            "(RESULTADO ESTIMADO)",
            fontsize=9.5,
            fontweight="bold",
        )
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=180)
        return buf.getvalue()
    finally:
        plt.close(fig)


def _render_cross_section_chart_png(sim: Simulation) -> bytes:
    cs = sim.cross_section_json or {}
    dists = cs.get("distances_m", [])
    elevs = cs.get("elevations_m", [])
    wl = float(cs.get("water_level_m", 0.0))
    depth = float(cs.get("water_depth_m", 0.0))

    fig, ax = plt.subplots(figsize=(7.0, 2.8), dpi=180)
    try:
        if dists and elevs:
            min_z = min(elevs)
            ax.fill_between(dists, [min_z - 0.5] * len(dists), elevs, color="#b48250", alpha=0.72)
            ax.plot(dists, elevs, color="#78350f", linewidth=2.0, label="Perfil del cauce")
            if depth > 0:
                ax.fill_between(
                    dists,
                    elevs,
                    [max(z, wl) for z in elevs],
                    where=[wl > z for z in elevs],
                    color="#0ea5e9",
                    alpha=0.5,
                    label=f"Tirante estimado h = {depth:.2f} m",
                )
                ax.axhline(wl, color="#0284c7", linestyle="--", linewidth=1.2)
        ax.set_xlabel("Distancia transversal (m)", fontsize=8.5)
        ax.set_ylabel("Elevación (m.s.n.m.)", fontsize=8.5)
        ax.set_title(
            f"Sección transversal del cauce "
            f"(h={depth:.2f} m, v={cs.get('velocity_m_s', 0):.2f} m/s)",
            fontsize=9.5,
            fontweight="bold",
        )
        ax.legend(fontsize=7.5, loc="upper right")
        ax.grid(True, linestyle=":", alpha=0.5)
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=180)
        return buf.getvalue()
    finally:
        plt.close(fig)


def _styled_pdf_table(data: list[list[Any]], col_widths: list[float] | None = None) -> Table:
    tbl = Table(data, colWidths=col_widths, hAlign="LEFT")
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def _build_pdf_bytes(
    db: Session,
    *,
    parcel: Parcel,
    sim: Simulation | None,
    report_type: str,
) -> bytes:
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "HidroTitle",
        parent=styles["Title"],
        fontSize=15,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "HidroH2",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0f766e"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle("HidroBody", parent=styles["Normal"], fontSize=8.5, leading=12)
    note_style = ParagraphStyle(
        "HidroNote",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#475569"),
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    story: list[Any] = []

    now_str = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    story.append(Paragraph("HidroAgro — Reporte Técnico de Escurrimiento Superficial", title_style))
    story.append(
        Paragraph(
            f"<b>Parcela:</b> {xml_escape(parcel.name)} ({parcel.area_ha:.3f} ha / "
            f"{parcel.area_m2:,.1f} m²) · <b>CRS:</b> {xml_escape(parcel.utm_epsg)} · "
            f"<b>Tipo:</b> {xml_escape(report_type.upper())}<br/>"
            f"<b>Origen parcela:</b> "
            f"{xml_escape(ORIGIN_LABELS.get(parcel.data_origin, parcel.data_origin))} · "
            f"<b>Fecha:</b> {now_str} · <b>{xml_escape(ENGINE_DISPLAY_NAME)}</b>",
            body_style,
        )
    )
    story.append(Spacer(1, 8))

    # Sección 1: Agronomía y CN compuesto
    dom_hsg, prac_key, comp_cn, _ = compute_parcel_agronomy(db, parcel)
    if report_type in {"completo", "escurrimiento", "hidrologia"}:
        story.append(Paragraph("1. Características Agrícolas y Número de Curva (CN)", h2_style))
        story.append(
            _styled_pdf_table(
                [
                    ["Parámetro", "Valor", "Origen"],
                    [
                        "Superficie de la parcela",
                        f"{parcel.area_ha:.4f} ha ({parcel.area_m2:,.1f} m²)",
                        ORIGIN_LABELS.get(parcel.data_origin, parcel.data_origin),
                    ],
                    ["Grupo Hidrológico Dominante (HSG)", dom_hsg, "DATO REGISTRADO / INFERIDO"],
                    ["Práctica agrícola dominante", prac_key, "DATO REGISTRADO"],
                    [
                        "CN compuesto ponderado (AMC II)",
                        f"{comp_cn:.2f}",
                        "RESULTADO ESTIMADO (TR-55)",
                    ],
                ],
                col_widths=[2.5 * inch, 2.5 * inch, 2.1 * inch],
            )
        )
        story.append(Spacer(1, 6))

    # Sección 2: Topografía y DEM
    dem = (
        sim.dem
        if sim
        else db.scalar(select(DEM).where(DEM.parcel_id == parcel.id).order_by(desc(DEM.created_at)))
    )
    if dem is not None and report_type in {"completo", "topografia", "hidrologia"}:
        st = dem.stats_json
        story.append(Paragraph("2. Topografía, Pendientes y Depresiones (DEM)", h2_style))
        story.append(
            _styled_pdf_table(
                [
                    ["Métrica topográfica", "Valor", "Origen"],
                    [
                        "DEM / Resolución / CRS",
                        f"{dem.name} ({dem.resolution_m} m, {dem.crs_epsg})",
                        ORIGIN_LABELS.get(dem.data_origin, dem.data_origin),
                    ],
                    [
                        "Elevación mín / máx / desnivel",
                        (
                            f"{st.get('elevation_min_m')} m / "
                            f"{st.get('elevation_max_m')} m / {st.get('relief_m')} m"
                        ),
                        ORIGIN_LABELS.get(dem.data_origin, dem.data_origin),
                    ],
                    [
                        "Pendiente media / máxima",
                        (
                            f"{st.get('slope_pct_mean')}% ({st.get('slope_deg_mean')}°) / "
                            f"{st.get('slope_pct_max')}%"
                        ),
                        "RESULTADO ESTIMADO",
                    ],
                    [
                        "Depresiones (zonas bajas)",
                        (
                            f"{st.get('depression_area_ha')} ha · "
                            f"Vol. {st.get('depression_volume_m3')} m³"
                        ),
                        "RESULTADO ESTIMADO",
                    ],
                ],
                col_widths=[2.4 * inch, 2.8 * inch, 1.9 * inch],
            )
        )
        story.append(Spacer(1, 6))

    # Sección 3: Precipitación registrada (de esta parcela o general de estaciones)
    if report_type in {"completo", "precipitacion"}:
        events = db.scalars(
            select(RainfallEvent)
            .where(or_(RainfallEvent.parcel_id.is_(None), RainfallEvent.parcel_id == parcel.id))
            .order_by(desc(RainfallEvent.start_time))
            .limit(8)
        ).all()
        story.append(Paragraph("3. Registros Recientes de Precipitación Pluvial", h2_style))
        if events:
            rows = [
                ["Evento", "Fecha", "Lámina (mm)", "Intensidad (mm/h)", "Duración (min)", "Origen"]
            ]
            for ev in events:
                rows.append(
                    [
                        (ev.name or "Evento")[:30],
                        ev.start_time.strftime("%Y-%m-%d"),
                        f"{ev.total_depth_mm:.1f}",
                        f"{ev.intensity_mm_h:.1f}",
                        f"{ev.duration_min:.0f}",
                        ORIGIN_LABELS.get(ev.data_origin, ev.data_origin),
                    ]
                )
            story.append(
                _styled_pdf_table(
                    rows,
                    col_widths=[
                        1.8 * inch,
                        0.95 * inch,
                        0.9 * inch,
                        1.1 * inch,
                        0.95 * inch,
                        1.4 * inch,
                    ],
                )
            )
        else:
            story.append(Paragraph("Sin eventos históricos registrados.", body_style))
        story.append(Spacer(1, 6))

    # Sección 4: Simulación de Escurrimiento (SCS-CN, Racional, Hidrograma y Validación #N)
    if sim is not None and report_type in {"completo", "escurrimiento", "hidrologia"}:
        m = sim.summary_metrics
        scs = m["scs_cn"]
        rat = m["rational"]
        story.append(
            Paragraph(
                f"4. Resultados de Simulación — Validación #{sim.validation_number}: "
                f"{xml_escape(sim.name)} (RESULTADOS ESTIMADOS)",
                h2_style,
            )
        )
        story.append(
            _styled_pdf_table(
                [
                    ["Variable hidrológica", "Valor estimado", "Método / Referencia"],
                    [
                        "Precipitación total (P)",
                        f"{scs['precipitation_mm']:.2f} mm",
                        f"Escenario {sim.scenario_type}",
                    ],
                    [
                        "CN ajustado / Retención S",
                        f"CN = {scs['cn_adjusted']:.2f} / S = {scs['retention_s_mm']:.2f} mm",
                        f"AMC {sim.amc_condition}, λ={sim.lambda_ratio}",
                    ],
                    [
                        "Abstracción inicial efectiva (Ia)",
                        f"{scs['effective_initial_abstraction_mm']:.2f} mm",
                        "SCS-CN (NRCS TR-55)",
                    ],
                    [
                        "Infiltración continuada (Fa) / Total (P-Q)",
                        (
                            f"{scs['continuing_infiltration_mm']:.2f} mm / "
                            f"{scs['total_infiltration_and_abstractions_mm']:.2f} mm"
                        ),
                        "Balance hídrico",
                    ],
                    [
                        "Escurrimiento directo (Q)",
                        f"{scs['runoff_mm']:.2f} mm ({scs['runoff_volume_m3']:,.1f} m³)",
                        "SCS-CN (RESULTADO ESTIMADO)",
                    ],
                    [
                        "Caudal pico Hidrograma SCS (Qp)",
                        (
                            f"{m['hydrograph_peak_m3_s']:.3f} m³/s "
                            f"(Tp={m['hydrograph_time_to_peak_min']:.1f} min)"
                        ),
                        "UH Triangular SCS",
                    ],
                    [
                        "Caudal Método Racional / tc",
                        f"{rat['peak_discharge_m3_s']:.3f} m³/s · tc={rat['tc_min']:.1f} min",
                        f"Q=CiA/360 ({rat['tc_method']})",
                    ],
                    [
                        "Tirante y velocidad en cauce",
                        f"h = {m['water_depth_m']:.2f} m · v = {m['velocity_m_s']:.2f} m/s",
                        "Manning estimado",
                    ],
                ],
                col_widths=[2.4 * inch, 2.6 * inch, 2.1 * inch],
            )
        )
        story.append(Spacer(1, 6))

        if sim.warnings_json:
            for w in sim.warnings_json:
                story.append(Paragraph(f"• <b>Advertencia:</b> {xml_escape(str(w))}", body_style))
            story.append(Spacer(1, 4))

        hg_png = _render_hydrograph_chart_png(sim)
        story.append(RLImage(io.BytesIO(hg_png), width=6.7 * inch, height=3.05 * inch))
        story.append(Spacer(1, 4))

        cs_png = _render_cross_section_chart_png(sim)
        story.append(RLImage(io.BytesIO(cs_png), width=6.7 * inch, height=2.65 * inch))
        story.append(Spacer(1, 6))

    # Sección 5: Riesgo de Inundación y Erosión + Mapa Cartográfico Embebido
    if sim is not None and report_type in {"completo", "riesgo"}:
        risk = load_or_evaluate_risk(db, sim)
        story.append(
            Paragraph(
                "5. Zonas Susceptibles a Inundación y Erosión Hídrica (RESULTADOS ESTIMADOS)",
                h2_style,
            )
        )
        rows = [["Nivel", "Inundación (ha)", "Inundación (%)", "Erosión LS (ha)", "Erosión LS (%)"]]
        for f_cls, e_cls in zip(
            risk["flood"]["class_stats"], risk["erosion"]["class_stats"], strict=False
        ):
            rows.append(
                [
                    f_cls["label"],
                    f"{f_cls['area_ha']:.3f}",
                    f"{f_cls['percentage']:.1f}%",
                    f"{e_cls['area_ha']:.3f}",
                    f"{e_cls['percentage']:.1f}%",
                ]
            )
        story.append(
            _styled_pdf_table(
                rows, col_widths=[1.7 * inch, 1.35 * inch, 1.35 * inch, 1.35 * inch, 1.35 * inch]
            )
        )
        story.append(Spacer(1, 6))

        for alert in risk["producer_alerts"]:
            story.append(Paragraph(f"• {xml_escape(str(alert))}", body_style))
        story.append(Spacer(1, 6))

        # Mapa cartográfico embebido (con norte, escala gráfica y leyenda)
        map_png, _ = render_cartographic_map(db, sim=sim, layer="flood_risk", fmt="png")
        story.append(RLImage(io.BytesIO(map_png), width=6.8 * inch, height=5.15 * inch))
        story.append(Spacer(1, 6))

    # Pie con nota de incertidumbre obligatoria
    story.append(
        Paragraph(
            f"<b>{ENGINE_DISPLAY_NAME}</b> — {UNCERTAINTY_NOTE} "
            "Los datos etiquetados como DEMO SINTÉTICO corresponden a ejemplos académicos.",
            note_style,
        )
    )

    doc.build(story)
    return buf.getvalue()


def _style_sheet_header(ws: Any) -> None:
    fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    font = Font(bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="left", vertical="center")
    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(45, max(12, max_len + 3))


def _build_excel_bytes(
    db: Session,
    *,
    parcel: Parcel,
    sim: Simulation | None,
    report_type: str,
) -> bytes:
    wb = openpyxl.Workbook()

    # Hoja 1: Resumen y Metadatos
    ws = wb.active
    assert ws is not None
    ws.title = "Resumen_Metadatos"
    ws.append(["Campo", "Valor", "Origen de dato"])
    ws.append(["Parcela", parcel.name, ORIGIN_LABELS.get(parcel.data_origin, parcel.data_origin)])
    ws.append(
        [
            "Superficie (ha)",
            parcel.area_ha,
            ORIGIN_LABELS.get(parcel.data_origin, parcel.data_origin),
        ]
    )
    ws.append(
        [
            "Superficie (m²)",
            parcel.area_m2,
            ORIGIN_LABELS.get(parcel.data_origin, parcel.data_origin),
        ]
    )
    ws.append(["Proyección UTM", parcel.utm_epsg, "SISTEMA"])
    ws.append(["Tipo de reporte", report_type, "SISTEMA"])
    ws.append(["Motor hidrológico", ENGINE_DISPLAY_NAME, "SISTEMA"])
    ws.append(["Fecha generación (UTC)", datetime.now(UTC).isoformat(), "SISTEMA"])
    ws.append(["Nota de incertidumbre", UNCERTAINTY_NOTE, "ADVERTENCIA"])
    _style_sheet_header(ws)

    # Hoja 2: Topografía DEM
    dem = (
        sim.dem
        if sim
        else db.scalar(select(DEM).where(DEM.parcel_id == parcel.id).order_by(desc(DEM.created_at)))
    )
    if dem is not None:
        ws_dem = wb.create_sheet("Topografia_DEM")
        ws_dem.append(["Métrica", "Valor", "Unidad", "Origen"])
        st = dem.stats_json
        ws_dem.append(
            ["Nombre DEM", dem.name, "-", ORIGIN_LABELS.get(dem.data_origin, dem.data_origin)]
        )
        ws_dem.append(
            [
                "Resolución",
                dem.resolution_m,
                "m",
                ORIGIN_LABELS.get(dem.data_origin, dem.data_origin),
            ]
        )
        ws_dem.append(
            [
                "Elevación mínima",
                st.get("elevation_min_m"),
                "m.s.n.m.",
                ORIGIN_LABELS.get(dem.data_origin, dem.data_origin),
            ]
        )
        ws_dem.append(
            [
                "Elevación máxima",
                st.get("elevation_max_m"),
                "m.s.n.m.",
                ORIGIN_LABELS.get(dem.data_origin, dem.data_origin),
            ]
        )
        ws_dem.append(["Pendiente media", st.get("slope_pct_mean"), "%", "RESULTADO ESTIMADO"])
        ws_dem.append(["Pendiente máxima", st.get("slope_pct_max"), "%", "RESULTADO ESTIMADO"])
        ws_dem.append(
            ["Área depresiones", st.get("depression_area_ha"), "ha", "RESULTADO ESTIMADO"]
        )
        ws_dem.append(
            ["Volumen depresiones", st.get("depression_volume_m3"), "m³", "RESULTADO ESTIMADO"]
        )
        _style_sheet_header(ws_dem)

    # Hoja 3: Agronomía y CN
    dom_hsg, prac_key, comp_cn, _ = compute_parcel_agronomy(db, parcel)
    ws_ag = wb.create_sheet("Agronomia_CN")
    ws_ag.append(["Parámetro", "Valor", "Origen"])
    ws_ag.append(["HSG Dominante", dom_hsg, "REGISTRADO / INFERIDO"])
    ws_ag.append(["Práctica agrícola", prac_key, "REGISTRADO"])
    ws_ag.append(["CN Compuesto (AMC II)", comp_cn, "RESULTADO ESTIMADO (TR-55)"])
    _style_sheet_header(ws_ag)

    # Hoja 4: Precipitación
    ws_rain = wb.create_sheet("Precipitacion")
    ws_rain.append(
        ["Evento", "Inicio", "Lámina (mm)", "Intensidad (mm/h)", "Duración (min)", "Origen"]
    )
    events = db.scalars(
        select(RainfallEvent)
        .where(or_(RainfallEvent.parcel_id.is_(None), RainfallEvent.parcel_id == parcel.id))
        .order_by(desc(RainfallEvent.start_time))
        .limit(100)
    ).all()
    for ev in events:
        ws_rain.append(
            [
                ev.name or "Evento",
                ev.start_time.isoformat(),
                ev.total_depth_mm,
                ev.intensity_mm_h,
                ev.duration_min,
                ORIGIN_LABELS.get(ev.data_origin, ev.data_origin),
            ]
        )
    _style_sheet_header(ws_rain)

    # Hojas 5, 6, 7 y 8: Simulación, Hidrograma, Riesgo y Vecinos
    if sim is not None:
        m = sim.summary_metrics
        scs = m["scs_cn"]
        rat = m["rational"]
        ws_sim = wb.create_sheet("Simulacion_SCS_Racional")
        ws_sim.append(["Parámetro", "Valor", "Unidad", "Origen"])
        ws_sim.append(["Validación #", sim.validation_number, "-", "RESULTADO ESTIMADO"])
        ws_sim.append(["Escenario", sim.name, "-", "RESULTADO ESTIMADO"])
        ws_sim.append(["Precipitación P", scs["precipitation_mm"], "mm", "ENTRADA"])
        ws_sim.append(["CN ajustado", scs["cn_adjusted"], "-", "RESULTADO ESTIMADO"])
        ws_sim.append(["Retención potencial S", scs["retention_s_mm"], "mm", "RESULTADO ESTIMADO"])
        ws_sim.append(
            [
                "Abstracción inicial Ia",
                scs["effective_initial_abstraction_mm"],
                "mm",
                "RESULTADO ESTIMADO",
            ]
        )
        ws_sim.append(
            [
                "Infiltración continuada Fa",
                scs["continuing_infiltration_mm"],
                "mm",
                "RESULTADO ESTIMADO",
            ]
        )
        ws_sim.append(["Escurrimiento directo Q", scs["runoff_mm"], "mm", "RESULTADO ESTIMADO"])
        ws_sim.append(
            ["Volumen escurrimiento", scs["runoff_volume_m3"], "m³", "RESULTADO ESTIMADO"]
        )
        ws_sim.append(["Caudal pico SCS", m["hydrograph_peak_m3_s"], "m³/s", "RESULTADO ESTIMADO"])
        ws_sim.append(
            ["Caudal pico Racional", rat["peak_discharge_m3_s"], "m³/s", "RESULTADO ESTIMADO"]
        )
        ws_sim.append(["Tiempo de concentración tc", rat["tc_min"], "min", "RESULTADO ESTIMADO"])
        ws_sim.append(["Tirante estimado Manning", m["water_depth_m"], "m", "RESULTADO ESTIMADO"])
        _style_sheet_header(ws_sim)

        ws_hg = wb.create_sheet("Hidrograma")
        ws_hg.append(
            ["Tiempo (min)", "Lluvia inc. (mm)", "Lluvia efectiva (mm)", "Caudal Q (m³/s)"]
        )
        hg = sim.hydrograph_json
        for t, r_mm, ef_mm, q_val in zip(
            hg.get("times_min", []),
            hg.get("rainfall_inc_mm", []),
            hg.get("effective_rainfall_inc_mm", []),
            hg.get("discharge_m3_s", []),
            strict=False,
        ):
            ws_hg.append([t, r_mm, ef_mm, q_val])
        _style_sheet_header(ws_hg)

        risk = load_or_evaluate_risk(db, sim)
        ws_risk = wb.create_sheet("Riesgo_5_Clases")
        ws_risk.append(
            [
                "Nivel",
                "Inundación (ha)",
                "Inundación (%)",
                "Erosión LS (ha)",
                "Erosión LS (%)",
                "Origen",
            ]
        )
        for f_c, e_c in zip(
            risk["flood"]["class_stats"], risk["erosion"]["class_stats"], strict=False
        ):
            ws_risk.append(
                [
                    f_c["label"],
                    f_c["area_ha"],
                    f_c["percentage"],
                    e_c["area_ha"],
                    e_c["percentage"],
                    "RESULTADO ESTIMADO",
                ]
            )
        _style_sheet_header(ws_risk)

        ws_nb = wb.create_sheet("Vecinos_Afectados")
        ws_nb.append(
            [
                "Parcela vecina",
                "Distancia (m)",
                "Vol. entrada est. (m³)",
                "Qp est. (m³/s)",
                "Alerta",
            ]
        )
        for imp in risk["neighbor_impacts"]:
            ws_nb.append(
                [
                    imp["neighbor_parcel_name"],
                    imp["distance_m"],
                    imp["estimated_inflow_volume_m3"],
                    imp["estimated_inflow_peak_m3_s"],
                    imp["alert_message"],
                ]
            )
        _style_sheet_header(ws_nb)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def create_and_store_report(
    db: Session,
    *,
    parcel: Parcel,
    sim: Simulation | None,
    user_id: uuid.UUID | None,
    report_type: str = "completo",
    file_format: str = "pdf",
) -> Report:
    if file_format == "pdf":
        raw_bytes = _build_pdf_bytes(db, parcel=parcel, sim=sim, report_type=report_type)
    elif file_format == "xlsx":
        raw_bytes = _build_excel_bytes(db, parcel=parcel, sim=sim, report_type=report_type)
    else:
        raise ValueError("Formato de reporte no soportado. Usa 'pdf' o 'xlsx'.")

    rep_id = uuid.uuid4()
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    val_part = f"_val{sim.validation_number}" if sim else ""
    file_name = f"reporte_{report_type}{val_part}_{stamp}.{file_format}"
    file_path = _reports_dir() / f"{rep_id}_{file_name}"
    file_path.write_bytes(raw_bytes)

    report = Report(
        id=rep_id,
        parcel_id=parcel.id,
        simulation_id=sim.id if sim else None,
        generated_by=user_id,
        report_type=report_type,
        file_format=file_format,
        file_name=file_name,
        file_path=str(file_path),
        engine_version=ENGINE_DISPLAY_NAME,
    )
    db.add(report)
    db.flush()
    return report
