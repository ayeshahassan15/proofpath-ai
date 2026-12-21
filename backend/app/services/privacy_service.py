"""Personal data export and account deletion.

Export: every row in every table that belongs to the user (columns named user_id / owner_user_id), minus secrets
(password hashes, token hashes, encrypted access tokens, server file paths, hidden assessment answers).
Deletion: removes stored files, then the user row; database foreign keys cascade to all owned rows. Audit entries
keep only a hashed identifier.
"""

from __future__ import annotations

import shutil
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import hash_identifier, verify_password
from app.database.base import Base, utcnow
from app.models import User, UserDocument
from app.services.audit import audit

SECRET_COLUMNS = {"password_hash", "token_hash", "access_token_encrypted", "storage_path", "hidden", "ip_hash",
                  "user_agent_hash"}
SKIP_TABLES = {"agent_checkpoints", "agent_checkpoint_writes", "document_chunks"}


def _jsonable(v: Any) -> Any:
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, datetime | date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


def export_user_data(db: Session, user_id: uuid.UUID) -> dict:
    user = db.get(User, user_id)
    out: dict[str, Any] = {
        "format": "proofpath-export-v1", "exported_at": utcnow().isoformat(),
        "note": "All personal data ProofPath AI stores about your account. Secrets (password hash, tokens) and "
                "server file paths are excluded. Uploaded files can be downloaded individually from Documents.",
        "user": {c.name: _jsonable(getattr(user, c.key)) for c in User.__table__.columns
                 if c.name not in SECRET_COLUMNS},
        "tables": {},
    }
    for table in Base.metadata.sorted_tables:
        if table.name in SKIP_TABLES or table.name == "users":
            continue
        col = table.c.get("user_id") if "user_id" in table.c else table.c.get("owner_user_id")
        if col is None:
            continue
        rows = db.execute(select(table).where(col == user_id)).mappings().all()
        if rows:
            out["tables"][table.name] = [{k: _jsonable(v) for k, v in r.items() if k not in SECRET_COLUMNS}
                                         for r in rows]
    audit(db, "privacy.data_exported", actor_id=user_id, target_type="user", target_id=str(user_id))
    db.commit()
    return out


def delete_account(db: Session, user_id: uuid.UUID, password: str) -> None:
    user = db.get(User, user_id)
    if user is None or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Password is incorrect", code="invalid_password")
    from app.services import storage

    for doc in db.scalars(select(UserDocument).where(UserDocument.user_id == user_id)):
        storage.delete(doc.storage_path)
    folder = Path(get_settings().upload_dir) / str(user_id)
    if folder.is_dir():
        shutil.rmtree(folder, ignore_errors=True)
    audit(db, "privacy.account_deleted", actor_id=None, target_type="user",
          details={"user_hash": hash_identifier(str(user_id))})
    db.execute(delete(User).where(User.id == user_id))
    db.commit()
