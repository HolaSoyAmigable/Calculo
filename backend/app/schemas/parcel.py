"""Esquemas Pydantic v2 para parcelas y puntos de elevación (RF-01)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from hydrology_engine.crs import (
    MAX_ELEVATION_M,
    MAX_LAT,
    MAX_LON,
    MIN_ELEVATION_M,
    MIN_LAT,
    MIN_LON,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator

DataOrigin = Literal["measured", "synthetic_demo", "estimated"]


class ParcelCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    geometry: dict[str, Any] = Field(description="Polígono GeoJSON en WGS 84 (EPSG:4326).")
    owner_id: uuid.UUID | None = None
    data_origin: DataOrigin = "measured"


class ParcelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    geometry: dict[str, Any] | None = None
    owner_id: uuid.UUID | None = None
    data_origin: DataOrigin | None = None


class ParcelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    geom_polygon: dict[str, Any]
    area_m2: float
    area_ha: float
    utm_epsg: str
    centroid_lon: float
    centroid_lat: float
    owner_id: uuid.UUID | None
    owner_name: str | None = None
    data_origin: str
    points_count: int = 0
    created_at: datetime
    updated_at: datetime


class ElevationPointCreate(BaseModel):
    lat: float = Field(ge=MIN_LAT, le=MAX_LAT)
    lon: float = Field(ge=MIN_LON, le=MAX_LON)
    elevation_m: float = Field(ge=MIN_ELEVATION_M, le=MAX_ELEVATION_M)
    data_origin: DataOrigin = "measured"

    @field_validator("lat", "lon", "elevation_m")
    @classmethod
    def check_finite(cls, v: float) -> float:
        import math

        if not math.isfinite(v):
            raise ValueError("El valor numérico debe ser finito.")
        return v


class ElevationPointBatchCreate(BaseModel):
    points: list[ElevationPointCreate] = Field(min_length=1, max_length=5000)


class ElevationPointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parcel_id: uuid.UUID
    lat: float
    lon: float
    elevation_m: float
    source_format: str
    data_origin: str
    created_at: datetime


class ImportSummaryOut(BaseModel):
    source_format: str
    total_rows: int
    imported_count: int
    rejected_count: int
    errors: list[str] = Field(default_factory=list)
