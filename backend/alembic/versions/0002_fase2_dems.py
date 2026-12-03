"""Fase 2: tabla dems para Modelos Digitales de Elevación y derivados topográficos

Revision ID: 0002_fase2_dems
Revises: 0001_initial_fase1
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_fase2_dems"
down_revision = "0001_initial_fase1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dems",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("interpolation_method", sa.String(length=30), nullable=True),
        sa.Column("resolution_m", sa.Float(), nullable=False),
        sa.Column("crs_epsg", sa.String(length=30), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("mesh_path", sa.String(length=500), nullable=True),
        sa.Column("bbox_wgs84", sa.JSON(), nullable=False),
        sa.Column("stats_json", sa.JSON(), nullable=False),
        sa.Column("data_origin", sa.String(length=30), nullable=False),
        sa.Column("engine_version", sa.String(length=60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_dems_parcel_id", "dems", ["parcel_id"])


def downgrade() -> None:
    op.drop_table("dems")
