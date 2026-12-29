from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from app.models.notification import Notification


class NotificationService:
    @staticmethod
    def create_notification(
        db: Session,
        user_id: str,
        category: str,
        severity: str,
        title: str,
        message: str,
        shipment_id: Optional[str] = None,
        dedup_key: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        dedup_unread_only: bool = True,
    ) -> tuple[Notification, bool]:
        """
        Creates a persisted user notification with deduplication so repeated
        evaluations of identical conditions do not spam duplicate alerts.
        Returns (notification, created_new_bool).
        """
        if dedup_key:
            q = db.query(Notification).filter(
                Notification.user_id == user_id,
                Notification.dedup_key == dedup_key,
            )
            if dedup_unread_only:
                q = q.filter(Notification.is_read == False)
            existing = q.order_by(Notification.created_at.desc()).first()
            if existing:
                return existing, False

        notif = Notification(
            user_id=user_id,
            shipment_id=shipment_id,
            category=category.upper(),
            severity=severity.upper(),
            title=title,
            message=message,
            dedup_key=dedup_key,
            metadata_json=metadata or {},
        )
        db.add(notif)
        db.commit()
        db.refresh(notif)
        return notif, True

    @staticmethod
    def list_user_notifications(
        db: Session,
        user_id: str,
        category: Optional[str] = None,
        unread_only: bool = False,
        limit: int = 100,
    ) -> List[Notification]:
        q = db.query(Notification).filter(Notification.user_id == user_id)
        if category:
            q = q.filter(Notification.category == category.upper())
        if unread_only:
            q = q.filter(Notification.is_read == False)
        return q.order_by(Notification.created_at.desc()).limit(limit).all()

    @staticmethod
    def mark_read(db: Session, notification_id: str, user_id: str) -> Optional[Notification]:
        notif = (
            db.query(Notification)
            .filter(Notification.id == notification_id, Notification.user_id == user_id)
            .first()
        )
        if not notif:
            return None
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(notif)
        return notif

    @staticmethod
    def mark_all_read(db: Session, user_id: str, category: Optional[str] = None) -> int:
        q = db.query(Notification).filter(Notification.user_id == user_id, Notification.is_read == False)
        if category:
            q = q.filter(Notification.category == category.upper())
        now = datetime.now(timezone.utc)
        count = q.update({"is_read": True, "read_at": now}, synchronize_session=False)
        db.commit()
        return count
