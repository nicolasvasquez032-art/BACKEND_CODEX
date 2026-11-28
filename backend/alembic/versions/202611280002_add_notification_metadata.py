"""Add metadata JSON column to notificaciones table.

Revision ID: 202611280002
Revises: 202611280001
Create Date: 2026-11-28 18:16:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "202611280002"
down_revision: str | None = "202611280001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("notificaciones", sa.Column("metadata", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("notificaciones", "metadata")
