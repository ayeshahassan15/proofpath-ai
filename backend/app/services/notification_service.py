from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.database.base import utcnow
from app.models import Notification


def notify(db: Session, user_id: uuid.UUID, kind: str, title: str, body: str = "", link: str | None = None) -> None:
    db.add(Notification(user_id=user_id, kind=kind, title=title[:200], body=body, link=link))


def list_for(db: Session, user_id: uuid.UUID, unread_only: bool = False, limit: int = 50) -> dict:
    q = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    items = db.scalars(q.order_by(Notification.created_at.desc()).limit(limit))
    unread = db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user_id,
                                                                 Notification.read_at.is_(None))) or 0
    return {"items": [{"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
                       "read": n.read_at is not None, "created_at": n.created_at.isoformat()} for n in items],
            "unread": unread}


def mark_read(db: Session, user_id: uuid.UUID, notification_id: uuid.UUID | None = None) -> None:
    q = select(Notification).where(Notification.user_id == user_id, Notification.read_at.is_(None))
    if notification_id:
        n = db.get(Notification, notification_id)
        if n is None or n.user_id != user_id:
            raise NotFoundError("Notification not found")
        q = q.where(Notification.id == notification_id)
    for n in db.scalars(q):
        n.read_at = utcnow()
    db.commit()
