"""Registration, login, sessions, email verification and password reset."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError, ValidationFailed
from app.core.security import (
    hash_password,
    hash_token,
    needs_rehash,
    new_token,
    validate_password_strength,
    verify_password,
)
from app.database.base import utcnow
from app.models import AuthToken, Role, User, UserPreferences, UserProfile, UserRole, UserSession
from app.services.audit import audit
from app.services.email import send_email

DEFAULT_ROLES = {
    "learner": "Standard learner account",
    "reviewer": "Can independently review submitted evidence",
    "admin": "Platform administration",
}

# Pre-computed hash used to equalise timing when the email does not exist.
_DUMMY_HASH = hash_password("dummy-password-for-timing-1A!")


@dataclass
class IssuedSession:
    token: str
    session: UserSession


def ensure_roles(db: Session) -> dict[str, Role]:
    existing = {r.name: r for r in db.scalars(select(Role))}
    for name, desc in DEFAULT_ROLES.items():
        if name not in existing:
            role = Role(name=name, description=desc)
            db.add(role)
            existing[name] = role
    db.flush()
    return existing


def grant_role(db: Session, user: User, role_name: str) -> None:
    roles = ensure_roles(db)
    role = roles[role_name]
    if role not in user.roles:
        db.add(UserRole(user_id=user.id, role_id=role.id))
        db.flush()
        db.refresh(user)


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower().strip(), User.deleted_at.is_(None)))


def register(db: Session, *, name: str, email: str, password: str, language: str = "en") -> User:
    problems = validate_password_strength(password)
    if problems:
        raise ValidationFailed("Password is too weak", details={"password": problems})
    email = email.lower().strip()
    if db.scalar(select(User.id).where(User.email == email)):
        raise ConflictError("An account with this email already exists", code="email_taken")
    user = User(name=name.strip(), email=email, password_hash=hash_password(password))
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id))
    db.add(UserPreferences(user_id=user.id, ui_language=language, explanation_language=language))
    grant_role(db, user, "learner")
    audit(db, "auth.register", actor_id=user.id, target_type="user", target_id=user.id)
    send_verification_email(db, user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise UnauthorizedError("Incorrect email or password", code="invalid_credentials")
    if not verify_password(password, user.password_hash):
        audit(db, "auth.login_failed", actor_id=user.id, target_type="user", target_id=user.id)
        db.commit()
        raise UnauthorizedError("Incorrect email or password", code="invalid_credentials")
    if not user.is_active:
        raise UnauthorizedError("This account is disabled", code="account_disabled")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = utcnow()
    return user


def create_session(db: Session, user: User, *, ip_hash: str | None, user_agent: str | None) -> IssuedSession:
    token = new_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=utcnow() + timedelta(hours=get_settings().session_ttl_hours),
        last_seen_at=utcnow(),
        ip_hash=ip_hash,
        user_agent=(user_agent or "")[:300],
    )
    db.add(session)
    db.flush()
    return IssuedSession(token=token, session=session)


def resolve_session(db: Session, token: str) -> tuple[User, UserSession] | None:
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None or session.revoked_at is not None:
        return None
    now = utcnow()
    expires = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=now.tzinfo)
    if expires <= now:
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        return None
    last = session.last_seen_at
    if last is None or (now - (last if last.tzinfo else last.replace(tzinfo=now.tzinfo))) > timedelta(minutes=5):
        session.last_seen_at = now
        db.commit()
    return user, session


def revoke_session(db: Session, session_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    res = db.execute(
        update(UserSession)
        .where(UserSession.id == session_id, UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    return bool(res.rowcount)


def revoke_all_sessions(db: Session, user_id: uuid.UUID, except_id: uuid.UUID | None = None) -> int:
    q = update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    if except_id:
        q = q.where(UserSession.id != except_id)
    return db.execute(q.values(revoked_at=utcnow())).rowcount or 0


def _issue_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    db.execute(
        update(AuthToken)
        .where(AuthToken.user_id == user.id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None))
        .values(used_at=utcnow())
    )
    token = new_token()
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=hash_token(token), expires_at=utcnow() + ttl))
    db.flush()
    return token


def _consume_token(db: Session, token: str, purpose: str) -> User:
    row = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(token), AuthToken.purpose == purpose))
    now = utcnow()
    if row is None or row.used_at is not None:
        raise ValidationFailed("This link is invalid or has already been used", code="invalid_token")
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=now.tzinfo)
    if expires <= now:
        raise ValidationFailed("This link has expired", code="expired_token")
    row.used_at = now
    user = db.get(User, row.user_id)
    if user is None:
        raise ValidationFailed("This link is invalid", code="invalid_token")
    return user


def send_verification_email(db: Session, user: User) -> bool:
    token = _issue_token(db, user, "verify_email", timedelta(hours=48))
    link = f"{get_settings().frontend_url}/verify-email?token={token}"
    return send_email(
        user.email,
        "Verify your ProofPath AI email",
        f"Hello {user.name},\n\nConfirm your email address by opening this link:\n{link}\n\n"
        "If you did not create an account you can ignore this message.",
    )


def verify_email(db: Session, token: str) -> User:
    user = _consume_token(db, token, "verify_email")
    user.email_verified_at = utcnow()
    audit(db, "auth.email_verified", actor_id=user.id, target_type="user", target_id=user.id)
    return user


def request_password_reset(db: Session, email: str) -> None:
    user = get_user_by_email(db, email)
    if user is None:
        return  # do not reveal whether the email exists
    token = _issue_token(db, user, "reset_password", timedelta(hours=1))
    link = f"{get_settings().frontend_url}/reset-password?token={token}"
    send_email(
        user.email,
        "Reset your ProofPath AI password",
        f"Hello {user.name},\n\nReset your password with this link (valid for 1 hour):\n{link}\n\n"
        "If you did not request this you can ignore this message.",
    )
    audit(db, "auth.password_reset_requested", actor_id=user.id, target_type="user", target_id=user.id)


def reset_password(db: Session, token: str, new_password: str) -> User:
    problems = validate_password_strength(new_password)
    if problems:
        raise ValidationFailed("Password is too weak", details={"password": problems})
    user = _consume_token(db, token, "reset_password")
    user.password_hash = hash_password(new_password)
    revoke_all_sessions(db, user.id)
    audit(db, "auth.password_reset", actor_id=user.id, target_type="user", target_id=user.id)
    return user


def change_password(db: Session, user: User, current: str, new: str, keep_session: uuid.UUID) -> None:
    if not verify_password(current, user.password_hash):
        raise ValidationFailed("Current password is incorrect", code="invalid_password")
    problems = validate_password_strength(new)
    if problems:
        raise ValidationFailed("Password is too weak", details={"password": problems})
    user.password_hash = hash_password(new)
    revoke_all_sessions(db, user.id, except_id=keep_session)
    audit(db, "auth.password_changed", actor_id=user.id, target_type="user", target_id=user.id)
