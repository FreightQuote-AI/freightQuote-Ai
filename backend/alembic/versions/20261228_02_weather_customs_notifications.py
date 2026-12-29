"""Add Weather Intelligence, Customs Agent, HS Code, and Notifications schema.

Revision ID: 20261228_02
Revises: 20261228_01
Create Date: 2026-12-28
"""
from alembic import op
import sqlalchemy as sa


revision = "20261228_02"
down_revision = "20261228_01"
branch_labels = None
depends_on = None


def _has_table(insp, name: str) -> bool:
    return name in insp.get_table_names()


def _has_col(insp, table: str, col: str) -> bool:
    return any(c["name"] == col for c in insp.get_columns(table))


def _has_index(insp, table: str, idx: str) -> bool:
    return any(i["name"] == idx for i in insp.get_indexes(table))


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Extend shipment_requests with optional customs metadata
    if _has_table(insp, "shipment_requests"):
        if not _has_col(insp, "shipment_requests", "cargo_description"):
            op.add_column("shipment_requests", sa.Column("cargo_description", sa.Text(), nullable=True))
        if not _has_col(insp, "shipment_requests", "country_of_origin"):
            op.add_column("shipment_requests", sa.Column("country_of_origin", sa.String(length=128), nullable=True))
        if not _has_col(insp, "shipment_requests", "declared_hs_code"):
            op.add_column("shipment_requests", sa.Column("declared_hs_code", sa.String(length=32), nullable=True))
        if not _has_index(insp, "shipment_requests", "ix_shipment_requests_declared_hs_code"):
            op.create_index("ix_shipment_requests_declared_hs_code", "shipment_requests", ["declared_hs_code"])

    # 2. Extend shipment_documents with versioning, OCR telemetry, and field-level verification
    if _has_table(insp, "shipment_documents"):
        add_cols = [
            ("version_number", sa.Column("version_number", sa.Integer(), nullable=False, server_default="1")),
            ("parent_document_id", sa.Column("parent_document_id", sa.String(length=36), nullable=True)),
            ("is_latest", sa.Column("is_latest", sa.Boolean(), nullable=False, server_default=sa.true())),
            ("is_submitted", sa.Column("is_submitted", sa.Boolean(), nullable=False, server_default=sa.true())),
            ("file_sha256", sa.Column("file_sha256", sa.String(length=64), nullable=True)),
            ("ocr_engine", sa.Column("ocr_engine", sa.String(length=64), nullable=True)),
            ("extraction_confidence", sa.Column("extraction_confidence", sa.Float(), nullable=True)),
            ("raw_extracted_text", sa.Column("raw_extracted_text", sa.Text(), nullable=True)),
            ("verified_fields", sa.Column("verified_fields", sa.JSON(), nullable=False, server_default="{}")),
            ("reviewed_by", sa.Column("reviewed_by", sa.String(length=36), nullable=True)),
            ("reviewed_at", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True)),
            ("submitted_at", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True)),
        ]
        for cname, col_def in add_cols:
            if not _has_col(insp, "shipment_documents", cname):
                op.add_column("shipment_documents", col_def)

        fks = [fk.get("name") for fk in insp.get_foreign_keys("shipment_documents")]
        if "fk_shipment_documents_reviewed_by" not in fks:
            op.create_foreign_key(
                "fk_shipment_documents_reviewed_by",
                "shipment_documents",
                "users",
                ["reviewed_by"],
                ["id"],
                ondelete="SET NULL",
            )
        for idx_name, cols in [
            ("ix_shipment_documents_parent_id", ["parent_document_id"]),
            ("ix_shipment_documents_is_latest", ["is_latest"]),
            ("ix_shipment_documents_file_sha256", ["file_sha256"]),
        ]:
            if not _has_index(insp, "shipment_documents", idx_name):
                op.create_index(idx_name, "shipment_documents", cols)

    # 3. Unified Notifications
    if not _has_table(insp, "notifications"):
        op.create_table(
            "notifications",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("shipment_id", sa.String(length=36), nullable=True),
            sa.Column("category", sa.String(length=32), nullable=False),
            sa.Column("severity", sa.String(length=32), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("dedup_key", sa.String(length=160), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=False),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["shipment_id"], ["shipment_requests.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
        op.create_index("ix_notifications_shipment_id", "notifications", ["shipment_id"])
        op.create_index("ix_notifications_category", "notifications", ["category"])
        op.create_index("ix_notifications_dedup_key", "notifications", ["dedup_key"])
        op.create_index("ix_notifications_is_read", "notifications", ["is_read"])
        op.create_index("ix_notifications_created_at", "notifications", ["created_at"])
        op.create_index("ix_notifications_user_read_created", "notifications", ["user_id", "is_read", "created_at"])

    # 4. Weather Intelligence Tables
    if not _has_table(insp, "weather_threshold_configs"):
        op.create_table(
            "weather_threshold_configs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("config_name", sa.String(length=64), nullable=False),
            sa.Column("wind_moderate_kmh", sa.Float(), nullable=False),
            sa.Column("wind_high_kmh", sa.Float(), nullable=False),
            sa.Column("wind_critical_kmh", sa.Float(), nullable=False),
            sa.Column("wave_moderate_m", sa.Float(), nullable=False),
            sa.Column("wave_high_m", sa.Float(), nullable=False),
            sa.Column("wave_critical_m", sa.Float(), nullable=False),
            sa.Column("precip_moderate_mm", sa.Float(), nullable=False),
            sa.Column("precip_high_mm", sa.Float(), nullable=False),
            sa.Column("visibility_low_m", sa.Float(), nullable=False),
            sa.Column("freshness_minutes", sa.Integer(), nullable=False),
            sa.Column("updated_by", sa.String(length=36), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("config_name"),
        )

    if not _has_table(insp, "weather_assessments"):
        op.create_table(
            "weather_assessments",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("customer_id", sa.String(length=36), nullable=True),
            sa.Column("shipment_id", sa.String(length=36), nullable=True),
            sa.Column("route_id", sa.String(length=32), nullable=True),
            sa.Column("origin", sa.String(length=128), nullable=False),
            sa.Column("destination", sa.String(length=128), nullable=False),
            sa.Column("provider_name", sa.String(length=64), nullable=False),
            sa.Column("assessment_type", sa.String(length=32), nullable=False),
            sa.Column("overall_risk_level", sa.String(length=32), nullable=False),
            sa.Column("risk_score", sa.Integer(), nullable=False),
            sa.Column("reasons_json", sa.JSON(), nullable=False),
            sa.Column("limitations_json", sa.JSON(), nullable=False),
            sa.Column("provider_status_json", sa.JSON(), nullable=False),
            sa.Column("report_payload_json", sa.JSON(), nullable=False),
            sa.Column("is_monitored", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("data_freshness_status", sa.String(length=32), nullable=False),
            sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["customer_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["shipment_id"], ["shipment_requests.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_weather_assessments_customer_id", "weather_assessments", ["customer_id"])
        op.create_index("ix_weather_assessments_shipment_id", "weather_assessments", ["shipment_id"])
        op.create_index("ix_weather_assessments_route_id", "weather_assessments", ["route_id"])
        op.create_index("ix_weather_assessments_origin", "weather_assessments", ["origin"])
        op.create_index("ix_weather_assessments_destination", "weather_assessments", ["destination"])
        op.create_index("ix_weather_assessments_overall_risk", "weather_assessments", ["overall_risk_level"])
        op.create_index("ix_weather_assessments_is_monitored", "weather_assessments", ["is_monitored"])
        op.create_index("ix_weather_assessments_created_at", "weather_assessments", ["created_at"])
        op.create_index("ix_weather_assessments_lane_created", "weather_assessments", ["origin", "destination", "created_at"])

    if not _has_table(insp, "weather_route_segments"):
        op.create_table(
            "weather_route_segments",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("assessment_id", sa.String(length=36), nullable=False),
            sa.Column("sequence_order", sa.Integer(), nullable=False),
            sa.Column("segment_label", sa.String(length=128), nullable=False),
            sa.Column("port_name", sa.String(length=128), nullable=False),
            sa.Column("segment_role", sa.String(length=32), nullable=False),
            sa.Column("latitude", sa.Float(), nullable=True),
            sa.Column("longitude", sa.Float(), nullable=True),
            sa.Column("coords_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("wind_speed_kmh", sa.Float(), nullable=True),
            sa.Column("wind_gusts_kmh", sa.Float(), nullable=True),
            sa.Column("wind_direction_degrees", sa.Float(), nullable=True),
            sa.Column("wave_height_m", sa.Float(), nullable=True),
            sa.Column("wave_direction_degrees", sa.Float(), nullable=True),
            sa.Column("wave_period_s", sa.Float(), nullable=True),
            sa.Column("swell_height_m", sa.Float(), nullable=True),
            sa.Column("precipitation_mm", sa.Float(), nullable=True),
            sa.Column("temperature_c", sa.Float(), nullable=True),
            sa.Column("visibility_m", sa.Float(), nullable=True),
            sa.Column("sea_condition_label", sa.String(length=64), nullable=True),
            sa.Column("risk_level", sa.String(length=32), nullable=False),
            sa.Column("risk_score", sa.Integer(), nullable=False),
            sa.Column("risk_reasons_json", sa.JSON(), nullable=False),
            sa.Column("forecast_timeline_json", sa.JSON(), nullable=False),
            sa.Column("data_classification", sa.String(length=32), nullable=False),
            sa.Column("unavailable_fields_json", sa.JSON(), nullable=False),
            sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["assessment_id"], ["weather_assessments.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_weather_route_segments_assessment_id", "weather_route_segments", ["assessment_id"])

    if not _has_table(insp, "weather_sync_logs"):
        op.create_table(
            "weather_sync_logs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("provider_name", sa.String(length=64), nullable=False),
            sa.Column("endpoint_type", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("origin", sa.String(length=128), nullable=True),
            sa.Column("destination", sa.String(length=128), nullable=True),
            sa.Column("shipment_id", sa.String(length=36), nullable=True),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("triggered_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["shipment_id"], ["shipment_requests.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["triggered_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_weather_sync_logs_status", "weather_sync_logs", ["status"])
        op.create_index("ix_weather_sync_logs_created_at", "weather_sync_logs", ["created_at"])

    # 5. Customs Tables
    if not _has_table(insp, "customs_rules"):
        op.create_table(
            "customs_rules",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("rule_code", sa.String(length=64), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("destination_country", sa.String(length=128), nullable=True),
            sa.Column("cargo_type", sa.String(length=128), nullable=True),
            sa.Column("mandatory_documents_json", sa.JSON(), nullable=False),
            sa.Column("mandatory_fields_json", sa.JSON(), nullable=False),
            sa.Column("restricted_keywords_json", sa.JSON(), nullable=False),
            sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
            sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
            sa.Column("version_number", sa.Integer(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_by", sa.String(length=36), nullable=True),
            sa.Column("updated_by", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_code"),
        )
        op.create_index("ix_customs_rules_rule_code", "customs_rules", ["rule_code"])
        op.create_index("ix_customs_rules_dest_country", "customs_rules", ["destination_country"])
        op.create_index("ix_customs_rules_cargo_type", "customs_rules", ["cargo_type"])
        op.create_index("ix_customs_rules_is_active", "customs_rules", ["is_active"])

    if not _has_table(insp, "customs_rule_versions"):
        op.create_table(
            "customs_rule_versions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("rule_id", sa.String(length=36), nullable=False),
            sa.Column("version_number", sa.Integer(), nullable=False),
            sa.Column("snapshot_json", sa.JSON(), nullable=False),
            sa.Column("changed_by", sa.String(length=36), nullable=True),
            sa.Column("changed_by_email", sa.String(length=128), nullable=True),
            sa.Column("change_reason", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["rule_id"], ["customs_rules.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["changed_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_customs_rule_versions_rule_id", "customs_rule_versions", ["rule_id"])

    if not _has_table(insp, "hs_code_catalog"):
        op.create_table(
            "hs_code_catalog",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("hs_code", sa.String(length=16), nullable=False),
            sa.Column("chapter", sa.String(length=16), nullable=False),
            sa.Column("heading", sa.String(length=16), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("category", sa.String(length=128), nullable=False),
            sa.Column("keywords_json", sa.JSON(), nullable=False),
            sa.Column("restricted_flag", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("restriction_note", sa.Text(), nullable=True),
            sa.Column("source_name", sa.String(length=128), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("hs_code"),
        )
        op.create_index("ix_hs_code_catalog_hs_code", "hs_code_catalog", ["hs_code"])
        op.create_index("ix_hs_code_catalog_chapter", "hs_code_catalog", ["chapter"])
        op.create_index("ix_hs_code_catalog_category", "hs_code_catalog", ["category"])

    if not _has_table(insp, "customs_shipment_assessments"):
        op.create_table(
            "customs_shipment_assessments",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("shipment_id", sa.String(length=36), nullable=False),
            sa.Column("customer_id", sa.String(length=36), nullable=False),
            sa.Column("workflow_stage", sa.String(length=64), nullable=False),
            sa.Column("verification_status", sa.String(length=32), nullable=False),
            sa.Column("risk_level", sa.String(length=32), nullable=False),
            sa.Column("clearance_readiness", sa.String(length=64), nullable=False),
            sa.Column("admin_decision", sa.String(length=32), nullable=False),
            sa.Column("hs_verification_status", sa.String(length=32), nullable=False),
            sa.Column("hs_admin_override_status", sa.String(length=32), nullable=True),
            sa.Column("hs_evidence_json", sa.JSON(), nullable=False),
            sa.Column("applied_rules_json", sa.JSON(), nullable=False),
            sa.Column("missing_documents_json", sa.JSON(), nullable=False),
            sa.Column("missing_fields_json", sa.JSON(), nullable=False),
            sa.Column("discrepancies_json", sa.JSON(), nullable=False),
            sa.Column("risk_reasons_json", sa.JSON(), nullable=False),
            sa.Column("admin_notes", sa.Text(), nullable=True),
            sa.Column("reviewed_by", sa.String(length=36), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["shipment_id"], ["shipment_requests.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["customer_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("shipment_id"),
        )
        op.create_index("ix_customs_ship_assess_shipment_id", "customs_shipment_assessments", ["shipment_id"])
        op.create_index("ix_customs_ship_assess_customer_id", "customs_shipment_assessments", ["customer_id"])
        op.create_index("ix_customs_ship_assess_risk_level", "customs_shipment_assessments", ["risk_level"])
        op.create_index("ix_customs_ship_assess_readiness", "customs_shipment_assessments", ["clearance_readiness"])

    if not _has_table(insp, "customs_audit_entries"):
        op.create_table(
            "customs_audit_entries",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("shipment_id", sa.String(length=36), nullable=True),
            sa.Column("document_id", sa.String(length=36), nullable=True),
            sa.Column("rule_id", sa.String(length=36), nullable=True),
            sa.Column("actor_id", sa.String(length=36), nullable=True),
            sa.Column("actor_email", sa.String(length=128), nullable=True),
            sa.Column("actor_role", sa.String(length=32), nullable=True),
            sa.Column("action", sa.String(length=64), nullable=False),
            sa.Column("previous_value_json", sa.JSON(), nullable=True),
            sa.Column("new_value_json", sa.JSON(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["shipment_id"], ["shipment_requests.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["document_id"], ["shipment_documents.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["rule_id"], ["customs_rules.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_customs_audit_shipment_id", "customs_audit_entries", ["shipment_id"])
        op.create_index("ix_customs_audit_document_id", "customs_audit_entries", ["document_id"])
        op.create_index("ix_customs_audit_action", "customs_audit_entries", ["action"])
        op.create_index("ix_customs_audit_created_at", "customs_audit_entries", ["created_at"])


def downgrade() -> None:
    for tbl in (
        "customs_audit_entries",
        "customs_shipment_assessments",
        "hs_code_catalog",
        "customs_rule_versions",
        "customs_rules",
        "weather_sync_logs",
        "weather_route_segments",
        "weather_assessments",
        "weather_threshold_configs",
        "notifications",
    ):
        op.drop_table(tbl)

    op.drop_index("ix_shipment_documents_file_sha256", table_name="shipment_documents")
    op.drop_index("ix_shipment_documents_is_latest", table_name="shipment_documents")
    op.drop_index("ix_shipment_documents_parent_id", table_name="shipment_documents")
    op.drop_constraint("fk_shipment_documents_reviewed_by", "shipment_documents", type_="foreignkey")
    for col in (
        "submitted_at",
        "reviewed_at",
        "reviewed_by",
        "verified_fields",
        "raw_extracted_text",
        "extraction_confidence",
        "ocr_engine",
        "file_sha256",
        "is_submitted",
        "is_latest",
        "parent_document_id",
        "version_number",
    ):
        op.drop_column("shipment_documents", col)

    op.drop_index("ix_shipment_requests_declared_hs_code", table_name="shipment_requests")
    op.drop_column("shipment_requests", "declared_hs_code")
    op.drop_column("shipment_requests", "country_of_origin")
    op.drop_column("shipment_requests", "cargo_description")
