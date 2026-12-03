"""Esquemas Pydantic v2 para atributos agrícolas, tabla CN e historial de parcela (RF-03)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SoilTexture = Literal[
    "arenoso",
    "franco_arenoso",
    "franco",
    "limoso",
    "franco_limoso",
    "franco_arcilloso",
    "arcillo_limoso",
    "arcilloso",
]
HSGGroup = Literal["A", "B", "C", "D"]
SurfaceCondition = Literal[
    "suelo_desnudo",
    "vegetacion",
    "rastrojo",
    "pastizal",
    "caminos",
    "otra",
]
TillageType = Literal["convencional", "conservacion", "cero_labranza"]
PracticeKey = Literal["convencional", "conservacion", "contorno", "terrazas"]


class SoilCreate(BaseModel):
    texture: SoilTexture
    hsg_group: HSGGroup | None = None
    infiltration_rate_mm_h: float | None = Field(default=None, gt=0.0, le=500.0)
    permeability_cm_h: float | None = Field(default=None, gt=0.0, le=200.0)
    area_fraction: float = Field(default=1.0, gt=0.0, le=1.0)
    notes: str | None = Field(default=None, max_length=1000)


class SoilOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parcel_id: uuid.UUID
    texture: str
    hsg_group: str
    infiltration_rate_mm_h: float
    permeability_cm_h: float
    area_fraction: float
    notes: str | None
    updated_at: datetime


class LandCoverCreate(BaseModel):
    crop_type: str = Field(min_length=2, max_length=80)
    surface_condition: SurfaceCondition
    vegetation_cover_pct: float = Field(default=70.0, ge=0.0, le=100.0)
    area_fraction: float = Field(default=1.0, gt=0.0, le=1.0)


class LandCoverOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parcel_id: uuid.UUID
    crop_type: str
    surface_condition: str
    vegetation_cover_pct: float
    area_fraction: float
    resolved_cn: int
    updated_at: datetime


class PracticeUpsert(BaseModel):
    tillage_type: TillageType = "convencional"
    has_terraces: bool = False
    contour_farming: bool = False
    notes: str | None = Field(default=None, max_length=1000)


class PracticeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parcel_id: uuid.UUID
    tillage_type: str
    has_terraces: bool
    contour_farming: bool
    notes: str | None
    updated_at: datetime


class ParcelHistoryOut(BaseModel):
    id: uuid.UUID
    parcel_id: uuid.UUID
    user_id: uuid.UUID | None
    user_name: str | None
    entity_type: str
    field_name: str
    old_value: Any
    new_value: Any
    changed_at: datetime


class ParcelAgronomySummary(BaseModel):
    parcel_id: uuid.UUID
    dominant_hsg: str
    practice_key: str
    composite_cn: float
    soils: list[SoilOut]
    land_covers: list[LandCoverOut]
    practice: PracticeOut | None
    warnings: list[str] = Field(default_factory=list)


class CNLookupCreate(BaseModel):
    surface_condition: SurfaceCondition
    practice: PracticeKey
    hsg_group: HSGGroup
    cn_value: int = Field(ge=30, le=99)
    description: str | None = Field(default=None, max_length=300)


class CNLookupUpdate(BaseModel):
    cn_value: int = Field(ge=30, le=99)
    description: str | None = Field(default=None, max_length=300)


class CNLookupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    surface_condition: str
    practice: str
    hsg_group: str
    cn_value: int
    description: str | None
    is_default: bool
