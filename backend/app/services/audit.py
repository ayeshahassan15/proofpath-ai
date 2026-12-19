from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import redact
from app.database.base import utcnow
from app.models import ActivityEvent, AuditLog


def audit(
    db: Session,
    action: str,
    *,
    actor_id: uuid.UUID | None,
    target_type: str | None = None,
    target_id: str | uuid.UUID | None = None,
    ip_hash: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            created_at=utcnow(),
            actor_user_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id else None,
            ip_hash=ip_hash,
            details=redact(details or {}),  # type: ignore[arg-type]
        )
    )


def record_activity(
    db: Session, user_id: uuid.UUID, kind: str, ref_id: str | uuid.UUID | None = None, **meta: Any
) -> None:
    db.add(
        ActivityEvent(user_id=user_id, created_at=utcnow(), kind=kind, ref_id=str(ref_id) if ref_id else None, meta=meta)
    )
