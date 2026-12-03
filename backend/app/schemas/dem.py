"""Esquemas Pydantic v2 para Modelos Digitales de Elevación (RF-02)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DEMInterpolateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=180)
    method: Literal["idw", "tin", "kriging"] = "idw"
    resolution_m: float = Field(default=5.0, gt=0.5, le=200.0)
    idw_power: float = Field(default=2.0, ge=0.5, le=5.0)


class DEMOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parcel_id: uuid.UUID
    name: str
    source_type: str
    interpolation_method: str | None
    resolution_m: float
    crs_epsg: str
    bbox_wgs84: list[float]
    stats_json: dict[str, Any]
    hydrology_stats: dict[str, Any] | None = None
    data_origin: str
    engine_version: str
    uncertainty_note: str = ""
    overlay_urls: dict[str, str] = Field(default_factory=dict)
    created_at: datetime


class HydrologyProcessRequest(BaseModel):
    preserve_depressions: bool = False
    min_real_depression_depth_m: float = Field(default=0.25, ge=0.05, le=10.0)
    stream_threshold_cells: int | None = Field(default=None, ge=2, le=50000)


class HydrologyNetworkOut(BaseModel):
    dem_id: uuid.UUID
    data_origin: str = "estimated"
    engine_version: str
    uncertainty_note: str
    stats: dict[str, Any]
    streams_geojson: dict[str, Any]
    convergences_geojson: dict[str, Any]
    outlets_geojson: dict[str, Any]
    flow_paths_3d: list[dict[str, Any]]
    cross_section: dict[str, Any]
