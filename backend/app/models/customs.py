import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Text, DateTime, ForeignKey, Boolean, JSON, Index
from sqlalchemy.orm import relationship
from app.database.base import Base


class CustomsRule(Base):
    __tablename__ = "customs_rules"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    rule_code = Column(String(64), nullable=False, unique=True, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    destination_country = Column(String(128), nullable=True, index=True)
    cargo_type = Column(String(128), nullable=True, index=True)
    mandatory_documents_json = Column(JSON, nullable=False, default=list)
    mandatory_fields_json = Column(JSON, nullable=False, default=list)
    restricted_keywords_json = Column(JSON, nullable=False, default=list)
    effective_from = Column(DateTime(timezone=True), nullable=True)
    effective_to = Column(DateTime(timezone=True), nullable=True)
    version_number = Column(Integer, nullable=False, default=1)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    versions = relationship(
        "CustomsRuleVersion",
        back_populates="rule",
        cascade="all, delete-orphan",
        order_by="CustomsRuleVersion.version_number.desc()",
    )


class CustomsRuleVersion(Base):
    __tablename__ = "customs_rule_versions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    rule_id = Column(String(36), ForeignKey("customs_rules.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    snapshot_json = Column(JSON, nullable=False, default=dict)
    changed_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    changed_by_email = Column(String(128), nullable=True)
    change_reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    rule = relationship("CustomsRule", back_populates="versions")


class HsCodeCatalog(Base):
    __tablename__ = "hs_code_catalog"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    hs_code = Column(String(16), nullable=False, unique=True, index=True)
    chapter = Column(String(16), nullable=False, index=True)
    heading = Column(String(16), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(128), nullable=False, index=True)
    keywords_json = Column(JSON, nullable=False, default=list)
    restricted_flag = Column(Boolean, nullable=False, default=False)
    restriction_note = Column(Text, nullable=True)
    source_name = Column(String(128), nullable=False, default="WCO Harmonized System 2022 Reference")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class CustomsShipmentAssessment(Base):
    __tablename__ = "customs_shipment_assessments"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    shipment_id = Column(String(36), ForeignKey("shipment_requests.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    customer_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_stage = Column(String(64), nullable=False, default="SHIPMENT_CREATED")
    # SHIPMENT_CREATED -> DOCUMENTS_UPLOADED -> AI_VERIFICATION -> ADMIN_VERIFICATION -> CLEARANCE_READINESS
    verification_status = Column(String(32), nullable=False, default="Pending")
    # Passed | Failed | Needs Review | Unable to Verify | Pending
    risk_level = Column(String(32), nullable=False, default="LOW", index=True)  # LOW | MEDIUM | HIGH
    clearance_readiness = Column(String(64), nullable=False, default="NOT_READY", index=True)
    # NOT_READY | UNDER_ADMIN_REVIEW | CORRECTION_REQUIRED | ESCALATED | READY_FOR_CLEARANCE | REJECTED
    admin_decision = Column(String(32), nullable=False, default="PENDING")  # PENDING | APPROVED | REJECTED | CORRECTION_REQUIRED | ESCALATED
    hs_verification_status = Column(String(32), nullable=False, default="Unable to Verify")
    hs_admin_override_status = Column(String(32), nullable=True)
    hs_evidence_json = Column(JSON, nullable=False, default=dict)
    applied_rules_json = Column(JSON, nullable=False, default=list)
    missing_documents_json = Column(JSON, nullable=False, default=list)
    missing_fields_json = Column(JSON, nullable=False, default=list)
    discrepancies_json = Column(JSON, nullable=False, default=list)
    risk_reasons_json = Column(JSON, nullable=False, default=list)
    correction_requirements_json = Column(JSON, nullable=False, default=list)
    admin_notes = Column(Text, nullable=True)
    reviewed_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class CustomsAuditEntry(Base):
    __tablename__ = "customs_audit_entries"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    shipment_id = Column(String(36), ForeignKey("shipment_requests.id", ondelete="CASCADE"), nullable=True, index=True)
    document_id = Column(String(36), ForeignKey("shipment_documents.id", ondelete="SET NULL"), nullable=True, index=True)
    rule_id = Column(String(36), ForeignKey("customs_rules.id", ondelete="SET NULL"), nullable=True)
    actor_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_email = Column(String(128), nullable=True)
    actor_role = Column(String(32), nullable=True)
    action = Column(String(64), nullable=False, index=True)
    previous_value_json = Column(JSON, nullable=True)
    new_value_json = Column(JSON, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
