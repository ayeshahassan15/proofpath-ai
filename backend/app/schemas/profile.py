from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, HttpUrl, StringConstraints, field_validator

from app.core.config import SUPPORTED_LANGUAGES
from app.schemas.common import ORMModel

ExperienceLevel = Literal["none", "beginner", "intermediate", "advanced"]
Difficulty = Literal["easy", "medium", "hard", "adaptive"]


def _lang(v: str) -> str:
    if v not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Unsupported language. Choose one of {', '.join(SUPPORTED_LANGUAGES)}")
    return v


class SkillClaim(BaseModel):
    slug: str
    level: int | None = Field(default=None, ge=1, le=4)


def _required_text(max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


class OnboardingRequest(BaseModel):
    """The setup form. `existing_skills` may be empty: a new learner can have no skills yet."""

    name: _required_text(120)
    preferred_language: str = "en"
    explanation_language: str | None = None
    country: _required_text(80)
    education_level: _required_text(80)
    experience_level: ExperienceLevel = "beginner"
    current_occupation: _required_text(120)
    career_objective: _required_text(2000)
    target_track: str  # slug
    existing_skills: list[SkillClaim] = []
    learning_styles: list[Literal["reading", "video", "hands_on", "projects"]] = Field(min_length=1)
    weekly_hours: int = Field(default=5, ge=1, le=60)
    assessment_difficulty: Difficulty = "adaptive"

    _v1 = field_validator("preferred_language")(_lang)

    @field_validator("explanation_language")
    @classmethod
    def _v2(cls, v: str | None) -> str | None:
        return _lang(v) if v else v


class ProfileOut(ORMModel):
    headline: str | None
    country: str | None
    education_level: str | None
    experience_level: str | None
    current_occupation: str | None
    career_objective: str | None
    target_track_id: uuid.UUID | None
    target_track_slug: str | None = None
    bio: str | None
    links: dict


class ProfileUpdate(BaseModel):
    headline: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, max_length=80)
    education_level: str | None = Field(default=None, max_length=80)
    experience_level: ExperienceLevel | None = None
    current_occupation: str | None = Field(default=None, max_length=120)
    career_objective: str | None = Field(default=None, max_length=2000)
    target_track: str | None = None
    bio: str | None = Field(default=None, max_length=4000)
    links: dict[str, HttpUrl] | None = None


class PreferencesOut(ORMModel):
    ui_language: str
    explanation_language: str
    assessment_difficulty: str
    weekly_hours: int
    learning_styles: list
    theme: str
    email_notifications: bool


class PreferencesUpdate(BaseModel):
    ui_language: str | None = None
    explanation_language: str | None = None
    assessment_difficulty: Difficulty | None = None
    weekly_hours: int | None = Field(default=None, ge=1, le=60)
    learning_styles: list[Literal["reading", "video", "hands_on", "projects"]] | None = None
    theme: Literal["light", "dark", "system"] | None = None
    email_notifications: bool | None = None

    @field_validator("ui_language", "explanation_language")
    @classmethod
    def _v(cls, v: str | None) -> str | None:
        return _lang(v) if v else v


ItemKind = Literal["experience", "education", "project", "certificate"]


class ProfileItemIn(BaseModel):
    kind: ItemKind
    title: str = Field(min_length=1, max_length=200)
    organization: str | None = Field(default=None, max_length=200)
    start_date: str | None = Field(default=None, max_length=20)
    end_date: str | None = Field(default=None, max_length=20)
    description: str | None = Field(default=None, max_length=5000)
    url: HttpUrl | None = None
    skills: list[str] = []


class ProfileItemOut(ORMModel):
    id: uuid.UUID
    kind: str
    title: str
    organization: str | None
    start_date: str | None
    end_date: str | None
    description: str | None
    url: str | None
    skills: list
    source: str
    source_document_id: uuid.UUID | None
    source_excerpt: str | None
    created_at: datetime
