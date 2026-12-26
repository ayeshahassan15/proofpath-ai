"""Proof that a new user can open their inbox: a one-time code sent by email.

Active only when email sending is configured (see Settings.email_configured). The user never gives us their email
password; entering the code is the proof. Limits are kept in the database, not in the in-memory rate limiter, so they
hold when the API runs as several instances.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import dns.resolver
from disposable_email_domains import blocklist
from email_validator import EmailNotValidError, EmailUndeliverableError, validate_email
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import RateLimitedError, ServiceUnavailableError, ValidationFailed
from app.core.logging import get_logger
from app.core.security import constant_time_equals, hash_token
from app.database.base import utcnow
from app.models import AuthToken, User
from app.services.audit import audit
from app.services.email import send_email

logger = get_logger(__name__)

PURPOSE = "verify_email"
CODE_LENGTH = 6
CODE_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
RESEND_AFTER = timedelta(seconds=60)
MAX_CODES_PER_HOUR = 5


@dataclass
class VerificationStatus:
    required: bool
    code_sent: bool
    resend_in_seconds: int


def is_required(user: User) -> bool:
    return get_settings().email_configured and user.email_verified_at is None and not user.is_demo


def reject_disposable(email: str) -> None:
    """Refuse known throwaway inbox services. New ones appear all the time, so update the package now and then."""
    labels = email.rsplit("@", 1)[-1].lower().split(".")
    # These services also hand out subdomains, so check every parent domain too.
    if any(".".join(labels[i:]) in blocklist for i in range(len(labels) - 1)):
        raise ValidationFailed(
            "Temporary email addresses are not accepted. Please use the email you normally use.", code="email_disposable"
        )


def _dns_works() -> bool:
    """Look up a domain that certainly has mail servers, to tell a bad address from a broken DNS resolver."""
    try:
        return bool(dns.resolver.resolve("gmail.com", "MX", lifetime=3))
    except Exception:
        return False


def check_domain_accepts_email(email: str) -> None:
    """Reject addresses whose domain does not exist or does not accept mail. DNS trouble on our side never blocks."""
    try:
        validate_email(email, check_deliverability=True, timeout=3)
    except EmailUndeliverableError as exc:
        about_domain = exc.__cause__ is None or isinstance(exc.__cause__, (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer))
        if not about_domain or not _dns_works():
            logger.warning("Email domain check could not be completed")
            return
        raise ValidationFailed(
            "This email address cannot receive mail. Check the part after the @ sign.", code="email_undeliverable"
        ) from exc
    except EmailNotValidError as exc:
        raise ValidationFailed("Enter a valid email address", code="email_undeliverable") from exc
    except Exception:
        logger.warning("Email domain check could not be completed", exc_info=True)


def _code_hash(row_id: uuid.UUID, code: str) -> str:
    return hash_token(f"{PURPOSE}:{row_id}:{code}")


def _latest(db: Session, user: User) -> AuthToken | None:
    return db.scalar(
        select(AuthToken)
        .where(AuthToken.user_id == user.id, AuthToken.purpose == PURPOSE)
        .order_by(AuthToken.created_at.desc())
        .limit(1)
    )


def _usable(row: AuthToken | None, now: datetime) -> bool:
    return row is not None and row.used_at is None and row.expires_at > now and row.attempts < MAX_ATTEMPTS


def status(db: Session, user: User) -> VerificationStatus:
    now = utcnow()
    row = _latest(db, user)
    wait = (row.created_at + RESEND_AFTER - now).total_seconds() if row else 0
    return VerificationStatus(
        required=is_required(user), code_sent=_usable(row, now), resend_in_seconds=max(0, int(wait + 0.999))
    )


def send_code(db: Session, user: User) -> None:
    """Email a new code and cancel the older ones. Raises when limits are hit or the mail server refuses."""
    db.execute(select(User.id).where(User.id == user.id).with_for_update())  # one send at a time per account
    now = utcnow()
    wait = status(db, user).resend_in_seconds
    if wait > 0:
        raise RateLimitedError(f"Please wait {wait} seconds before asking for a new code.", code="code_cooldown")
    recent = db.scalar(
        select(func.count())
        .select_from(AuthToken)
        .where(AuthToken.user_id == user.id, AuthToken.purpose == PURPOSE, AuthToken.created_at > now - timedelta(hours=1))
    )
    if (recent or 0) >= MAX_CODES_PER_HOUR:
        raise RateLimitedError("Too many codes were sent. Please try again in an hour.", code="code_limit")

    code = f"{secrets.randbelow(10**CODE_LENGTH):0{CODE_LENGTH}d}"
    minutes = int(CODE_TTL.total_seconds() // 60)
    sent = send_email(
        user.email,
        f"{code} is your ProofPath AI code",
        f"Hello {user.name},\n\nYour ProofPath AI verification code is:\n\n{code}\n\n"
        f"Enter it on the page where you signed up. It works for {minutes} minutes.\n\n"
        "Never share this code. We will never ask for your email password.\n"
        "If you did not create an account you can ignore this message.",
    )
    if not sent:
        raise ServiceUnavailableError(
            "We could not send an email to this address. Check the address or try again.", code="email_not_sent"
        )
    db.execute(
        update(AuthToken)
        .where(AuthToken.user_id == user.id, AuthToken.purpose == PURPOSE, AuthToken.used_at.is_(None))
        .values(used_at=now)
    )
    row_id = uuid.uuid4()
    db.add(
        AuthToken(
            id=row_id, user_id=user.id, purpose=PURPOSE, token_hash=_code_hash(row_id, code), expires_at=utcnow() + CODE_TTL
        )
    )
    db.flush()


def send_code_if_needed(db: Session, user: User) -> None:
    """Used at sign-up and log-in, which must succeed even when the email cannot be sent (the user can resend)."""
    if not is_required(user) or status(db, user).code_sent:
        return
    try:
        send_code(db, user)
    except (RateLimitedError, ServiceUnavailableError) as exc:
        logger.warning("Verification code not sent: %s", exc.code)


def confirm_code(db: Session, user: User, code: str) -> None:
    if user.email_verified_at is not None:
        return
    row = _latest(db, user)
    counted = None
    if row is not None:
        # Count the guess in one statement so parallel requests cannot get extra tries.
        counted = db.scalar(
            update(AuthToken)
            .where(
                AuthToken.id == row.id,
                AuthToken.used_at.is_(None),
                AuthToken.expires_at > utcnow(),
                AuthToken.attempts < MAX_ATTEMPTS,
            )
            .values(attempts=AuthToken.attempts + 1)
            .returning(AuthToken.attempts)
        )
        db.commit()  # keep the count even though a wrong code raises below
    if row is None or counted is None:
        raise ValidationFailed("This code is no longer valid. Ask for a new one.", code="code_expired")
    if not constant_time_equals(row.token_hash, _code_hash(row.id, code)):
        left = MAX_ATTEMPTS - counted
        if left <= 0:
            raise ValidationFailed("Too many wrong codes. Ask for a new one.", code="code_expired")
        raise ValidationFailed(f"That code is not correct. Tries left: {left}.", code="code_incorrect")
    row.used_at = utcnow()
    mark_verified(db, user)


def mark_verified(db: Session, user: User) -> None:
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
        audit(db, "auth.email_verified", actor_id=user.id, target_type="user", target_id=user.id)
