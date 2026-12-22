"""Separate soup deadlines and allow direct-service products without station."""
from alembic import op
import sqlalchemy as sa

revision = "20261218_soup_timing"
down_revision = "20261218_restaurant_flow"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("products", "station_id", existing_type=sa.UUID(), nullable=True)
    op.add_column("dishes", sa.Column("soup_preparation_time", sa.Integer(), nullable=False, server_default="2"))
    op.add_column("dishes", sa.Column("soup_auto_ready", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("order_items", sa.Column("soup_preparation_minutes", sa.Integer(), nullable=True))
    op.add_column("order_items", sa.Column("soup_auto_ready", sa.Boolean(), nullable=True))
    op.add_column("order_items", sa.Column("soup_name", sa.String(100), nullable=True))
    op.add_column("order_items", sa.Column("soup_ready_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("order_items", sa.Column("soup_ready_method", sa.String(20), nullable=True))


def downgrade():
    # No arbitrary station assignment on downgrade; operator must assign a station first.
    if op.get_bind().execute(sa.text("SELECT 1 FROM products WHERE station_id IS NULL LIMIT 1")).first():
        raise RuntimeError("Asigna una estación a los productos sin estación antes de revertir.")
    op.alter_column("products", "station_id", existing_type=sa.UUID(), nullable=False)
    for name in ("soup_ready_method", "soup_ready_at", "soup_name", "soup_auto_ready", "soup_preparation_minutes"):
        op.drop_column("order_items", name)
    for name in ("soup_auto_ready", "soup_preparation_time"):
        op.drop_column("dishes", name)
