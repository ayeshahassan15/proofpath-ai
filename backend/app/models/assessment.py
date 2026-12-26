from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, Timestamps, UUIDPk
from app.models.career import Skill

CHALLENGE_TYPES = (
    "mcq",
    "short_answer",
    "code",
    "sql",
    "debugging",
    "dataset_analysis",
    "scenario",
    "project",
    "explanation",
    "file",
    "quiz",
)


class ChallengeTemplate(UUIDPk, Timestamps, Base):
    """Curated, human-written challenge blueprints. Used directly and as few-shot material for generation."""

    __tablename__ = "challenge_templates"

    slug: Mapped[str] = mapped_column(String(120), unique=True)
    track_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("career_tracks.id", ondelete="SET NULL"))
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), index=True)
    challenge_type: Mapped[str] = mapped_column(String(30))
    difficulty: Mapped[int] = mapped_column(Integer)  # 1..4 aligned with proficiency levels
    spec: Mapped[dict[str, Any]] = mapped_column()  # full ChallengeSpec incl. hidden parts
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)


class Challenge(UUIDPk, Timestamps, Base):
    """A concrete challenge instance shown to learners. Hidden fields live in `hidden` and are never serialised
    to learner-facing responses."""

    __tablename__ = "challenges"
    __table_args__ = (Index("ix_challenges_skill_difficulty", "skill_id", "difficulty"),)

    template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("challenge_templates.id", ondelete="SET NULL"))
    track_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("career_tracks.id", ondelete="SET NULL"))
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    created_for_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )  # NULL = shared library challenge
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    learning_objective: Mapped[str] = mapped_column(Text)
    challenge_type: Mapped[str] = mapped_column(String(30))
    difficulty: Mapped[int] = mapped_column(Integer)
    instructions: Mapped[str] = mapped_column(Text)
    starter_code: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(20))  # python|sql
    options: Mapped[list[Any]] = mapped_column(default=list)  # MCQ options (visible)
    files: Mapped[list[Any]] = mapped_column(default=list)  # [{name, content, description}]
    deliverables: Mapped[list[Any]] = mapped_column(default=list)
    time_estimate_minutes: Mapped[int] = mapped_column(Integer, default=20)
    hints: Mapped[list[Any]] = mapped_column(default=list)
    reference_concepts: Mapped[list[Any]] = mapped_column(default=list)
    visible_tests: Mapped[list[Any]] = mapped_column(default=list)  # examples shown to learner
    hidden: Mapped[dict[str, Any]] = mapped_column(default=dict)  # reference answer, hidden tests, expected rows
    generated_by: Mapped[str] = mapped_column(String(80), default="template")
    validation: Mapped[dict[str, Any]] = mapped_column(default=dict)

    skill: Mapped[Skill] = relationship(lazy="joined")
    rubric: Mapped[list[ChallengeRubric]] = relationship(
        cascade="all, delete-orphan", order_by="ChallengeRubric.position", lazy="selectin"
    )
    test_cases: Mapped[list[ChallengeTestCase]] = relationship(
        cascade="all, delete-orphan", order_by="ChallengeTestCase.position", lazy="selectin"
    )


class ChallengeRubric(UUIDPk, Base):
    __tablename__ = "challenge_rubrics"

    challenge_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    criterion: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(20), default="ai")  # tests|exact|ai|static


class ChallengeTestCase(UUIDPk, Base):
    __tablename__ = "challenge_test_cases"

    challenge_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=True)
    # Python: {"call": "fn(1,2)", "expected": 3} or {"code": "assert ..."}; SQL: {"expected_rows": [...]}
    spec: Mapped[dict[str, Any]] = mapped_column()
    weight: Mapped[float] = mapped_column(Float, default=1.0)


class AssessmentAttempt(UUIDPk, Timestamps, Base):
    __tablename__ = "assessment_attempts"
    __table_args__ = (Index("ix_attempts_user_skill", "user_id", "skill_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    challenge_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("challenges.id", ondelete="CASCADE"))
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="in_progress")  # in_progress|submitted|evaluated|error
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hints_used: Mapped[int] = mapped_column(Integer, default=0)

    challenge: Mapped[Challenge] = relationship(lazy="joined")
    submissions: Mapped[list[AssessmentSubmission]] = relationship(
        cascade="all, delete-orphan", order_by="AssessmentSubmission.created_at"
    )
    result: Mapped[AssessmentResult | None] = relationship(uselist=False, cascade="all, delete-orphan")


class AssessmentSubmission(UUIDPk, Timestamps, Base):
    __tablename__ = "assessment_submissions"

    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessment_attempts.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    answer_text: Mapped[str | None] = mapped_column(Text)
    code: Mapped[str | None] = mapped_column(Text)
    selected_option: Mapped[str | None] = mapped_column(String(20))
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user_documents.id", ondelete="SET NULL"))
    answer_language: Mapped[str | None] = mapped_column(String(8))


class AssessmentResult(UUIDPk, Timestamps, Base):
    __tablename__ = "assessment_results"

    attempt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assessment_attempts.id", ondelete="CASCADE"), unique=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    score: Mapped[float] = mapped_column(Float)  # 0..1, computed deterministically from criteria
    passed: Mapped[bool] = mapped_column(Boolean)
    outcome: Mapped[str] = mapped_column(String(30))  # mastered|passed|partial|not_yet
    criteria: Mapped[list[Any]] = mapped_column(default=list)  # [{criterion, weight, score, method, notes}]
    test_results: Mapped[list[Any]] = mapped_column(default=list)  # visible-safe summaries only
    execution: Mapped[dict[str, Any]] = mapped_column(default=dict)  # stdout/stderr (trimmed), timings
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    evaluator: Mapped[str] = mapped_column(String(80), default="deterministic")

    feedback: Mapped[AssessmentFeedback | None] = relationship(uselist=False, cascade="all, delete-orphan")


class AssessmentFeedback(UUIDPk, Timestamps, Base):
    __tablename__ = "assessment_feedback"

    result_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessment_results.id", ondelete="CASCADE"), unique=True)
    language: Mapped[str] = mapped_column(String(8), default="en")
    summary: Mapped[str] = mapped_column(Text)
    strengths: Mapped[list[Any]] = mapped_column(default=list)
    mistakes: Mapped[list[Any]] = mapped_column(default=list)  # [{mistake, explanation}]
    weak_areas: Mapped[list[Any]] = mapped_column(default=list)
    expected_outcome: Mapped[str | None] = mapped_column(Text)
    next_steps: Mapped[list[Any]] = mapped_column(default=list)
    language_quality_note: Mapped[str | None] = mapped_column(Text)
    generated_by: Mapped[str] = mapped_column(String(80), default="rules")
