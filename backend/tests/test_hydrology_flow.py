"""Pruebas de API para Fase 4: pit filling, dirección D8, acumulación y rutas de escurrimiento."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from app.core.config import get_settings
from fastapi.testclient import TestClient


def test_hydrology_flow_processing_and_overlays(
    client: TestClient,
    auth_headers: Callable[[str, str], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    analista_headers = auth_headers("analista@hidroagro.demo", "Analista123!")
    tecnico_headers = auth_headers("tecnico@hidroagro.demo", "Tecnico123!")
    consulta_headers = auth_headers("consulta@hidroagro.demo", "Consulta123!")

    parcels = client.get("/api/v1/parcels", headers=analista_headers).json()
    demo_parcel = next(p for p in parcels if p["points_count"] > 10)
    pid = demo_parcel["id"]

    # Crear DEM por interpolación IDW
    dem = client.post(
        f"/api/v1/parcels/{pid}/dems/interpolate",
        headers=analista_headers,
        json={"method": "idw", "resolution_m": 8.0},
    ).json()
    dem_id = dem["id"]

    # Técnico no puede ejecutar procesamiento hidrológico (RBAC RF-11)
    assert (
        client.post(
            f"/api/v1/dems/{dem_id}/hydrology/process",
            headers=tecnico_headers,
            json={"preserve_depressions": False},
        ).status_code
        == 403
    )

    # Analista procesa hidrología espacial
    r_proc = client.post(
        f"/api/v1/dems/{dem_id}/hydrology/process",
        headers=analista_headers,
        json={
            "preserve_depressions": False,
            "stream_threshold_cells": 25,
        },
    )
    assert r_proc.status_code == 200, r_proc.text
    net = r_proc.json()
    assert net["data_origin"] == "estimated"
    assert net["engine_version"].startswith("Motor de simulación v")
    assert net["stats"]["main_channel_length_m"] > 0
    assert len(net["streams_geojson"]["features"]) >= 1
    assert len(net["outlets_geojson"]["features"]) >= 1
    assert len(net["flow_paths_3d"]) >= 1

    # Consulta puede leer la red hidrológica y los overlays PNG de flow_dir y flow_acc
    r_get = client.get(f"/api/v1/dems/{dem_id}/hydrology", headers=consulta_headers)
    assert r_get.status_code == 200

    for layer in ("flow_dir", "flow_acc"):
        r_png = client.get(f"/api/v1/dems/{dem_id}/overlay/{layer}.png", headers=consulta_headers)
        assert r_png.status_code == 200
        assert r_png.headers["content-type"] == "image/png"
        assert r_png.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Re-procesar conservando depresiones reales
    r_keep = client.post(
        f"/api/v1/dems/{dem_id}/hydrology/process",
        headers=analista_headers,
        json={
            "preserve_depressions": True,
            "min_real_depression_depth_m": 0.2,
            "stream_threshold_cells": 25,
        },
    )
    assert r_keep.status_code == 200
    assert r_keep.json()["stats"]["preserve_depressions"] is True
    get_settings.cache_clear()
