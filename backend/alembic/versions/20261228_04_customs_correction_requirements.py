"""Persist explicit customs correction requirements.

Revision ID: 20261228_04
Revises: 20261228_03
"""
from alembic import op
import sqlalchemy as sa

revision = "20261228_04"
down_revision = "20261228_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "customs_shipment_assessments" in inspector.get_table_names() and not any(
        column["name"] == "correction_requirements_json"
        for column in inspector.get_columns("customs_shipment_assessments")
    ):
        op.add_column(
            "customs_shipment_assessments",
            sa.Column("correction_requirements_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        )
        op.alter_column("customs_shipment_assessments", "correction_requirements_json", server_default=None)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "customs_shipment_assessments" in inspector.get_table_names() and any(
        column["name"] == "correction_requirements_json"
        for column in inspector.get_columns("customs_shipment_assessments")
    ):
        op.drop_column("customs_shipment_assessments", "correction_requirements_json")
