"""Configurable dishes, dispatches, beverage service and takeaway."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "20261218_restaurant_flow"
down_revision = "20261008_session_meal"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("products", sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("dishes", sa.Column("customization", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    op.add_column("dishes", sa.Column("soup_first", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("order_items", sa.Column("dispatch_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("order_items", sa.Column("waiter_managed", sa.Boolean(), nullable=True))
    op.add_column("order_items", sa.Column("soup_status", sa.String(20), nullable=True))
    op.add_column("order_items", sa.Column("preparation_minutes", sa.Integer(), nullable=True))
    op.add_column("sessions", sa.Column("takeaway", sa.Boolean(), nullable=False, server_default=sa.false()))
    # Preserve legacy online beverage preparation (only waiter orders bypass kitchen).
    op.execute("UPDATE order_items SET waiter_managed = false FROM orders WHERE order_items.order_id = orders.id AND orders.order_type IN ('ONLINE', 'DOMICILIO')")
    # A category alone is safe: dishes and prices are defined by the restaurant.
    op.execute("""INSERT INTO categories (id, name, description, color, icon, display_order, active)
        SELECT 'f7a49d8e-0869-46fb-b71d-33a7dadf3aac', 'Adicionales', 'Porciones y acompañamientos por separado', '#b40000', '+', 99, true
        WHERE NOT EXISTS (SELECT 1 FROM categories WHERE lower(trim(name)) = 'adicionales')
        ON CONFLICT DO NOTHING""")

def downgrade():
    op.drop_column("products", "archived")
    op.drop_column("sessions", "takeaway")
    for column in ("preparation_minutes", "soup_status", "waiter_managed", "dispatch_id"):
        op.drop_column("order_items", column)
    op.drop_column("dishes", "soup_first")
    op.drop_column("dishes", "customization")
