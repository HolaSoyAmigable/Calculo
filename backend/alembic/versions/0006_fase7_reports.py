"""Fase 7: tabla reports para historial de reportes técnicos PDF y Excel (RF-10)

Revision ID: 0006_fase7_reports
Revises: 0005_fase5_simulations
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_fase7_reports"
down_revision = "0005_fase5_simulations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("simulation_id", sa.Uuid(), nullable=True),
        sa.Column("generated_by", sa.Uuid(), nullable=True),
        sa.Column("report_type", sa.String(length=40), nullable=False),
        sa.Column("file_format", sa.String(length=10), nullable=False),
        sa.Column("file_name", sa.String(length=220), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("engine_version", sa.String(length=60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["generated_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["simulation_id"], ["simulations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reports_parcel_id", "reports", ["parcel_id"])
    op.create_index("ix_reports_simulation_id", "reports", ["simulation_id"])


def downgrade() -> None:
    op.drop_table("reports")
