"""Pruebas de API para Fase 7: comparador multi-escenario (RF-09) y reportes PDF/Excel (RF-10)."""

from __future__ import annotations

import io
from collections.abc import Callable
from pathlib import Path

import openpyxl
import pytest
from app.core.config import get_settings
from fastapi.testclient import TestClient


def test_compare_three_scenarios_and_export_pdf_excel_reports(
    client: TestClient,
    auth_headers: Callable[[str, str], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    analista_headers = auth_headers("analista@hidroagro.demo", "Analista123!")
    consulta_headers = auth_headers("consulta@hidroagro.demo", "Consulta123!")

    parcels = client.get("/api/v1/parcels", headers=analista_headers).json()
    demo_parcel = next(p for p in parcels if "El Marqués" in p["name"])
    pid = demo_parcel["id"]

    dem = client.post(
        f"/api/v1/parcels/{pid}/dems/interpolate",
        headers=analista_headers,
        json={"method": "idw", "resolution_m": 10.0},
    ).json()

    # 1. Ejecutar los 3 escenarios estándar (Baja / Media / Alta)
    r_std = client.post(
        "/api/v1/simulations/run-standard-scenarios",
        headers=analista_headers,
        json={"parcel_id": pid, "dem_id": dem["id"], "agricultural_period": "PV-2026"},
    )
    assert r_std.status_code == 201, r_std.text
    sims = r_std.json()
    assert len(sims) == 3

    # 2. Comparar los 3 escenarios (Consulta tiene acceso de lectura)
    r_cmp = client.post(
        "/api/v1/simulations/compare",
        headers=consulta_headers,
        json={"simulation_ids": [s["id"] for s in sims]},
    )
    assert r_cmp.status_code == 200, r_cmp.text
    cmp_data = r_cmp.json()
    assert len(cmp_data["items"]) == 3
    assert cmp_data["items"][0]["runoff_mm"] < cmp_data["items"][1]["runoff_mm"]
    assert cmp_data["items"][1]["runoff_mm"] < cmp_data["items"][2]["runoff_mm"]
    assert cmp_data["items"][2]["delta_runoff_vol_pct"] > 0
    assert len(cmp_data["period_summary"]) == 1

    # 3. Exportar reporte técnico completo en PDF
    high_sim_id = sims[2]["id"]
    r_pdf_meta = client.post(
        "/api/v1/reports/export",
        headers=consulta_headers,
        json={
            "parcel_id": pid,
            "simulation_id": high_sim_id,
            "report_type": "completo",
            "file_format": "pdf",
        },
    )
    assert r_pdf_meta.status_code == 201, r_pdf_meta.text
    pdf_rep = r_pdf_meta.json()
    r_pdf_dl = client.get(f"/api/v1/reports/{pdf_rep['id']}/download", headers=consulta_headers)
    assert r_pdf_dl.status_code == 200
    assert r_pdf_dl.headers["content-type"] == "application/pdf"
    assert r_pdf_dl.content[:4] == b"%PDF"
    assert len(r_pdf_dl.content) > 20_000  # contiene mapas, gráficas y tablas embebidas

    # 4. Exportar libro técnico completo en Excel (.xlsx)
    r_xls_meta = client.post(
        "/api/v1/reports/export",
        headers=consulta_headers,
        json={
            "parcel_id": pid,
            "simulation_id": high_sim_id,
            "report_type": "completo",
            "file_format": "xlsx",
        },
    )
    assert r_xls_meta.status_code == 201, r_xls_meta.text
    xls_rep = r_xls_meta.json()
    r_xls_dl = client.get(f"/api/v1/reports/{xls_rep['id']}/download", headers=consulta_headers)
    assert r_xls_dl.status_code == 200

    wb = openpyxl.load_workbook(io.BytesIO(r_xls_dl.content))
    expected_sheets = {
        "Resumen_Metadatos",
        "Topografia_DEM",
        "Agronomia_CN",
        "Precipitacion",
        "Simulacion_SCS_Racional",
        "Hidrograma",
        "Riesgo_5_Clases",
        "Vecinos_Afectados",
    }
    assert expected_sheets.issubset(set(wb.sheetnames))

    # Verificar historial de reportes
    r_list = client.get(f"/api/v1/reports?parcel_id={pid}", headers=consulta_headers)
    assert r_list.status_code == 200
    assert len(r_list.json()) == 2
    get_settings.cache_clear()
