"""Add shipment document verification foundation.

Revision ID: 20261228_01
Revises: 20261210_01
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa


revision = "20261228_01"
down_revision = "20261210_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shipment_documents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("customer_id", sa.String(length=36), nullable=False),
        sa.Column("shipment_id", sa.String(length=36), nullable=True),
        sa.Column("document_type", sa.String(length=64), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.String(length=32), nullable=False),
        sa.Column("processing_status", sa.String(length=32), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("extracted_fields", sa.JSON(), nullable=False),
        sa.Column("verification_result", sa.JSON(), nullable=False),
        sa.Column("admin_comments", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["shipment_id"], ["shipment_requests.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_shipment_documents_customer_id", "shipment_documents", ["customer_id"])
    op.create_index("ix_shipment_documents_shipment_id", "shipment_documents", ["shipment_id"])
    op.create_index("ix_shipment_documents_owner_status", "shipment_documents", ["customer_id", "review_status"])


def downgrade() -> None:
    op.drop_index("ix_shipment_documents_owner_status", table_name="shipment_documents")
    op.drop_index("ix_shipment_documents_shipment_id", table_name="shipment_documents")
    op.drop_index("ix_shipment_documents_customer_id", table_name="shipment_documents")
    op.drop_table("shipment_documents")
