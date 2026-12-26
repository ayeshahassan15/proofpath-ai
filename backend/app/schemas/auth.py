from __future__ import annotations

import unicodedata
import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.config import SUPPORTED_LANGUAGES
from app.schemas.common import ORMModel


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=10, max_length=256)
    language: str = "en"

    @field_validator("language")
    @classmethod
    def _lang(cls, v: str) -> str:
        return v if v in SUPPORTED_LANGUAGES else "en"

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class EmailRequest(BaseModel):
    email: EmailStr


class VerifyEmailRequest(BaseModel):
    code: str = Field(max_length=40)

    @field_validator("code")
    @classmethod
    def _code(cls, v: str) -> str:
        # Accept pasted spaces and dashes, and digits typed on Arabic, Urdu or Hindi keyboards.
        digits = "".join(str(unicodedata.decimal(c)) for c in v if c.isdecimal())
        if len(digits) != 6 or any(not (c.isdecimal() or c.isspace() or c == "-") for c in v):
            raise ValueError("Enter the 6-digit code from the email")
        return digits


class EmailVerificationStatus(BaseModel):
    required: bool
    code_sent: bool
    resend_in_seconds: int


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=10, max_length=256)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=256)


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    name: str
    email_verified: bool
    email_verification_required: bool = False
    roles: list[str]
    is_demo: bool
    onboarding_completed: bool
    ui_language: str = "en"
    explanation_language: str = "en"
    created_at: datetime


class SessionOut(ORMModel):
    id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime | None
    expires_at: datetime
    user_agent: str | None
    current: bool = False


class AuthResponse(BaseModel):
    user: UserOut
    csrf_token: str
