"""Pruebas de API para Fase 3: suelo/cobertura/prácticas, historial, tabla CN y lluvias."""

from __future__ import annotations

import io
from collections.abc import Callable

import openpyxl
from fastapi.testclient import TestClient


def test_agronomy_cn_composite_and_history_audit(
    client: TestClient,
    auth_headers: Callable[[str, str], dict[str, str]],
) -> None:
    tecnico_headers = auth_headers("tecnico@hidroagro.demo", "Tecnico123!")
    analista_headers = auth_headers("analista@hidroagro.demo", "Analista123!")
    admin_headers = auth_headers("admin@hidroagro.demo", "Admin123!")

    parcels = client.get("/api/v1/parcels", headers=tecnico_headers).json()
    demo_parcel = next(p for p in parcels if "El Marqués" in p["name"])
    pid = demo_parcel["id"]

    # Resumen inicial del seed: HSG C, contorno, 85% vegetación (82) + 15% caminos (87) -> ~82.75
    r_ag = client.get(f"/api/v1/parcels/{pid}/agronomy", headers=analista_headers)
    assert r_ag.status_code == 200, r_ag.text
    ag = r_ag.json()
    assert ag["dominant_hsg"] == "C"
    assert ag["practice_key"] == "contorno"
    assert 80.0 <= ag["composite_cn"] <= 85.0

    # Analista NO puede modificar atributos agrícolas (solo Admin y Técnico)
    r_forb = client.put(
        f"/api/v1/parcels/{pid}/practices",
        headers=analista_headers,
        json={"tillage_type": "convencional", "has_terraces": True, "contour_farming": True},
    )
    assert r_forb.status_code == 403

    # Técnico habilita terrazas -> baja el CN compuesto y registra historial
    old_cn = ag["composite_cn"]
    r_prac = client.put(
        f"/api/v1/parcels/{pid}/practices",
        headers=tecnico_headers,
        json={"tillage_type": "conservacion", "has_terraces": True, "contour_farming": True},
    )
    assert r_prac.status_code == 200
    new_ag = client.get(f"/api/v1/parcels/{pid}/agronomy", headers=tecnico_headers).json()
    assert new_ag["practice_key"] == "terrazas"
    assert new_ag["composite_cn"] < old_cn

    # Verificar historial de modificaciones (quién, cuándo, anterior/nuevo)
    hist = client.get(f"/api/v1/parcels/{pid}/history", headers=tecnico_headers).json()
    assert len(hist) >= 1
    assert hist[0]["entity_type"] == "practices"
    assert hist[0]["old_value"]["has_terraces"] is False
    assert hist[0]["new_value"]["has_terraces"] is True
    assert "Carlos" in hist[0]["user_name"]

    # Tabla CN editable solo por Admin
    cn_entries = client.get("/api/v1/cn-table", headers=tecnico_headers).json()
    assert len(cn_entries) >= 20
    first_id = cn_entries[0]["id"]
    assert (
        client.patch(
            f"/api/v1/cn-table/{first_id}",
            headers=tecnico_headers,
            json={"cn_value": 75},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/cn-table/{first_id}",
            headers=admin_headers,
            json={"cn_value": 75},
        ).status_code
        == 200
    )


def test_weather_stations_rainfall_validation_import_and_summary(
    client: TestClient,
    auth_headers: Callable[[str, str], dict[str, str]],
) -> None:
    tecnico_headers = auth_headers("tecnico@hidroagro.demo", "Tecnico123!")
    consulta_headers = auth_headers("consulta@hidroagro.demo", "Consulta123!")

    # Crear estación meteorológica
    r_st = client.post(
        "/api/v1/weather-stations",
        headers=tecnico_headers,
        json={
            "name": "Estación Sur Prueba",
            "code": "QRO-TEST-02",
            "lat": 20.66,
            "lon": -100.34,
            "elevation_m": 1885.0,
        },
    )
    assert r_st.status_code == 201, r_st.text
    station_id = r_st.json()["id"]

    # Validación estricta: fecha fin anterior a inicio falla (422)
    r_bad_time = client.post(
        "/api/v1/rainfall-events",
        headers=tecnico_headers,
        json={
            "station_id": station_id,
            "total_depth_mm": 30.0,
            "start_time": "2026-08-01T18:00:00Z",
            "end_time": "2026-08-01T17:00:00Z",
        },
    )
    assert r_bad_time.status_code == 422

    # Captura manual válida con autocálculo de intensidad (30 mm en 60 min = 30 mm/h)
    r_ok = client.post(
        "/api/v1/rainfall-events",
        headers=tecnico_headers,
        json={
            "station_id": station_id,
            "name": "Tormenta Prueba Manual",
            "total_depth_mm": 30.0,
            "start_time": "2026-08-01T16:00:00Z",
            "end_time": "2026-08-01T17:00:00Z",
        },
    )
    assert r_ok.status_code == 201, r_ok.text
    assert r_ok.json()["intensity_mm_h"] == 30.0
    assert r_ok.json()["duration_min"] == 60.0

    # Importación CSV (2 válidos + 1 negativo inválido)
    csv_bytes = (
        b"nombre,total_depth_mm,duration_min,start_time\n"
        b"Ev1,25.0,60,2026-08-05T15:00:00Z\n"
        b"Ev2,50.0,120,2026-09-10T17:00:00Z\n"
        b"EvBad,-5.0,60,2026-09-11T17:00:00Z\n"
    )
    r_csv = client.post(
        "/api/v1/rainfall-events/import",
        headers=tecnico_headers,
        files={"file": ("lluvias.csv", csv_bytes, "text/csv")},
        data={"station_id": station_id},
    )
    assert r_csv.status_code == 200, r_csv.text
    assert r_csv.json()["imported_count"] == 2
    assert r_csv.json()["rejected_count"] == 1

    # Importación Excel (.xlsx)
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["nombre", "lamina_mm", "duracion_min", "fecha_inicio"])
    ws.append(["EvExcel", 40.0, 90, "2026-09-15T18:00:00Z"])
    buf = io.BytesIO()
    wb.save(buf)
    r_xlsx = client.post(
        "/api/v1/rainfall-events/import",
        headers=tecnico_headers,
        files={
            "file": (
                "lluvias.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"station_id": station_id},
    )
    assert r_xlsx.status_code == 200, r_xlsx.text
    assert r_xlsx.json()["imported_count"] == 1

    # Consultas agrupadas por día, mes y año (Consulta tiene acceso de lectura)
    for group_by in ("day", "month", "year"):
        r_sum = client.get(
            f"/api/v1/rainfall-events/summary?group_by={group_by}&station_id={station_id}",
            headers=consulta_headers,
        )
        assert r_sum.status_code == 200
        buckets = r_sum.json()
        assert len(buckets) >= 1
        assert abs(sum(b["total_depth_mm"] for b in buckets) - 145.0) < 0.01
