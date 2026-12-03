"""Pruebas de API para Fase 2: interpolación DEM, subida GeoTIFF, overlays PNG, malla 3D y RBAC."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from app.core.config import get_settings
from fastapi.testclient import TestClient
from hydrology_engine.interpolation import save_dem_geotiff
from hydrology_engine.synthetic_dems import make_v_valley_dem


def test_interpolate_dem_mesh_overlay_and_rbac(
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

    # Técnico y Productor NO pueden procesar DEMs (RBAC RF-11)
    for forbidden_headers in (tecnico_headers, productor_headers):
        r_forb = client.post(
            f"/api/v1/parcels/{pid}/dems/interpolate",
            headers=forbidden_headers,
            json={"method": "idw", "resolution_m": 10.0},
        )
        assert r_forb.status_code == 403

    # Analista genera DEM por interpolación IDW
    r_dem = client.post(
        f"/api/v1/parcels/{pid}/dems/interpolate",
        headers=analista_headers,
        json={"name": "DEM Prueba IDW", "method": "idw", "resolution_m": 10.0, "idw_power": 2.0},
    )
    assert r_dem.status_code == 201, r_dem.text
    dem = r_dem.json()
    dem_id = dem["id"]
    assert dem["crs_epsg"] == "EPSG:32614"
    assert dem["engine_version"].startswith("Motor de simulación v")
    assert dem["stats_json"]["elevation_max_m"] > dem["stats_json"]["elevation_min_m"]
    assert dem["stats_json"]["slope_deg_max"] > 0

    # Productor SÍ puede consultar el DEM, su malla 3D y sus overlays de su propia parcela
    r_list = client.get(f"/api/v1/parcels/{pid}/dems", headers=productor_headers)
    assert r_list.status_code == 200
    assert len(r_list.json()) == 1

    r_mesh = client.get(f"/api/v1/dems/{dem_id}/mesh", headers=productor_headers)
    assert r_mesh.status_code == 200
    mesh = r_mesh.json()
    assert mesh["nx"] >= 8
    assert mesh["ny"] >= 8
    assert len(mesh["elevations"]) == mesh["nx"] * mesh["ny"]
    assert "min_cell" in mesh and "max_cell" in mesh

    for layer in ("elevation", "slope_deg", "slope_pct", "depressions"):
        r_png = client.get(f"/api/v1/dems/{dem_id}/overlay/{layer}.png", headers=productor_headers)
        assert r_png.status_code == 200
        assert r_png.headers["content-type"] == "image/png"
        assert r_png.content[:8] == b"\x89PNG\r\n\x1a\n"

    # También probar método TIN
    r_tin = client.post(
        f"/api/v1/parcels/{pid}/dems/interpolate",
        headers=analista_headers,
        json={"method": "tin", "resolution_m": 12.0},
    )
    assert r_tin.status_code == 201, r_tin.text
    get_settings.cache_clear()


def test_upload_geotiff_dem(
    client: TestClient,
    auth_headers: Callable[[str, str], dict[str, str]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    admin_headers = auth_headers("admin@hidroagro.demo", "Admin123!")
    parcels = client.get("/api/v1/parcels", headers=admin_headers).json()
    pid = parcels[0]["id"]

    # Generar un GeoTIFF real sintético y subirlo por API
    synthetic = make_v_valley_dem(rows=25, cols=25, cell_size_m=10.0)
    tif_path = tmp_path / "valley.tif"
    save_dem_geotiff(synthetic, tif_path)

    r_up = client.post(
        f"/api/v1/parcels/{pid}/dems/upload",
        headers=admin_headers,
        files={"file": ("valley.tif", tif_path.read_bytes(), "image/tiff")},
        data={"name": "DEM GeoTIFF Valle Sintético", "data_origin": "synthetic_demo"},
    )
    assert r_up.status_code == 201, r_up.text
    dem = r_up.json()
    assert dem["source_type"] == "uploaded_geotiff"
    assert dem["name"] == "DEM GeoTIFF Valle Sintético"
    assert dem["stats_json"]["relief_m"] > 0

    # Eliminar DEM
    r_del = client.delete(f"/api/v1/dems/{dem['id']}", headers=admin_headers)
    assert r_del.status_code == 204
    get_settings.cache_clear()
