import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Boolean, Index, JSON
from app.database.base import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    shipment_id = Column(String(36), ForeignKey("shipment_requests.id", ondelete="SET NULL"), nullable=True, index=True)
    category = Column(String(32), nullable=False, default="SYSTEM", index=True)  # WEATHER | CUSTOMS | QUOTATION | SYSTEM
    severity = Column(String(32), nullable=False, default="INFO")  # INFO | WARNING | HIGH | CRITICAL
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    dedup_key = Column(String(160), nullable=True, index=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_notifications_user_read_created", "user_id", "is_read", "created_at"),
    )
