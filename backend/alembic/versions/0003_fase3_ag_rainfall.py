"""Fase 3: suelo, cobertura, prácticas agrícolas, tabla CN, historial, estaciones y lluvias

Revision ID: 0003_fase3_ag_rainfall
Revises: 0002_fase2_dems
Create Date: 2026-12-02
"""

from __future__ import annotations

import geoalchemy2
import sqlalchemy as sa
from alembic import op

revision = "0003_fase3_ag_rainfall"
down_revision = "0002_fase2_dems"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "soil_properties",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("texture", sa.String(length=50), nullable=False),
        sa.Column("hsg_group", sa.String(length=2), nullable=False),
        sa.Column("infiltration_rate_mm_h", sa.Float(), nullable=False),
        sa.Column("permeability_cm_h", sa.Float(), nullable=False),
        sa.Column("area_fraction", sa.Float(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_soil_properties_parcel_id", "soil_properties", ["parcel_id"])

    op.create_table(
        "land_cover",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("crop_type", sa.String(length=80), nullable=False),
        sa.Column("surface_condition", sa.String(length=40), nullable=False),
        sa.Column("vegetation_cover_pct", sa.Float(), nullable=False),
        sa.Column("area_fraction", sa.Float(), nullable=False),
        sa.Column("resolved_cn", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_land_cover_parcel_id", "land_cover", ["parcel_id"])

    op.create_table(
        "agricultural_practices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("tillage_type", sa.String(length=40), nullable=False),
        sa.Column("has_terraces", sa.Boolean(), nullable=False),
        sa.Column("contour_farming", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("parcel_id"),
    )
    op.create_index("ix_agricultural_practices_parcel_id", "agricultural_practices", ["parcel_id"])

    op.create_table(
        "cn_lookup_table",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("surface_condition", sa.String(length=40), nullable=False),
        sa.Column("practice", sa.String(length=40), nullable=False),
        sa.Column("hsg_group", sa.String(length=2), nullable=False),
        sa.Column("cn_value", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_cn_lookup_table_surface_condition", "cn_lookup_table", ["surface_condition"]
    )

    op.create_table(
        "parcel_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("field_name", sa.String(length=80), nullable=False),
        sa.Column("old_value", sa.JSON(), nullable=True),
        sa.Column("new_value", sa.JSON(), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_parcel_history_parcel_id", "parcel_history", ["parcel_id"])

    op.create_table(
        "weather_stations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column(
            "geom_point",
            geoalchemy2.types.Geometry(geometry_type="POINT", srid=4326),
            nullable=False,
        ),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("elevation_m", sa.Float(), nullable=False),
        sa.Column("data_origin", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_weather_stations_code", "weather_stations", ["code"], unique=True)

    op.create_table(
        "rainfall_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("station_id", sa.Uuid(), nullable=True),
        sa.Column("parcel_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=True),
        sa.Column("total_depth_mm", sa.Float(), nullable=False),
        sa.Column("intensity_mm_h", sa.Float(), nullable=False),
        sa.Column("duration_min", sa.Float(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("distribution_type", sa.String(length=30), nullable=False),
        sa.Column("source_format", sa.String(length=30), nullable=False),
        sa.Column("data_origin", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["station_id"], ["weather_stations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rainfall_events_station_id", "rainfall_events", ["station_id"])
    op.create_index("ix_rainfall_events_parcel_id", "rainfall_events", ["parcel_id"])
    op.create_index("ix_rainfall_events_start_time", "rainfall_events", ["start_time"])


def downgrade() -> None:
    op.drop_table("rainfall_events")
    op.drop_table("weather_stations")
    op.drop_table("parcel_history")
    op.drop_table("cn_lookup_table")
    op.drop_table("agricultural_practices")
    op.drop_table("land_cover")
    op.drop_table("soil_properties")
