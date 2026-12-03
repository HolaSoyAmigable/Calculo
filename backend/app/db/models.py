"""Modelos ORM de la plataforma (Fases 1–3: auth, parcelas, DEMs, agronomía y precipitación)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.geo_types import GeoJSONGeometry


def utcnow() -> datetime:
    return datetime.now(UTC)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    permissions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    users: Mapped[list[User]] = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(Integer, ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    role: Mapped[Role] = relationship("Role", back_populates="users", lazy="joined")
    parcels: Mapped[list[Parcel]] = relationship("Parcel", back_populates="owner")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class Parcel(Base):
    __tablename__ = "parcels"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    geom_polygon: Mapped[dict[str, Any]] = mapped_column(
        GeoJSONGeometry(geometry_type="POLYGON", srid=4326),
        nullable=False,
    )
    area_m2: Mapped[float] = mapped_column(Float, nullable=False)
    area_ha: Mapped[float] = mapped_column(Float, nullable=False)
    utm_epsg: Mapped[str] = mapped_column(String(20), nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, nullable=False)
    centroid_lat: Mapped[float] = mapped_column(Float, nullable=False)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    data_origin: Mapped[str] = mapped_column(String(30), default="measured", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    owner: Mapped[User | None] = relationship("User", back_populates="parcels", lazy="joined")
    elevation_points: Mapped[list[ElevationPoint]] = relationship(
        "ElevationPoint",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    dems: Mapped[list[DEM]] = relationship(
        "DEM",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    soils: Mapped[list[SoilProperty]] = relationship(
        "SoilProperty",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    land_covers: Mapped[list[LandCover]] = relationship(
        "LandCover",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )
    practice: Mapped[AgriculturalPractice | None] = relationship(
        "AgriculturalPractice",
        back_populates="parcel",
        cascade="all, delete-orphan",
        uselist=False,
    )
    history: Mapped[list[ParcelHistory]] = relationship(
        "ParcelHistory",
        back_populates="parcel",
        cascade="all, delete-orphan",
    )


class ElevationPoint(Base):
    __tablename__ = "elevation_points"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    geom_point: Mapped[dict[str, Any]] = mapped_column(
        GeoJSONGeometry(geometry_type="POINT", srid=4326),
        nullable=False,
    )
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    elevation_m: Mapped[float] = mapped_column(Float, nullable=False)
    source_format: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    data_origin: Mapped[str] = mapped_column(String(30), default="measured", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    parcel: Mapped[Parcel] = relationship("Parcel", back_populates="elevation_points")


class DEM(Base):
    __tablename__ = "dems"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    interpolation_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    resolution_m: Mapped[float] = mapped_column(Float, nullable=False)
    crs_epsg: Mapped[str] = mapped_column(String(30), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    mesh_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    bbox_wgs84: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    stats_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    hydrology_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    hydrology_stats: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    data_origin: Mapped[str] = mapped_column(String(30), default="estimated", nullable=False)
    engine_version: Mapped[str] = mapped_column(String(60), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    parcel: Mapped[Parcel] = relationship("Parcel", back_populates="dems")


class SoilProperty(Base):
    __tablename__ = "soil_properties"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    texture: Mapped[str] = mapped_column(String(50), nullable=False)
    hsg_group: Mapped[str] = mapped_column(String(2), nullable=False)
    infiltration_rate_mm_h: Mapped[float] = mapped_column(Float, nullable=False)
    permeability_cm_h: Mapped[float] = mapped_column(Float, nullable=False)
    area_fraction: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    parcel: Mapped[Parcel] = relationship("Parcel", back_populates="soils")


class LandCover(Base):
    __tablename__ = "land_cover"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    crop_type: Mapped[str] = mapped_column(String(80), nullable=False)
    surface_condition: Mapped[str] = mapped_column(String(40), nullable=False)
    vegetation_cover_pct: Mapped[float] = mapped_column(Float, default=70.0, nullable=False)
    area_fraction: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    resolved_cn: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    parcel: Mapped[Parcel] = relationship("Parcel", back_populates="land_covers")


class AgriculturalPractice(Base):
    __tablename__ = "agricultural_practices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    tillage_type: Mapped[str] = mapped_column(String(40), default="convencional", nullable=False)
    has_terraces: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    contour_farming: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    parcel: Mapped[Parcel] = relationship("Parcel", back_populates="practice")


class CNLookupEntry(Base):
    __tablename__ = "cn_lookup_table"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    surface_condition: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    practice: Mapped[str] = mapped_column(String(40), nullable=False)
    hsg_group: Mapped[str] = mapped_column(String(2), nullable=False)
    cn_value: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ParcelHistory(Base):
    __tablename__ = "parcel_history"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    field_name: Mapped[str] = mapped_column(String(80), nullable=False)
    old_value: Mapped[Any] = mapped_column(JSON, nullable=True)
    new_value: Mapped[Any] = mapped_column(JSON, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    parcel: Mapped[Parcel] = relationship("Parcel", back_populates="history")
    user: Mapped[User | None] = relationship("User", lazy="joined")


class WeatherStation(Base):
    __tablename__ = "weather_stations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    geom_point: Mapped[dict[str, Any]] = mapped_column(
        GeoJSONGeometry(geometry_type="POINT", srid=4326),
        nullable=False,
    )
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    elevation_m: Mapped[float] = mapped_column(Float, nullable=False)
    data_origin: Mapped[str] = mapped_column(String(30), default="measured", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    rainfall_events: Mapped[list[RainfallEvent]] = relationship(
        "RainfallEvent",
        back_populates="station",
    )


class RainfallEvent(Base):
    __tablename__ = "rainfall_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    station_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("weather_stations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    parcel_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    total_depth_mm: Mapped[float] = mapped_column(Float, nullable=False)
    intensity_mm_h: Mapped[float] = mapped_column(Float, nullable=False)
    duration_min: Mapped[float] = mapped_column(Float, nullable=False)
    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    distribution_type: Mapped[str] = mapped_column(
        String(30), default="scs_type_ii", nullable=False
    )
    source_format: Mapped[str] = mapped_column(String(30), default="manual", nullable=False)
    data_origin: Mapped[str] = mapped_column(String(30), default="measured", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    station: Mapped[WeatherStation | None] = relationship(
        "WeatherStation", back_populates="rainfall_events", lazy="joined"
    )


class Simulation(Base):
    __tablename__ = "simulations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dem_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("dems.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rainfall_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("rainfall_events.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    validation_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(40), nullable=False)
    agricultural_period: Mapped[str | None] = mapped_column(String(40), nullable=True)
    amc_condition: Mapped[str] = mapped_column(String(5), default="II", nullable=False)
    lambda_ratio: Mapped[float] = mapped_column(Float, default=0.2, nullable=False)
    tc_method: Mapped[str] = mapped_column(String(20), default="kirpich", nullable=False)
    distribution_type: Mapped[str] = mapped_column(
        String(30), default="scs_type_ii", nullable=False
    )
    parameters_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    summary_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    hydrograph_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    cross_section_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    warnings_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    engine_version: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="completed", nullable=False)
    data_origin: Mapped[str] = mapped_column(String(30), default="estimated", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    parcel: Mapped[Parcel] = relationship("Parcel", lazy="joined")
    dem: Mapped[DEM] = relationship("DEM", lazy="joined")
    results: Mapped[list[SimulationResult]] = relationship(
        "SimulationResult",
        back_populates="simulation",
        cascade="all, delete-orphan",
    )


class SimulationResult(Base):
    __tablename__ = "simulation_results"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    simulation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("simulations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    layer_type: Mapped[str] = mapped_column(String(40), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    preview_png_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    stats_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    data_origin: Mapped[str] = mapped_column(String(30), default="estimated", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    simulation: Mapped[Simulation] = relationship("Simulation", back_populates="results")


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    parcel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    simulation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("simulations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    generated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    report_type: Mapped[str] = mapped_column(String(40), nullable=False)
    file_format: Mapped[str] = mapped_column(String(10), nullable=False)
    file_name: Mapped[str] = mapped_column(String(220), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(60), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    parcel: Mapped[Parcel] = relationship("Parcel", lazy="joined")
    simulation: Mapped[Simulation | None] = relationship("Simulation", lazy="joined")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
