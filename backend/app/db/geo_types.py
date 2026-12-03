"""Tipos geométricos portables: PostGIS nativo en PostgreSQL y WKT en SQLite para pruebas."""

from __future__ import annotations

from typing import Any

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement, WKTElement
from geoalchemy2.shape import from_shape, to_shape
from shapely import wkt as shapely_wkt
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry
from sqlalchemy import Text
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class GeoJSONGeometry(TypeDecorator[dict[str, Any]]):
    """Almacena GEOMETRY(..., 4326) en PostGIS y WKT en SQLite; expone GeoJSON dict en Python."""

    impl = Text
    cache_ok = True

    def __init__(self, geometry_type: str = "GEOMETRY", srid: int = 4326) -> None:
        super().__init__()
        self.geometry_type = geometry_type
        self.srid = srid

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(
                Geometry(geometry_type=self.geometry_type, srid=self.srid)
            )
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if value is None:
            return None

        geom: BaseGeometry
        if isinstance(value, BaseGeometry):
            geom = value
        elif isinstance(value, dict):
            geom = shape(value)
        elif isinstance(value, str):
            geom = shapely_wkt.loads(value)
        else:
            raise TypeError(f"Tipo geométrico no soportado: {type(value)}")

        if dialect.name == "postgresql":
            return from_shape(geom, srid=self.srid)
        return geom.wkt

    def process_result_value(self, value: Any, dialect: Dialect) -> dict[str, Any] | None:
        if value is None:
            return None

        if isinstance(value, (WKBElement, WKTElement)):
            return dict(mapping(to_shape(value)))
        if isinstance(value, str):
            return dict(mapping(shapely_wkt.loads(value)))
        if isinstance(value, dict):
            return value
        if isinstance(value, BaseGeometry):
            return dict(mapping(value))
        raise TypeError(f"No se pudo deserializar geometría: {type(value)}")
