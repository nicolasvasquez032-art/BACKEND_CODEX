"""Track processed PRO payments and subscription expiry."""

from alembic import op
import sqlalchemy as sa

revision = "b284e7817d0a"
down_revision = "f3dbb0afdc51"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("premium_expires_at", sa.DateTime(timezone=True)))
    op.create_table(
        "pagos_pro",
        sa.Column("payment_id", sa.String(128), primary_key=True),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("usuarios.id"), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("pagos_pro")
    op.drop_column("usuarios", "premium_expires_at")
