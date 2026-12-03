"""Importadores geoespaciales y tabulares para puntos de elevación y polígonos (RF-01).

Formatos soportados:
- Puntos: CSV, Excel (.xlsx), GeoJSON (.geojson/.json), Shapefile (.zip), KML (.kml)
- Polígonos: GeoJSON (.geojson/.json), Shapefile (.zip), KML (.kml)
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from dataclasses import dataclass, field
from typing import Any
from xml.etree import ElementTree as ET

import openpyxl
import shapefile
from hydrology_engine.crs import (
    CoordinateValidationError,
    parse_polygon_geojson,
    validate_coordinate,
)
from shapely.geometry import Polygon, mapping

LAT_ALIASES = {"lat", "latitude", "latitud", "y"}
LON_ALIASES = {"lon", "lng", "long", "longitude", "longitud", "x"}
ELEV_ALIASES = {"elevation_m", "elevation", "elevacion", "elevacion_m", "elev", "altitud", "z"}

MAX_ERROR_MESSAGES = 25


@dataclass
class ParsedPoint:
    lat: float
    lon: float
    elevation_m: float


@dataclass
class PointImportResult:
    source_format: str
    total_rows: int = 0
    points: list[ParsedPoint] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add_error(self, message: str) -> None:
        if len(self.errors) < MAX_ERROR_MESSAGES:
            self.errors.append(message)

    @property
    def rejected_count(self) -> int:
        return self.total_rows - len(self.points)


def _normalize_header(name: Any) -> str:
    return str(name or "").strip().lower().replace(" ", "_")


def _find_column(headers: list[str], aliases: set[str]) -> int | None:
    for idx, h in enumerate(headers):
        if h in aliases:
            return idx
    return None


def _parse_float(value: Any, label: str) -> float:
    if value is None or str(value).strip() == "":
        raise ValueError(f"valor vacío para {label}")
    try:
        return float(str(value).strip().replace(",", "."))
    except ValueError as exc:
        raise ValueError(f"valor no numérico '{value}' para {label}") from exc


def parse_points_csv(content: bytes) -> PointImportResult:
    result = PointImportResult(source_format="csv")
    text = content.decode("utf-8-sig", errors="replace")
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel

    reader = csv.reader(io.StringIO(text), dialect)
    rows = list(reader)
    if not rows:
        raise ValueError("El archivo CSV está vacío.")

    headers = [_normalize_header(c) for c in rows[0]]
    lat_idx = _find_column(headers, LAT_ALIASES)
    lon_idx = _find_column(headers, LON_ALIASES)
    elev_idx = _find_column(headers, ELEV_ALIASES)

    if lat_idx is None or lon_idx is None or elev_idx is None:
        raise ValueError(
            "El CSV debe incluir columnas reconocibles de latitud (lat/latitud), "
            "longitud (lon/longitud) y elevación (elevation_m/elevacion/z)."
        )

    for row_num, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        result.total_rows += 1
        try:
            lat = _parse_float(row[lat_idx], "lat")
            lon = _parse_float(row[lon_idx], "lon")
            elev = _parse_float(row[elev_idx], "elevación")
            v_lat, v_lon, v_elev = validate_coordinate(lat=lat, lon=lon, elevation_m=elev)
            assert v_elev is not None
            result.points.append(ParsedPoint(lat=v_lat, lon=v_lon, elevation_m=v_elev))
        except (IndexError, ValueError, CoordinateValidationError) as exc:
            result.add_error(f"Fila {row_num}: {exc}")
    return result


def parse_points_xlsx(content: bytes) -> PointImportResult:
    result = PointImportResult(source_format="xlsx")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError(f"El archivo Excel (.xlsx) es inválido o está corrupto: {exc}") from exc

    try:
        ws = wb.active
        if ws is None:
            raise ValueError("El archivo Excel no contiene hojas activas.")

        rows_iter = ws.iter_rows(values_only=True)
        try:
            raw_headers = next(rows_iter)
        except StopIteration as exc:
            raise ValueError("La hoja de Excel está vacía.") from exc

        headers = [_normalize_header(c) for c in raw_headers]
        lat_idx = _find_column(headers, LAT_ALIASES)
        lon_idx = _find_column(headers, LON_ALIASES)
        elev_idx = _find_column(headers, ELEV_ALIASES)

        if lat_idx is None or lon_idx is None or elev_idx is None:
            raise ValueError(
                "El archivo Excel debe incluir columnas de latitud, longitud y elevación "
                "(p. ej. lat, lon, elevation_m)."
            )

        for row_num, row in enumerate(rows_iter, start=2):
            if not any(cell is not None and str(cell).strip() != "" for cell in row):
                continue
            result.total_rows += 1
            try:
                lat = _parse_float(row[lat_idx], "lat")
                lon = _parse_float(row[lon_idx], "lon")
                elev = _parse_float(row[elev_idx], "elevación")
                v_lat, v_lon, v_elev = validate_coordinate(lat=lat, lon=lon, elevation_m=elev)
                assert v_elev is not None
                result.points.append(ParsedPoint(lat=v_lat, lon=v_lon, elevation_m=v_elev))
            except (IndexError, ValueError, CoordinateValidationError) as exc:
                result.add_error(f"Fila {row_num}: {exc}")
        return result
    finally:
        wb.close()


def _extract_elevation_from_props(props: dict[str, Any]) -> float | None:
    for key, value in props.items():
        if _normalize_header(key) in ELEV_ALIASES and value is not None:
            return _parse_float(value, key)
    return None


def parse_points_geojson(content: bytes) -> PointImportResult:
    result = PointImportResult(source_format="geojson")
    data = json.loads(content.decode("utf-8-sig"))
    features = data.get("features", []) if data.get("type") == "FeatureCollection" else [data]
    for idx, feat in enumerate(features, start=1):
        geom = feat.get("geometry") if feat.get("type") == "Feature" else feat
        props = feat.get("properties") or {}
        if not geom or geom.get("type") != "Point":
            continue
        result.total_rows += 1
        try:
            coords = geom["coordinates"]
            lon = float(coords[0])
            lat = float(coords[1])
            elev = float(coords[2]) if len(coords) >= 3 else _extract_elevation_from_props(props)
            if elev is None:
                raise ValueError("punto sin coordenada Z ni atributo de elevación")
            v_lat, v_lon, v_elev = validate_coordinate(lat=lat, lon=lon, elevation_m=elev)
            assert v_elev is not None
            result.points.append(ParsedPoint(lat=v_lat, lon=v_lon, elevation_m=v_elev))
        except (KeyError, IndexError, ValueError, CoordinateValidationError) as exc:
            result.add_error(f"Feature {idx}: {exc}")
    if result.total_rows == 0:
        raise ValueError("El GeoJSON no contiene geometrías de tipo Point.")
    return result


def _open_shapefile_zip(content: bytes) -> shapefile.Reader:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            names = zf.namelist()
            shp_name = next((n for n in names if n.lower().endswith(".shp")), None)
            dbf_name = next((n for n in names if n.lower().endswith(".dbf")), None)
            shx_name = next((n for n in names if n.lower().endswith(".shx")), None)
            if not shp_name or not dbf_name:
                raise ValueError("El ZIP de Shapefile debe contener al menos archivos .shp y .dbf.")

            shp_buf = io.BytesIO(zf.read(shp_name))
            dbf_buf = io.BytesIO(zf.read(dbf_name))
            shx_buf = io.BytesIO(zf.read(shx_name)) if shx_name else None
    except zipfile.BadZipFile as exc:
        raise ValueError("El archivo ZIP está corrupto o no es un archivo ZIP válido.") from exc

    try:
        return shapefile.Reader(shp=shp_buf, dbf=dbf_buf, shx=shx_buf)
    except Exception as exc:
        raise ValueError(f"No se pudo leer el Shapefile dentro del ZIP: {exc}") from exc


def parse_points_shapefile_zip(content: bytes) -> PointImportResult:
    result = PointImportResult(source_format="shapefile")
    reader = _open_shapefile_zip(content)
    fields = [f[0] for f in reader.fields[1:]]

    for idx, sr in enumerate(reader.iterShapeRecords(), start=1):
        geom_dict = sr.shape.__geo_interface__
        if geom_dict.get("type") != "Point":
            continue
        result.total_rows += 1
        try:
            lon, lat = float(sr.shape.points[0][0]), float(sr.shape.points[0][1])
            z_vals = getattr(sr.shape, "z", None)
            props = dict(zip(fields, sr.record, strict=False))
            elev = float(z_vals[0]) if z_vals else _extract_elevation_from_props(props)
            if elev is None:
                raise ValueError("registro sin Z ni campo de elevación")
            v_lat, v_lon, v_elev = validate_coordinate(lat=lat, lon=lon, elevation_m=elev)
            assert v_elev is not None
            result.points.append(ParsedPoint(lat=v_lat, lon=v_lon, elevation_m=v_elev))
        except (IndexError, ValueError, CoordinateValidationError) as exc:
            result.add_error(f"Registro {idx}: {exc}")

    if result.total_rows == 0:
        raise ValueError("El Shapefile no contiene registros de tipo Point.")
    return result


def parse_points_kml(content: bytes) -> PointImportResult:
    result = PointImportResult(source_format="kml")
    try:
        root = ET.fromstring(content.decode("utf-8-sig", errors="replace"))
    except ET.ParseError as exc:
        raise ValueError(f"El archivo KML no es un XML válido: {exc}") from exc
    for idx, elem in enumerate(root.iter(), start=1):
        if not elem.tag.endswith("Point"):
            continue
        coord_el = next((c for c in elem.iter() if c.tag.endswith("coordinates")), None)
        if coord_el is None or not coord_el.text:
            continue
        result.total_rows += 1
        try:
            parts = [p.strip() for p in coord_el.text.strip().split(",")]
            if len(parts) < 3:
                raise ValueError("KML Point requiere formato lon,lat,elevación")
            lon, lat, elev = float(parts[0]), float(parts[1]), float(parts[2])
            v_lat, v_lon, v_elev = validate_coordinate(lat=lat, lon=lon, elevation_m=elev)
            assert v_elev is not None
            result.points.append(ParsedPoint(lat=v_lat, lon=v_lon, elevation_m=v_elev))
        except (ValueError, CoordinateValidationError) as exc:
            result.add_error(f"Punto KML {idx}: {exc}")

    if result.total_rows == 0:
        raise ValueError("El archivo KML no contiene elementos Point con elevación.")
    return result


def parse_elevation_points_file(filename: str, content: bytes) -> PointImportResult:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext == "csv":
        return parse_points_csv(content)
    if ext == "xlsx":
        return parse_points_xlsx(content)
    if ext in {"geojson", "json"}:
        return parse_points_geojson(content)
    if ext == "zip":
        return parse_points_shapefile_zip(content)
    if ext == "kml":
        return parse_points_kml(content)
    raise ValueError(
        f"Formato no soportado '.{ext}'. Usa CSV, Excel (.xlsx), GeoJSON, Shapefile (.zip) o KML."
    )


def parse_polygon_file(filename: str, content: bytes) -> tuple[dict[str, Any], str | None]:
    """Extrae el primer polígono válido (WGS 84) y nombre sugerido desde GeoJSON, SHP ZIP o KML."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext in {"geojson", "json"}:
        data = json.loads(content.decode("utf-8-sig"))
        features = data.get("features", []) if data.get("type") == "FeatureCollection" else [data]
        for feat in features:
            geom_raw = feat.get("geometry") if feat.get("type") == "Feature" else feat
            if geom_raw and geom_raw.get("type") == "Polygon":
                poly = parse_polygon_geojson(geom_raw)
                props = feat.get("properties") or {}
                suggested_name = props.get("name") or props.get("nombre")
                return dict(mapping(poly)), str(suggested_name) if suggested_name else None
        raise ValueError("El archivo GeoJSON no contiene un Polygon válido.")

    if ext == "zip":
        reader = _open_shapefile_zip(content)
        fields = [f[0] for f in reader.fields[1:]]
        for sr in reader.iterShapeRecords():
            geom_dict = sr.shape.__geo_interface__
            if geom_dict.get("type") == "Polygon":
                poly = parse_polygon_geojson(geom_dict)
                props = dict(zip(fields, sr.record, strict=False))
                suggested_name = props.get("name") or props.get("NOMBRE") or props.get("nombre")
                return dict(mapping(poly)), str(suggested_name) if suggested_name else None
        raise ValueError("El Shapefile ZIP no contiene un Polygon válido.")

    if ext == "kml":
        try:
            root = ET.fromstring(content.decode("utf-8-sig", errors="replace"))
        except ET.ParseError as exc:
            raise ValueError(f"El archivo KML no es un XML válido: {exc}") from exc
        name_el = next((e for e in root.iter() if e.tag.endswith("name") and e.text), None)
        suggested_name = name_el.text.strip() if name_el is not None and name_el.text else None
        for elem in root.iter():
            if not elem.tag.endswith("Polygon"):
                continue
            coord_el = next((c for c in elem.iter() if c.tag.endswith("coordinates")), None)
            if coord_el is None or not coord_el.text:
                continue
            coords: list[tuple[float, float]] = []
            for token in coord_el.text.strip().split():
                parts = token.split(",")
                if len(parts) >= 2:
                    lon, lat = float(parts[0]), float(parts[1])
                    validate_coordinate(lat=lat, lon=lon)
                    coords.append((lon, lat))
            if len(coords) >= 4:
                poly = Polygon(coords)
                if not poly.is_valid:
                    poly = poly.buffer(0)
                if isinstance(poly, Polygon) and not poly.is_empty:
                    return dict(mapping(poly)), suggested_name
        raise ValueError("El archivo KML no contiene un Polygon válido.")

    raise ValueError(
        f"Formato de polígono no soportado '.{ext}'. Usa GeoJSON, Shapefile (.zip) o KML."
    )
