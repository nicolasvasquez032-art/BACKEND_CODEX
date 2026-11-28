"""Add company profile metadata and team members table.

Revision ID: 202611280001
Revises: b284e7817d0a
Create Date: 2026-11-28 18:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "202611280001"
down_revision: str | None = "b284e7817d0a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("sector", sa.String(length=100), nullable=True))
    op.add_column("usuarios", sa.Column("ubicacion", sa.String(length=180), nullable=True))
    op.add_column(
        "usuarios",
        sa.Column("color_index", sa.Integer(), server_default="0", nullable=False),
    )

    op.create_table(
        "empresa_equipo",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("empresa_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("role", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["empresa_id"], ["usuarios.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("empresa_id", "email", name="uq_empresa_equipo_email"),
    )
    op.create_index(
        op.f("ix_empresa_equipo_empresa_id"),
        "empresa_equipo",
        ["empresa_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_empresa_equipo_empresa_id"), table_name="empresa_equipo")
    op.drop_table("empresa_equipo")
    op.drop_column("usuarios", "color_index")
    op.drop_column("usuarios", "ubicacion")
    op.drop_column("usuarios", "sector")
