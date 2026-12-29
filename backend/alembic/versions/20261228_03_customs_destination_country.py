"""Store destination country for customs-rule matching.

Revision ID: 20261228_03
Revises: 20261228_02
"""
from alembic import op
import sqlalchemy as sa

revision = "20261228_03"
down_revision = "20261228_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "shipment_requests" in inspector.get_table_names() and not any(
        col["name"] == "destination_country" for col in inspector.get_columns("shipment_requests")
    ):
        op.add_column("shipment_requests", sa.Column("destination_country", sa.String(128), nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "shipment_requests" in inspector.get_table_names() and any(
        col["name"] == "destination_country" for col in inspector.get_columns("shipment_requests")
    ):
        op.drop_column("shipment_requests", "destination_country")
