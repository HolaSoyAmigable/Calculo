"""Fase 4: columnas de hidrología espacial (D8, acumulación, red de drenaje) en dems

Revision ID: 0004_fase4_hydrology
Revises: 0003_fase3_ag_rainfall
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_fase4_hydrology"
down_revision = "0003_fase3_ag_rainfall"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dems", sa.Column("hydrology_path", sa.String(length=500), nullable=True))
    op.add_column("dems", sa.Column("hydrology_stats", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("dems", "hydrology_stats")
    op.drop_column("dems", "hydrology_path")
