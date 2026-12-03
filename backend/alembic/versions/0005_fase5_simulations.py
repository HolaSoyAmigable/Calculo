"""Fase 5: tablas simulations y simulation_results para simulación hidrológica (RF-06)

Revision ID: 0005_fase5_simulations
Revises: 0004_fase4_hydrology
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_fase5_simulations"
down_revision = "0004_fase4_hydrology"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("dem_id", sa.Uuid(), nullable=False),
        sa.Column("rainfall_event_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("validation_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("scenario_type", sa.String(length=40), nullable=False),
        sa.Column("agricultural_period", sa.String(length=40), nullable=True),
        sa.Column("amc_condition", sa.String(length=5), nullable=False),
        sa.Column("lambda_ratio", sa.Float(), nullable=False),
        sa.Column("tc_method", sa.String(length=20), nullable=False),
        sa.Column("distribution_type", sa.String(length=30), nullable=False),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("summary_metrics", sa.JSON(), nullable=False),
        sa.Column("hydrograph_json", sa.JSON(), nullable=False),
        sa.Column("cross_section_json", sa.JSON(), nullable=False),
        sa.Column("warnings_json", sa.JSON(), nullable=False),
        sa.Column("engine_version", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("data_origin", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["dem_id"], ["dems.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["rainfall_event_id"], ["rainfall_events.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_simulations_parcel_id", "simulations", ["parcel_id"])
    op.create_index("ix_simulations_dem_id", "simulations", ["dem_id"])

    op.create_table(
        "simulation_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=False),
        sa.Column("layer_type", sa.String(length=40), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("preview_png_path", sa.String(length=500), nullable=True),
        sa.Column("stats_json", sa.JSON(), nullable=False),
        sa.Column("data_origin", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_simulation_results_simulation_id", "simulation_results", ["simulation_id"])


def downgrade() -> None:
    op.drop_table("simulation_results")
    op.drop_table("simulations")
