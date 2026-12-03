"""Pruebas de API para Fase 6: riesgo inundación/erosión, parcelas vecinas y exportación PNG/PDF."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from app.core.config import get_settings
from fastapi.testclient import TestClient


def test_risk_evaluation_neighbor_impacts_and_map_exports(
    client: TestClient,
    auth_headers: Callable[[str, str], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    analista_headers = auth_headers("analista@hidroagro.demo", "Analista123!")
    productor_headers = auth_headers("productor@hidroagro.demo", "Productor123!")

    parcels = client.get("/api/v1/parcels", headers=analista_headers).json()
    demo_parcel = next(p for p in parcels if "El Marqués" in p["name"])
    pid = demo_parcel["id"]

    dem = client.post(
        f"/api/v1/parcels/{pid}/dems/interpolate",
        headers=analista_headers,
        json={"method": "idw", "resolution_m": 10.0},
    ).json()

    sim = client.post(
        "/api/v1/simulations",
        headers=analista_headers,
        json={"parcel_id": pid, "dem_id": dem["id"], "scenario_type": "high"},
    ).json()
    sim_id = sim["id"]

    # Evaluar riesgo con umbrales personalizados y paleta accesible
    r_risk = client.post(
        f"/api/v1/simulations/{sim_id}/risk",
        headers=analista_headers,
        json={
            "flood_thresholds": [0.15, 0.35, 0.55, 0.75],
            "erosion_thresholds": [0.2, 0.4, 0.6, 0.8],
            "palette": "accessible",
        },
    )
    assert r_risk.status_code == 200, r_risk.text
    risk = r_risk.json()
    assert risk["data_origin"] == "estimated"
    assert len(risk["flood"]["class_stats"]) == 5
    assert abs(sum(c["percentage"] for c in risk["flood"]["class_stats"]) - 100.0) < 0.2
    assert risk["erosion"]["is_relative_index"] is True
    assert len(risk["producer_alerts"]) >= 1

    # Detección de parcela vecina sur (colindante aguas abajo en el seed demo de Querétaro)
    impacts = client.get(
        f"/api/v1/simulations/{sim_id}/neighbor-impacts", headers=productor_headers
    ).json()
    assert len(impacts) >= 1
    assert "Vecina Sur" in impacts[0]["neighbor_parcel_name"]
    assert impacts[0]["estimated_inflow_volume_m3"] > 0

    # Overlays PNG de riesgo
    for layer in ("flood_risk", "erosion_index"):
        r_ov = client.get(
            f"/api/v1/simulations/{sim_id}/overlay/{layer}.png", headers=productor_headers
        )
        assert r_ov.status_code == 200
        assert r_ov.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Exportación cartográfica PNG y PDF (RF-07)
    r_png = client.get(
        f"/api/v1/simulations/{sim_id}/export-map?layer=flood_risk&format=png",
        headers=productor_headers,
    )
    assert r_png.status_code == 200
    assert r_png.headers["content-type"] == "image/png"
    assert r_png.content[:8] == b"\x89PNG\r\n\x1a\n"

    r_pdf = client.get(
        f"/api/v1/simulations/{sim_id}/export-map?layer=erosion_index&format=pdf",
        headers=productor_headers,
    )
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert r_pdf.content[:4] == b"%PDF"

    get_settings.cache_clear()
