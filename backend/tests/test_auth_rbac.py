"""Pruebas de autenticación JWT, refresh/logout y matriz RBAC (RF-11)."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient


def test_health_reports_engine_version(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["engine_display_name"].startswith("Motor de simulación v")
    # Cabeceras de seguridad HTTP (RF-11)
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"


def test_login_refresh_and_logout_flow(client: TestClient) -> None:
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@hidroagro.demo", "password": "Admin123!"},
    )
    assert login_resp.status_code == 200
    data = login_resp.json()
    assert data["user"]["role"]["name"] == "admin"

    # Perfil actual
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "admin@hidroagro.demo"

    # Rotación de refresh token
    ref_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": data["refresh_token"]},
    )
    assert ref_resp.status_code == 200
    new_data = ref_resp.json()

    # Reutilizar refresh token viejo falla (fue revocado al rotar)
    reuse_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": data["refresh_token"]},
    )
    assert reuse_resp.status_code == 401

    # Logout revoca el nuevo refresh token
    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_data["refresh_token"]},
        headers={"Authorization": f"Bearer {new_data['access_token']}"},
    )
    assert logout_resp.status_code == 204
    after_logout = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_data["refresh_token"]},
    )
    assert after_logout.status_code == 401


def test_rbac_user_management_admin_only(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    admin_headers = auth_headers("admin@hidroagro.demo", "Admin123!")
    tecnico_headers = auth_headers("tecnico@hidroagro.demo", "Tecnico123!")
    consulta_headers = auth_headers("consulta@hidroagro.demo", "Consulta123!")

    assert client.get("/api/v1/users", headers=admin_headers).status_code == 200
    assert client.get("/api/v1/users", headers=tecnico_headers).status_code == 403
    assert client.get("/api/v1/users", headers=consulta_headers).status_code == 403

    # Admin puede crear un usuario nuevo
    create_resp = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "nuevo.analista@hidroagro.demo",
            "full_name": "Nuevo Analista",
            "password": "Password123!",
            "role_name": "analista",
        },
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["role"]["name"] == "analista"


def test_rbac_parcel_visibility_and_write_permissions(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    productor_headers = auth_headers("productor@hidroagro.demo", "Productor123!")
    analista_headers = auth_headers("analista@hidroagro.demo", "Analista123!")
    consulta_headers = auth_headers("consulta@hidroagro.demo", "Consulta123!")

    # El productor solo ve su parcela asignada (1 de las 2 del seed)
    prod_parcels = client.get("/api/v1/parcels", headers=productor_headers).json()
    all_parcels = client.get("/api/v1/parcels", headers=analista_headers).json()
    assert len(prod_parcels) == 1
    assert len(all_parcels) == 2

    # Productor no puede ver parcela ajena por ID
    foreign_id = next(p["id"] for p in all_parcels if p["id"] != prod_parcels[0]["id"])
    assert client.get(f"/api/v1/parcels/{foreign_id}", headers=productor_headers).status_code == 403

    # Analista, Productor y Consulta NO pueden crear parcelas (solo Admin y Técnico)
    payload = {
        "name": "Parcela No Permitida",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [-100.35, 20.66],
                    [-100.348, 20.66],
                    [-100.348, 20.662],
                    [-100.35, 20.662],
                    [-100.35, 20.66],
                ]
            ],
        },
    }
    for headers in (analista_headers, productor_headers, consulta_headers):
        assert client.post("/api/v1/parcels", headers=headers, json=payload).status_code == 403
