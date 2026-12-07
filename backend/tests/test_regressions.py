"""Pruebas de regresión para bugs detectados en escaneo de seguridad y robustez."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from app.core.config import get_settings
from fastapi.testclient import TestClient


def test_admin_cannot_self_deactivate_or_demote(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    headers = auth_headers("admin@hidroagro.demo", "Admin123!")
    me = client.get("/api/v1/auth/me", headers=headers).json()

    resp_deact = client.patch(
        f"/api/v1/users/{me['id']}",
        json={"is_active": False},
        headers=headers,
    )
    assert resp_deact.status_code == 400

    resp_demote = client.patch(
        f"/api/v1/users/{me['id']}",
        json={"role_name": "consulta"},
        headers=headers,
    )
    assert resp_demote.status_code == 400


def test_pdf_report_escapes_xml_special_chars_in_parcel_name(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    headers = auth_headers("admin@hidroagro.demo", "Admin123!")
    parcel_resp = client.post(
        "/api/v1/parcels",
        json={
            "name": "Rancho San José & Hijos <Lote 1>",
            "description": "Parcela con caracteres XML & < >",
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [-100.3420, 20.6620],
                        [-100.3400, 20.6620],
                        [-100.3400, 20.6638],
                        [-100.3420, 20.6638],
                        [-100.3420, 20.6620],
                    ]
                ],
            },
        },
        headers=headers,
    )
    assert parcel_resp.status_code == 201, parcel_resp.text
    parcel_id = parcel_resp.json()["id"]

    rep_resp = client.post(
        "/api/v1/reports/export",
        json={
            "parcel_id": parcel_id,
            "report_type": "completo",
            "file_format": "pdf",
        },
        headers=headers,
    )
    assert rep_resp.status_code == 201, rep_resp.text
    rep_id = rep_resp.json()["id"]

    dl_resp = client.get(f"/api/v1/reports/{rep_id}/download", headers=headers)
    assert dl_resp.status_code == 200
    assert dl_resp.content.startswith(b"%PDF")

    # Limpieza en cascada al borrar parcela
    del_resp = client.delete(f"/api/v1/parcels/{parcel_id}", headers=headers)
    assert del_resp.status_code == 204
    reports_dir = Path(get_settings().storage_dir) / "reports"
    remaining = list(reports_dir.glob(f"{rep_id}_*")) if reports_dir.exists() else []
    assert remaining == []


def test_compare_rejects_duplicate_simulation_ids(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    headers = auth_headers("admin@hidroagro.demo", "Admin123!")
    fake_id = str(uuid.uuid4())
    resp = client.post(
        "/api/v1/simulations/compare",
        json={"simulation_ids": [fake_id, fake_id]},
        headers=headers,
    )
    assert resp.status_code == 422


def test_corrupted_imports_and_invalid_batch_points_return_422(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    headers = auth_headers("admin@hidroagro.demo", "Admin123!")
    parcels = client.get("/api/v1/parcels", headers=headers).json()
    parcel_id = parcels[0]["id"]

    # ZIP corrupto -> 422 (no 500)
    resp_zip = client.post(
        "/api/v1/parcels/import-polygon",
        files={"file": ("corrupto.zip", b"not-a-zip-file", "application/zip")},
        headers=headers,
    )
    assert resp_zip.status_code == 422

    # KML malformado -> 422 (no 500)
    resp_kml = client.post(
        f"/api/v1/parcels/{parcel_id}/points/import",
        files={"file": ("roto.kml", b"<kml><unclosed>", "application/vnd.google-earth.kml+xml")},
        headers=headers,
    )
    assert resp_kml.status_code == 422

    # Coordenada inválida en batch -> 422 (no 500)
    resp_batch = client.post(
        f"/api/v1/parcels/{parcel_id}/points/batch",
        json={"points": [{"lat": 95.0, "lon": -100.3, "elevation_m": 1800.0}]},
        headers=headers,
    )
    assert resp_batch.status_code == 422

    # owner_id inexistente -> 404 (no 500 IntegrityError)
    resp_owner = client.patch(
        f"/api/v1/parcels/{parcel_id}",
        json={"owner_id": str(uuid.uuid4())},
        headers=headers,
    )
    assert resp_owner.status_code == 404


def test_simulation_edge_cases_cn_out_of_scs_lag_range_and_zero_runoff(
    client: TestClient,
    auth_headers: Callable[[str, str], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    headers = auth_headers("analista@hidroagro.demo", "Analista123!")

    parcels = client.get("/api/v1/parcels", headers=headers).json()
    pid = next(p for p in parcels if p["points_count"] > 10)["id"]
    dem_id = client.post(
        f"/api/v1/parcels/{pid}/dems/interpolate",
        headers=headers,
        json={"method": "idw", "resolution_m": 10.0},
    ).json()["id"]

    # CN 50 en AMC I -> CN ajustado 29.6 (< 30): antes devolvía 422 con SCS Lag
    resp = client.post(
        "/api/v1/simulations",
        headers=headers,
        json={
            "parcel_id": pid,
            "dem_id": dem_id,
            "scenario_type": "custom",
            "precipitation_mm": 60.0,
            "duration_min": 90.0,
            "cn_override": 50.0,
            "amc_condition": "I",
            "tc_method": "scs_lag",
        },
    )
    assert resp.status_code == 201, resp.text
    assert any("SCS Lag" in w for w in resp.json()["warnings_json"])

    # Lluvia menor que Ia: Q = 0 -> no debe reportarse tirante ni velocidad en el cauce
    resp_dry = client.post(
        "/api/v1/simulations",
        headers=headers,
        json={
            "parcel_id": pid,
            "dem_id": dem_id,
            "scenario_type": "custom",
            "precipitation_mm": 3.0,
            "duration_min": 60.0,
            "cn_override": 60.0,
        },
    )
    assert resp_dry.status_code == 201, resp_dry.text
    metrics = resp_dry.json()["summary_metrics"]
    assert metrics["scs_cn"]["runoff_mm"] == 0.0
    assert metrics["water_depth_m"] == 0.0
    assert metrics["velocity_m_s"] == 0.0
