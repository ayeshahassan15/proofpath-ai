from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user_optional, get_session_user, require_non_demo
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.rate_limit import client_ip, limit_by_ip
from app.core.security import hash_identifier, new_token
from app.database.session import get_db
from app.models import User, UserSession
from app.schemas.auth import (
    AuthResponse,
    ChangePasswordRequest,
    EmailRequest,
    EmailVerificationStatus,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionOut,
    UserOut,
    VerifyEmailRequest,
)
from app.schemas.common import Message
from app.services import auth_service, email_verification

router = APIRouter(prefix="/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    prefs = user.preferences
    return UserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        email_verified=user.email_verified_at is not None,
        email_verification_required=email_verification.is_required(user),
        roles=user.role_names,
        is_demo=user.is_demo,
        onboarding_completed=user.onboarding_completed_at is not None,
        ui_language=prefs.ui_language if prefs else "en",
        explanation_language=prefs.explanation_language if prefs else "en",
        created_at=user.created_at,
    )


def _set_auth_cookies(response: Response, token: str) -> str:
    s = get_settings()
    csrf = new_token(24)
    secure = s.is_production
    max_age = s.session_ttl_hours * 3600
    response.set_cookie(
        s.session_cookie_name, token, max_age=max_age, httponly=True, secure=secure, samesite="lax",
        domain=s.cookie_domain, path="/",
    )
    # Readable by JS on purpose: double-submit CSRF token.
    response.set_cookie(
        s.csrf_cookie_name, csrf, max_age=max_age, httponly=False, secure=secure, samesite="lax",
        domain=s.cookie_domain, path="/",
    )
    return csrf


def _clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.session_cookie_name, domain=s.cookie_domain, path="/")
    response.delete_cookie(s.csrf_cookie_name, domain=s.cookie_domain, path="/")


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(body: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    limit_by_ip(request, "auth:register", get_settings().rate_limit_auth)
    user = auth_service.register(db, name=body.name, email=body.email, password=body.password, language=body.language)
    issued = auth_service.create_session(
        db, user, ip_hash=hash_identifier(client_ip(request)), user_agent=request.headers.get("user-agent")
    )
    db.commit()
    db.refresh(user)
    csrf = _set_auth_cookies(response, issued.token)
    return AuthResponse(user=user_out(user), csrf_token=csrf)


@router.post("/login", response_model=AuthResponse)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    limit_by_ip(request, "auth:login", get_settings().rate_limit_auth)
    user = auth_service.authenticate(db, body.email, body.password)
    issued = auth_service.create_session(
        db, user, ip_hash=hash_identifier(client_ip(request)), user_agent=request.headers.get("user-agent")
    )
    db.commit()
    csrf = _set_auth_cookies(response, issued.token)
    return AuthResponse(user=user_out(user), csrf_token=csrf)


@router.post("/demo", response_model=AuthResponse)
def demo_login(request: Request, response: Response, db: Session = Depends(get_db)):
    """One-click sign-in to the labelled demo account. Only when DEMO_MODE=true and the demo was seeded."""
    from app.services.demo_service import get_demo_user

    if not get_settings().demo_mode:
        raise NotFoundError("Demo mode is not enabled on this server")
    limit_by_ip(request, "auth:demo", get_settings().rate_limit_auth)
    user = get_demo_user(db)
    if user is None:
        raise NotFoundError("The demo account has not been created (run: python -m app.cli seed-demo)")
    issued = auth_service.create_session(
        db, user, ip_hash=hash_identifier(client_ip(request)), user_agent=request.headers.get("user-agent")
    )
    db.commit()
    csrf = _set_auth_cookies(response, issued.token)
    return AuthResponse(user=user_out(user), csrf_token=csrf)


@router.post("/logout", response_model=Message)
def logout(response: Response, current: CurrentUser = Depends(get_session_user), db: Session = Depends(get_db)):
    auth_service.revoke_session(db, current.session.id, current.user.id)
    db.commit()
    _clear_auth_cookies(response)
    return Message(message="Logged out")


@router.get("/me", response_model=UserOut)
def me(current: CurrentUser = Depends(get_session_user)):
    return user_out(current.user)


@router.get("/session")
def session_status(current: CurrentUser | None = Depends(get_current_user_optional)):
    """Non-failing session probe used by the frontend on first load."""
    return {"authenticated": current is not None, "user": user_out(current.user) if current else None}


@router.get("/email-verification", response_model=EmailVerificationStatus)
def email_verification_status(current: CurrentUser = Depends(get_session_user), db: Session = Depends(get_db)):
    st = email_verification.status(db, current.user)
    return EmailVerificationStatus(
        required=st.required, code_sent=st.code_sent, resend_in_seconds=st.resend_in_seconds
    )


@router.post("/verify-email", response_model=Message)
def verify_email(
    body: VerifyEmailRequest, request: Request, current: CurrentUser = Depends(get_session_user), db: Session = Depends(get_db)
):
    limit_by_ip(request, "auth:verify", get_settings().rate_limit_auth)
    email_verification.confirm_code(db, current.user, body.code)
    db.commit()
    return Message(message="Email verified")


@router.post("/resend-verification", response_model=Message)
def resend_verification(request: Request, current: CurrentUser = Depends(get_session_user), db: Session = Depends(get_db)):
    limit_by_ip(request, "auth:resend", get_settings().rate_limit_auth)
    if current.user.email_verified_at is not None:
        return Message(message="Email already verified")
    if not get_settings().email_configured:
        return Message(message="Email delivery is not configured on this server")
    email_verification.send_code(db, current.user)
    db.commit()
    return Message(message="Verification code sent")


@router.post("/forgot-password", response_model=Message)
def forgot_password(body: EmailRequest, request: Request, db: Session = Depends(get_db)):
    limit_by_ip(request, "auth:forgot", 5)
    auth_service.request_password_reset(db, body.email)
    db.commit()
    return Message(message="If an account exists for this email, a reset link has been sent.")


@router.post("/reset-password", response_model=Message)
def reset_password(body: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    limit_by_ip(request, "auth:reset", get_settings().rate_limit_auth)
    auth_service.reset_password(db, body.token, body.password)
    db.commit()
    return Message(message="Password updated. Please log in.")


@router.post("/change-password", response_model=Message)
def change_password(
    body: ChangePasswordRequest, current: CurrentUser = Depends(require_non_demo), db: Session = Depends(get_db)
):
    auth_service.change_password(db, current.user, body.current_password, body.new_password, current.session.id)
    db.commit()
    return Message(message="Password changed. Other sessions were signed out.")


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(current: CurrentUser = Depends(get_session_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == current.user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.created_at.desc())
    ).all()
    return [
        SessionOut.model_validate(r).model_copy(update={"current": r.id == current.session.id}) for r in rows
    ]


@router.delete("/sessions/{session_id}", response_model=Message)
def revoke_session(session_id: uuid.UUID, current: CurrentUser = Depends(get_session_user), db: Session = Depends(get_db)):
    if not auth_service.revoke_session(db, session_id, current.user.id):
        raise NotFoundError("Session not found")
    db.commit()
    return Message(message="Session revoked")


@router.post("/sessions/revoke-others", response_model=Message)
def revoke_others(current: CurrentUser = Depends(get_session_user), db: Session = Depends(get_db)):
    n = auth_service.revoke_all_sessions(db, current.user.id, except_id=current.session.id)
    db.commit()
    return Message(message=f"Signed out of {n} other session(s)")
