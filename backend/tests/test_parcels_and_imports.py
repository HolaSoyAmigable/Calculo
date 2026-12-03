"""Pruebas de CRUD de parcelas, cálculo automático UTM e importación multi-formato (RF-01)."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Callable

import openpyxl
import shapefile
from fastapi.testclient import TestClient

SAMPLE_POLYGON = {
    "type": "Polygon",
    "coordinates": [
        [
            [-100.3500, 20.6700],
            [-100.3480, 20.6700],
            [-100.3480, 20.6720],
            [-100.3500, 20.6720],
            [-100.3500, 20.6700],
        ]
    ],
}


def test_parcel_crud_and_utm_area_calculation(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    headers = auth_headers("tecnico@hidroagro.demo", "Tecnico123!")

    create_resp = client.post(
        "/api/v1/parcels",
        headers=headers,
        json={
            "name": "Lote Norte Querétaro",
            "description": "Parcela de prueba para cálculo de área UTM",
            "geometry": SAMPLE_POLYGON,
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    parcel = create_resp.json()
    assert parcel["utm_epsg"] == "EPSG:32614"
    # ~208 m x 221 m ~= 4.6 ha
    assert 4.0 < parcel["area_ha"] < 5.2
    assert abs(parcel["area_m2"] / 10_000.0 - parcel["area_ha"]) < 0.001

    # Actualización
    patch_resp = client.patch(
        f"/api/v1/parcels/{parcel['id']}",
        headers=headers,
        json={"name": "Lote Norte Actualizado"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Lote Norte Actualizado"

    # Registro manual de punto y validación de rangos
    pt_ok = client.post(
        f"/api/v1/parcels/{parcel['id']}/points",
        headers=headers,
        json={"lat": 20.671, "lon": -100.349, "elevation_m": 1892.5},
    )
    assert pt_ok.status_code == 201

    pt_bad = client.post(
        f"/api/v1/parcels/{parcel['id']}/points",
        headers=headers,
        json={"lat": 120.0, "lon": -100.349, "elevation_m": 1892.5},
    )
    assert pt_bad.status_code == 422

    # Eliminación
    del_resp = client.delete(f"/api/v1/parcels/{parcel['id']}", headers=headers)
    assert del_resp.status_code == 204


def test_import_points_csv_xlsx_geojson_shp_kml(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    headers = auth_headers("tecnico@hidroagro.demo", "Tecnico123!")
    parcel = client.post(
        "/api/v1/parcels",
        headers=headers,
        json={"name": "Parcela Importaciones", "geometry": SAMPLE_POLYGON},
    ).json()
    pid = parcel["id"]

    # 1. CSV (2 válidos + 1 latitud inválida)
    csv_bytes = (
        b"lat,lon,elevation_m\n"
        b"20.6705,-100.3495,1890.1\n"
        b"20.6715,-100.3485,1895.4\n"
        b"99.0,-100.3485,1895.4\n"
    )
    r_csv = client.post(
        f"/api/v1/parcels/{pid}/points/import",
        headers=headers,
        files={"file": ("puntos.csv", csv_bytes, "text/csv")},
    )
    assert r_csv.status_code == 200, r_csv.text
    assert r_csv.json()["imported_count"] == 2
    assert r_csv.json()["rejected_count"] == 1

    # 2. Excel (.xlsx)
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["latitud", "longitud", "elevacion"])
    ws.append([20.6708, -100.3490, 1891.2])
    ws.append([20.6712, -100.3488, 1893.8])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    r_xlsx = client.post(
        f"/api/v1/parcels/{pid}/points/import",
        headers=headers,
        files={
            "file": (
                "puntos.xlsx",
                xlsx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert r_xlsx.status_code == 200, r_xlsx.text
    assert r_xlsx.json()["imported_count"] == 2

    # 3. GeoJSON
    geojson_bytes = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"elevation_m": 1894.0},
                    "geometry": {"type": "Point", "coordinates": [-100.3492, 20.6711]},
                }
            ],
        }
    ).encode("utf-8")
    r_geo = client.post(
        f"/api/v1/parcels/{pid}/points/import",
        headers=headers,
        files={"file": ("puntos.geojson", geojson_bytes, "application/geo+json")},
    )
    assert r_geo.status_code == 200, r_geo.text
    assert r_geo.json()["imported_count"] == 1

    # 4. Shapefile (.zip)
    shp_buf, shx_buf, dbf_buf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    w = shapefile.Writer(shp=shp_buf, shx=shx_buf, dbf=dbf_buf, shapeType=shapefile.POINT)
    w.field("ELEV", "F", decimal=2)
    w.point(-100.3489, 20.6709)
    w.record(1892.75)
    w.close()
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("pts.shp", shp_buf.getvalue())
        zf.writestr("pts.shx", shx_buf.getvalue())
        zf.writestr("pts.dbf", dbf_buf.getvalue())
    r_shp = client.post(
        f"/api/v1/parcels/{pid}/points/import",
        headers=headers,
        files={"file": ("pts.zip", zip_buf.getvalue(), "application/zip")},
    )
    assert r_shp.status_code == 200, r_shp.text
    assert r_shp.json()["imported_count"] == 1

    # 5. KML
    kml_bytes = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        b"<Placemark><Point><coordinates>-100.3487,20.6714,1896.2</coordinates></Point></Placemark>"
        b"</Document></kml>"
    )
    r_kml = client.post(
        f"/api/v1/parcels/{pid}/points/import",
        headers=headers,
        files={"file": ("pts.kml", kml_bytes, "application/vnd.google-earth.kml+xml")},
    )
    assert r_kml.status_code == 200, r_kml.text
    assert r_kml.json()["imported_count"] == 1

    # Total acumulado: 2 + 2 + 1 + 1 + 1 = 7 puntos
    pts = client.get(f"/api/v1/parcels/{pid}/points", headers=headers).json()
    assert len(pts) == 7


def test_import_parcel_polygon_geojson_and_kml(
    client: TestClient, auth_headers: Callable[[str, str], dict[str, str]]
) -> None:
    headers = auth_headers("admin@hidroagro.demo", "Admin123!")

    geo_bytes = json.dumps(
        {
            "type": "Feature",
            "properties": {"name": "Parcela Desde GeoJSON"},
            "geometry": SAMPLE_POLYGON,
        }
    ).encode("utf-8")
    r1 = client.post(
        "/api/v1/parcels/import-polygon",
        headers=headers,
        files={"file": ("parcela.geojson", geo_bytes, "application/geo+json")},
    )
    assert r1.status_code == 201, r1.text
    assert r1.json()["name"] == "Parcela Desde GeoJSON"
    assert r1.json()["area_ha"] > 4.0

    kml_bytes = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Parcela KML</name>'
        b"<Placemark><Polygon><outerBoundaryIs><LinearRing><coordinates>"
        b"-100.350,20.670,0 -100.348,20.670,0 -100.348,20.672,0 -100.350,20.672,0 -100.350,20.670,0"
        b"</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>"
        b"</Document></kml>"
    )
    r2 = client.post(
        "/api/v1/parcels/import-polygon",
        headers=headers,
        files={"file": ("parcela.kml", kml_bytes, "application/vnd.google-earth.kml+xml")},
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["name"] == "Parcela KML"
