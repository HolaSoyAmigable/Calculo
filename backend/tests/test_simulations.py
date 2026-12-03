"""Pruebas de API para Fase 5: simulación SCS-CN, Racional, escenarios, Validación #N y RBAC."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from app.core.config import get_settings
from fastapi.testclient import TestClient


def test_simulation_scenarios_sensitivity_and_validation_card(
    client: TestClient,
    auth_headers: Callable[[str, str], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    analista_headers = auth_headers("analista@hidroagro.demo", "Analista123!")
    tecnico_headers = auth_headers("tecnico@hidroagro.demo", "Tecnico123!")
    productor_headers = auth_headers("productor@hidroagro.demo", "Productor123!")

    parcels = client.get("/api/v1/parcels", headers=analista_headers).json()
    demo_parcel = next(p for p in parcels if p["points_count"] > 10)
    pid = demo_parcel["id"]

    # Crear DEM por interpolación
    dem = client.post(
        f"/api/v1/parcels/{pid}/dems/interpolate",
        headers=analista_headers,
        json={"method": "idw", "resolution_m": 10.0},
    ).json()
    dem_id = dem["id"]

    # Técnico NO puede ejecutar simulaciones (RBAC RF-11)
    assert (
        client.post(
            "/api/v1/simulations",
            headers=tecnico_headers,
            json={"parcel_id": pid, "dem_id": dem_id, "scenario_type": "medium"},
        ).status_code
        == 403
    )

    # Ejecutar 3 escenarios (Baja, Media, Alta) y comprobar monotonicidad consistente
    runs = {}
    for sc in ("low", "medium", "high"):
        r = client.post(
            "/api/v1/simulations",
            headers=analista_headers,
            json={"parcel_id": pid, "dem_id": dem_id, "scenario_type": sc},
        )
        assert r.status_code == 201, r.text
        runs[sc] = r.json()

    q_low = runs["low"]["summary_metrics"]["scs_cn"]["runoff_mm"]
    q_med = runs["medium"]["summary_metrics"]["scs_cn"]["runoff_mm"]
    q_high = runs["high"]["summary_metrics"]["scs_cn"]["runoff_mm"]
    assert q_low < q_med < q_high

    # Validar trazabilidad: data_origin, engine_version, uncertainty_note y Validación #1..3
    assert runs["low"]["validation_number"] == 1
    assert runs["medium"]["validation_number"] == 2
    assert runs["high"]["validation_number"] == 3
    assert runs["high"]["data_origin"] == "estimated"
    assert runs["high"]["engine_version"].startswith("Motor de simulación v")
    assert "INCERTIDUMBRE" in runs["high"]["uncertainty_note"].upper()

    # Sensibilidad a CN: subir CN de 75 a 92 aumenta Q de forma consistente
    r_cn75 = client.post(
        "/api/v1/simulations",
        headers=analista_headers,
        json={
            "parcel_id": pid,
            "dem_id": dem_id,
            "scenario_type": "custom",
            "precipitation_mm": 60.0,
            "duration_min": 90.0,
            "cn_override": 75.0,
        },
    ).json()
    r_cn92 = client.post(
        "/api/v1/simulations",
        headers=analista_headers,
        json={
            "parcel_id": pid,
            "dem_id": dem_id,
            "scenario_type": "custom",
            "precipitation_mm": 60.0,
            "duration_min": 90.0,
            "cn_override": 92.0,
        },
    ).json()
    assert (
        r_cn92["summary_metrics"]["scs_cn"]["runoff_mm"]
        > r_cn75["summary_metrics"]["scs_cn"]["runoff_mm"]
    )

    # Productor puede ver la tarjeta Validación #N y overlays PNG de su parcela
    sim_id = runs["high"]["id"]
    r_card = client.get(f"/api/v1/simulations/{sim_id}/validation-card", headers=productor_headers)
    assert r_card.status_code == 200
    card = r_card.json()
    assert card["validation_number"] == 3
    assert card["data_origin"] == "estimated"
    assert len(card["hydrograph"]["discharge_m3_s"]) > 3
    assert "water_depth_m" in card["cross_section"]

    for layer in ("runoff_volume", "ponding_depth"):
        r_png = client.get(
            f"/api/v1/simulations/{sim_id}/overlay/{layer}.png",
            headers=productor_headers,
        )
        assert r_png.status_code == 200
        assert r_png.headers["content-type"] == "image/png"

    get_settings.cache_clear()
