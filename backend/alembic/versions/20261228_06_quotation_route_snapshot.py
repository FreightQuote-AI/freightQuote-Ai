"""Persist immutable route geometry and waypoints on each quotation."""
from alembic import op
import sqlalchemy as sa

revision = "20261228_06"
down_revision = "20261228_05"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "route_snapshot_json" not in {c["name"] for c in inspector.get_columns("quotations")}:
        op.add_column("quotations", sa.Column("route_snapshot_json", sa.JSON(), nullable=True))


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "route_snapshot_json" in {c["name"] for c in inspector.get_columns("quotations")}:
        op.drop_column("quotations", "route_snapshot_json")
