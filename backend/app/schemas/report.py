"""Esquemas Pydantic v2 para comparación de escenarios (RF-09) y reportes PDF/Excel (RF-10)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ReportType = Literal[
    "completo",
    "topografia",
    "precipitacion",
    "hidrologia",
    "escurrimiento",
    "riesgo",
]
ReportFormat = Literal["pdf", "xlsx"]


class CompareScenariosRequest(BaseModel):
    simulation_ids: list[uuid.UUID] = Field(min_length=2, max_length=10)


class RunStandardScenariosRequest(BaseModel):
    parcel_id: uuid.UUID
    dem_id: uuid.UUID
    agricultural_period: str | None = Field(default="PV-2026", max_length=40)
    amc_condition: Literal["I", "II", "III"] = "II"


class ScenarioComparisonItem(BaseModel):
    simulation_id: uuid.UUID
    validation_number: int
    name: str
    scenario_type: str
    agricultural_period: str | None
    amc_condition: str
    precipitation_mm: float
    duration_min: float
    intensity_mm_h: float
    cn_adjusted: float
    runoff_mm: float
    infiltration_mm: float
    runoff_volume_m3: float
    peak_discharge_m3_s: float
    rational_peak_m3_s: float
    ponding_area_ha: float
    flood_high_risk_ha: float
    flood_high_risk_pct: float
    erosion_high_risk_ha: float
    erosion_high_risk_pct: float
    water_depth_m: float
    delta_runoff_vol_pct: float
    hydrograph: dict[str, Any]
    created_at: datetime


class CompareScenariosOut(BaseModel):
    parcel_id: uuid.UUID
    parcel_name: str
    baseline_simulation_id: uuid.UUID
    data_origin: str = "estimated"
    engine_version: str
    uncertainty_note: str
    items: list[ScenarioComparisonItem]
    period_summary: list[dict[str, Any]]


class ReportExportRequest(BaseModel):
    parcel_id: uuid.UUID
    simulation_id: uuid.UUID | None = None
    report_type: ReportType = "completo"
    file_format: ReportFormat = "pdf"


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parcel_id: uuid.UUID
    parcel_name: str | None = None
    simulation_id: uuid.UUID | None
    report_type: str
    file_format: str
    file_name: str
    engine_version: str
    download_url: str = ""
    created_at: datetime
