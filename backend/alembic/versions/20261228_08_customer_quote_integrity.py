"""Persist onboarding and quotation weather; enforce current document version.

Existing document rows are retained. Where legacy data has multiple current
versions for the same shipment/category, only the newest remains current and
older versions remain available as history.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261228_08"
down_revision = "20261228_07"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "welcome_completed" not in {c["name"] for c in inspector.get_columns("users")}:
        op.add_column("users", sa.Column("welcome_completed", sa.Boolean(), nullable=False, server_default=sa.true()))
        op.alter_column("users", "welcome_completed", server_default=sa.false())
    if "origin_country" not in {c["name"] for c in inspector.get_columns("shipment_requests")}:
        op.add_column("shipment_requests", sa.Column("origin_country", sa.String(128), nullable=True))
    cols = {c["name"] for c in inspector.get_columns("quotations")}
    if "weather_snapshot_json" not in cols:
        op.add_column("quotations", sa.Column("weather_snapshot_json", sa.JSON(), nullable=True))
    if "weather_status" not in cols:
        op.add_column("quotations", sa.Column("weather_status", sa.String(32), nullable=False,
            server_default="WEATHER_ASSESSMENT_PENDING"))
    if "shipment_snapshot_json" not in cols:
        op.add_column("quotations", sa.Column("shipment_snapshot_json", sa.JSON(), nullable=True))
    valid_until = next((c for c in inspector.get_columns("quotations") if c["name"] == "valid_until"), None)
    if valid_until and not valid_until["nullable"]:
        op.alter_column("quotations", "valid_until", existing_type=sa.DateTime(timezone=True), nullable=True)
    doc_cols = {c["name"] for c in inspector.get_columns("shipment_documents")}
    if {"shipment_id", "document_type", "is_latest", "created_at"}.issubset(doc_cols):
        bind.execute(sa.text("""
            WITH ranked AS (
              SELECT id, row_number() OVER (
                PARTITION BY shipment_id, document_type
                ORDER BY version_number DESC, created_at DESC, id DESC
              ) AS position
              FROM shipment_documents
              WHERE is_latest = TRUE AND shipment_id IS NOT NULL
            )
            UPDATE shipment_documents d SET is_latest = FALSE
            FROM ranked r WHERE d.id = r.id AND r.position > 1
        """))
        if "ix_shipment_documents_one_current" not in {i["name"] for i in inspector.get_indexes("shipment_documents")}:
            op.create_index("ix_shipment_documents_one_current", "shipment_documents",
                ["shipment_id", "document_type"], unique=True,
                postgresql_where=sa.text("is_latest = TRUE AND shipment_id IS NOT NULL"))
    if "customs_rules" in inspector.get_table_names():
        rule_cols = {c["name"] for c in inspector.get_columns("customs_rules")}
        if {"created_by", "rule_code", "mandatory_documents_json"}.issubset(rule_cols):
            bind.execute(sa.text("""
                UPDATE customs_rules SET mandatory_documents_json = '[]'
                WHERE rule_code = 'GENERAL_EXPORT_DOCUMENTS' AND created_by IS NULL
                  AND mandatory_documents_json::jsonb = '["Commercial Invoice", "Packing List", "Bill of Lading", "Certificate of Origin"]'::jsonb
            """))


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "shipment_documents" in inspector.get_table_names() and "ix_shipment_documents_one_current" in {i["name"] for i in inspector.get_indexes("shipment_documents")}:
        op.drop_index("ix_shipment_documents_one_current", table_name="shipment_documents")
    if "quotations" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("quotations")}
        if "valid_until" in cols:
            if bind.execute(sa.text("SELECT count(*) FROM quotations WHERE valid_until IS NULL")).scalar_one():
                raise RuntimeError("Cannot downgrade while quotations have no configured validity date.")
            op.alter_column("quotations", "valid_until", existing_type=sa.DateTime(timezone=True), nullable=False)
        if "weather_status" in cols:
            op.drop_column("quotations", "weather_status")
        if "shipment_snapshot_json" in cols:
            op.drop_column("quotations", "shipment_snapshot_json")
        if "weather_snapshot_json" in cols:
            op.drop_column("quotations", "weather_snapshot_json")
    if "shipment_requests" in inspector.get_table_names() and "origin_country" in {c["name"] for c in inspector.get_columns("shipment_requests")}:
        op.drop_column("shipment_requests", "origin_country")
    if "users" in inspector.get_table_names() and "welcome_completed" in {c["name"] for c in inspector.get_columns("users")}:
        op.drop_column("users", "welcome_completed")
