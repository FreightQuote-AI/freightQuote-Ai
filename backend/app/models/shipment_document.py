import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Index, JSON, Integer, Float, Boolean
from app.database.base import Base


class ShipmentDocument(Base):
    __tablename__ = "shipment_documents"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    customer_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    shipment_id = Column(String(36), ForeignKey("shipment_requests.id", ondelete="SET NULL"), nullable=True, index=True)
    document_type = Column(String(64), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    content_type = Column(String(128), nullable=False)
    size_bytes = Column(String(32), nullable=False)
    version_number = Column(Integer, nullable=False, default=1)
    parent_document_id = Column(String(36), nullable=True, index=True)
    is_latest = Column(Boolean, nullable=False, default=True, index=True)
    is_submitted = Column(Boolean, nullable=False, default=True)
    file_sha256 = Column(String(64), nullable=True, index=True)
    ocr_engine = Column(String(64), nullable=True)
    extraction_confidence = Column(Float, nullable=True)
    raw_extracted_text = Column(Text, nullable=True)
    processing_status = Column(String(32), nullable=False, default="UPLOADED")
    review_status = Column(String(32), nullable=False, default="PENDING")
    extracted_fields = Column(JSON, nullable=False, default=dict)
    extraction_results = Column(JSON, nullable=False, default=dict)
    verified_fields = Column(JSON, nullable=False, default=dict)
    verification_result = Column(JSON, nullable=False, default=dict)
    admin_comments = Column(Text, nullable=True)
    reviewed_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (Index("ix_shipment_documents_owner_status", "customer_id", "review_status"),)
