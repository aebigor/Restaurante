"""Add the read-only Contador role."""
from alembic import op
import sqlalchemy as sa

revision = "20261218_accounting_role"
down_revision = "20261218_soup_timing"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(sa.text("""
        INSERT INTO roles (id, name, description)
        VALUES ('d498c91a-4504-44e4-bcbc-ee509e623c79', 'Contador', 'Consulta de ventas, cierres y exportación contable')
        ON CONFLICT (name) DO NOTHING
    """))


def downgrade():
    # Preserve existing user accounts; refuse to remove a role still in use.
    if op.get_bind().execute(sa.text("SELECT 1 FROM users JOIN roles ON users.role_id=roles.id WHERE roles.name='Contador' LIMIT 1")).first():
        raise RuntimeError("Reasigna los usuarios Contador antes de revertir esta migración.")
    op.execute(sa.text("DELETE FROM roles WHERE id='d498c91a-4504-44e4-bcbc-ee509e623c79' AND name='Contador'"))
