"""FastAPI dependencies: database session, current user, CSRF, roles."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import constant_time_equals
from app.database.session import get_db
from app.models import User, UserSession
from app.services import auth_service, email_verification

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class CurrentUser:
    user: User
    session: UserSession

    @property
    def id(self):
        return self.user.id


def _check_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    settings = get_settings()
    cookie = request.cookies.get(settings.csrf_cookie_name)
    header = request.headers.get("x-csrf-token")
    if not cookie or not header or not constant_time_equals(cookie, header):
        raise ForbiddenError("Missing or invalid CSRF token", code="csrf_failed")


def get_current_user_optional(request: Request, db: Session = Depends(get_db)) -> CurrentUser | None:
    token = request.cookies.get(get_settings().session_cookie_name)
    if not token:
        return None
    resolved = auth_service.resolve_session(db, token)
    if resolved is None:
        return None
    user, session = resolved
    return CurrentUser(user=user, session=session)


def get_session_user(
    request: Request, current: CurrentUser | None = Depends(get_current_user_optional)
) -> CurrentUser:
    """Signed in, email possibly not confirmed yet. Only for the account endpoints needed to get there."""
    if current is None:
        raise UnauthorizedError("Authentication required")
    _check_csrf(request)
    return current


def get_current_user(current: CurrentUser = Depends(get_session_user)) -> CurrentUser:
    """The default for every endpoint: signed in, and email confirmed when the server can send email."""
    if email_verification.is_required(current.user):
        raise ForbiddenError("Please confirm your email address first", code="email_not_verified")
    return current


def require_role(*roles: str) -> Callable[..., CurrentUser]:
    def _dep(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not set(roles) & set(current.user.role_names):
            raise ForbiddenError("You do not have permission to perform this action")
        return current

    return _dep


def require_non_demo(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Demo accounts are read-mostly: block account-level and external-integration actions."""
    if current.user.is_demo:
        raise ForbiddenError("This action is not available in the demo account", code="demo_restricted")
    return current
