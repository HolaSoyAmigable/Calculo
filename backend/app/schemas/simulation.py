"""Esquemas Pydantic v2 para simulación hidrológica de escurrimiento (RF-06)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ScenarioType = Literal["low", "medium", "high", "return_period", "recorded_event", "custom"]
AMCCondition = Literal["I", "II", "III"]
TCMethod = Literal["kirpich", "scs_lag"]
DistributionType = Literal["uniform", "alternating_blocks", "scs_type_ii"]


class SimulationCreate(BaseModel):
    parcel_id: uuid.UUID
    dem_id: uuid.UUID
    name: str | None = Field(default=None, max_length=180)
    scenario_type: ScenarioType = "medium"
    agricultural_period: str | None = Field(default=None, max_length=40)
    rainfall_event_id: uuid.UUID | None = None
    return_period_years: int | None = Field(default=None, ge=2, le=500)
    precipitation_mm: float | None = Field(default=None, gt=0.0, le=2000.0)
    duration_min: float | None = Field(default=None, gt=1.0, le=14400.0)
    intensity_mm_h: float | None = Field(default=None, gt=0.0, le=500.0)
    cn_override: float | None = Field(default=None, ge=30.0, le=99.0)
    runoff_c_override: float | None = Field(default=None, gt=0.0, le=1.0)
    amc_condition: AMCCondition = "II"
    lambda_ratio: float = Field(default=0.2, ge=0.01, le=0.5)
    adjust_cn_for_slope: bool = False
    tc_method: TCMethod = "kirpich"
    rational_max_area_ha: float = Field(default=80.0, gt=1.0, le=5000.0)
    distribution_type: DistributionType = "scs_type_ii"
    manning_n: float = Field(default=0.035, ge=0.01, le=0.15)


class SimulationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parcel_id: uuid.UUID
    dem_id: uuid.UUID
    rainfall_event_id: uuid.UUID | None
    validation_number: int
    name: str
    scenario_type: str
    agricultural_period: str | None
    amc_condition: str
    lambda_ratio: float
    tc_method: str
    distribution_type: str
    parameters_json: dict[str, Any]
    summary_metrics: dict[str, Any]
    hydrograph_json: dict[str, Any]
    cross_section_json: dict[str, Any]
    warnings_json: list[str]
    engine_version: str
    status: str
    data_origin: str
    uncertainty_note: str = ""
    overlay_urls: dict[str, str] = Field(default_factory=dict)
    created_at: datetime
    completed_at: datetime | None


class ValidationCardOut(BaseModel):
    simulation_id: uuid.UUID
    validation_number: int
    title: str
    parcel_name: str
    scenario_type: str
    data_origin: str
    engine_version: str
    uncertainty_note: str
    metrics: dict[str, Any]
    cross_section: dict[str, Any]
    hydrograph: dict[str, Any]
    warnings: list[str]
    created_at: datetime


RiskPalette = Literal["accessible", "hydro_blue", "thermal"]


class RiskEvaluateRequest(BaseModel):
    flood_thresholds: list[float] | None = Field(default=None, min_length=4, max_length=4)
    erosion_thresholds: list[float] | None = Field(default=None, min_length=4, max_length=4)
    palette: RiskPalette = "accessible"


class NeighborImpactOut(BaseModel):
    neighbor_parcel_id: uuid.UUID
    neighbor_parcel_name: str
    distance_m: float
    outlets_affecting_count: int
    estimated_inflow_volume_m3: float
    estimated_inflow_peak_m3_s: float
    alert_message: str


class RiskSummaryOut(BaseModel):
    simulation_id: uuid.UUID
    parcel_id: uuid.UUID
    parcel_name: str
    palette: str
    palette_hex: list[str]
    data_origin: str = "estimated"
    engine_version: str
    uncertainty_note: str
    flood: dict[str, Any]
    erosion: dict[str, Any]
    neighbor_impacts: list[NeighborImpactOut]
    producer_alerts: list[str]
    mesh_risk_classes: dict[str, Any]
    overlay_urls: dict[str, str]
