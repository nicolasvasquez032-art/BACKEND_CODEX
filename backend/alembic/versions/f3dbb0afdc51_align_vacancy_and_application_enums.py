"""Align persisted states and required profile fields with the ORM."""

from alembic import op

revision = "f3dbb0afdc51"
down_revision = "b73f821ad5e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS nombre VARCHAR(180)")
    op.execute("ALTER TABLE perfiles_candidato ADD COLUMN IF NOT EXISTS cv_file_url VARCHAR(500)")
    states = {
        ("vacante_estado", "vacantes"): ("activa", "pausada", "cerrada", "bloqueada"),
        ("postulacion_estado", "postulaciones"): ("postulado", "entrevista", "rechazado", "contratado"),
    }
    for (enum_name, table), labels in states.items():
        for label in labels:
            orm_label = label.upper()
            op.execute(f"""
                DO $$
                BEGIN
                    IF EXISTS (
                        SELECT 1 FROM pg_enum WHERE enumtypid = '{enum_name}'::regtype
                        AND enumlabel = '{label}'
                    ) THEN
                        IF EXISTS (
                            SELECT 1 FROM pg_enum WHERE enumtypid = '{enum_name}'::regtype
                            AND enumlabel = '{orm_label}'
                        ) THEN
                            UPDATE {table} SET estado = '{orm_label}' WHERE estado = '{label}';
                        ELSE
                            ALTER TYPE {enum_name} RENAME VALUE '{label}' TO '{orm_label}';
                        END IF;
                    END IF;
                END;
                $$;
            """)


def downgrade() -> None:
    # Existing releases already expect these enum labels and profile columns.
    pass
