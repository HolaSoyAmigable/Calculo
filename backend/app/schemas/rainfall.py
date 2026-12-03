"""Esquemas Pydantic v2 para estaciones meteorológicas y precipitación pluvial (RF-04)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from hydrology_engine.crs import (
    MAX_ELEVATION_M,
    MAX_LAT,
    MAX_LON,
    MIN_ELEVATION_M,
    MIN_LAT,
    MIN_LON,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

DataOrigin = Literal["measured", "synthetic_demo", "estimated"]
DistributionType = Literal["uniform", "alternating_blocks", "scs_type_ii"]


class WeatherStationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    code: str = Field(min_length=2, max_length=40)
    lat: float = Field(ge=MIN_LAT, le=MAX_LAT)
    lon: float = Field(ge=MIN_LON, le=MAX_LON)
    elevation_m: float = Field(ge=MIN_ELEVATION_M, le=MAX_ELEVATION_M)
    data_origin: DataOrigin = "measured"


class WeatherStationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    code: str
    lat: float
    lon: float
    elevation_m: float
    data_origin: str
    created_at: datetime


class RainfallEventCreate(BaseModel):
    station_id: uuid.UUID | None = None
    parcel_id: uuid.UUID | None = None
    name: str | None = Field(default=None, max_length=160)
    total_depth_mm: float = Field(gt=0.0, le=2000.0, description="Lámina acumulada en mm")
    intensity_mm_h: float | None = Field(
        default=None, gt=0.0, le=500.0, description="Intensidad media en mm/h"
    )
    duration_min: float | None = Field(
        default=None, gt=0.0, le=14400.0, description="Duración en minutos"
    )
    start_time: datetime
    end_time: datetime
    distribution_type: DistributionType = "scs_type_ii"
    data_origin: DataOrigin = "measured"

    @model_validator(mode="after")
    def validate_units_and_time(self) -> RainfallEventCreate:
        if self.end_time <= self.start_time:
            raise ValueError("La fecha/hora de fin debe ser posterior a la de inicio.")

        calc_duration_min = (self.end_time - self.start_time).total_seconds() / 60.0
        if self.duration_min is None:
            self.duration_min = round(calc_duration_min, 2)
        elif abs(self.duration_min - calc_duration_min) > max(5.0, calc_duration_min * 0.15):
            raise ValueError(
                f"La duración ({self.duration_min} min) no coincide con el intervalo "
                f"inicio–fin ({calc_duration_min:.1f} min)."
            )

        if self.duration_min <= 0 or self.duration_min > 14400:
            raise ValueError("La duración debe estar entre 1 y 14,400 minutos.")

        implied_intensity = self.total_depth_mm / (self.duration_min / 60.0)
        if self.intensity_mm_h is None:
            if implied_intensity > 500.0:
                raise ValueError(
                    f"La intensidad resultante ({implied_intensity:.1f} mm/h) "
                    "excede el límite físico (500 mm/h)."
                )
            self.intensity_mm_h = round(implied_intensity, 2)
        else:
            # Permitir intensidad pico >= media; rechazar solo valores muy inconsistentes
            if self.intensity_mm_h < implied_intensity * 0.5:
                raise ValueError(
                    f"Intensidad inconsistente ({self.intensity_mm_h} mm/h) respecto a la lámina "
                    f"y duración (intensidad media {implied_intensity:.2f} mm/h)."
                )
        return self


class RainfallEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    station_id: uuid.UUID | None
    station_name: str | None = None
    parcel_id: uuid.UUID | None
    name: str | None
    total_depth_mm: float
    intensity_mm_h: float
    duration_min: float
    start_time: datetime
    end_time: datetime
    distribution_type: str
    source_format: str
    data_origin: str
    created_at: datetime


class RainfallSummaryBucket(BaseModel):
    period: str
    event_count: int
    total_depth_mm: float
    avg_intensity_mm_h: float
    max_depth_mm: float
    max_intensity_mm_h: float
