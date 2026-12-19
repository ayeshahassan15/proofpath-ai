from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, SoftDelete, Timestamps, UUIDPk


class LearningResource(UUIDPk, Timestamps, Base):
    """Curated learning resources. URLs are curated by humans; the AI never invents them."""

    __tablename__ = "learning_resources"

    url: Mapped[str] = mapped_column(String(500), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(120))  # e.g. "Python documentation"
    resource_type: Mapped[str] = mapped_column(String(30))  # docs|course|tutorial|video|article|book
    language: Mapped[str] = mapped_column(String(8), default="en")
    level: Mapped[int] = mapped_column(Integer, default=1)  # 1..4
    is_free: Mapped[bool] = mapped_column(Boolean, default=True)
    skills: Mapped[list[Any]] = mapped_column(default=list)  # skill slugs
    tracks: Mapped[list[Any]] = mapped_column(default=list)
    description: Mapped[str] = mapped_column(Text, default="")
    license: Mapped[str | None] = mapped_column(String(120))
    trust: Mapped[float] = mapped_column(Float, default=1.0)  # official docs 1.0, community 0.7
    estimated_minutes: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class LearningPath(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "learning_paths"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    track_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("career_tracks.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))
    objective: Mapped[str] = mapped_column(Text)
    weekly_hours: Mapped[int] = mapped_column(Integer, default=5)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|completed|archived
    rationale: Mapped[dict[str, Any]] = mapped_column(default=dict)
    generated_by: Mapped[str] = mapped_column(String(80), default="planner-rules")
    version: Mapped[int] = mapped_column(Integer, default=1)

    milestones: Mapped[list[LearningMilestone]] = relationship(
        back_populates="path", cascade="all, delete-orphan", order_by="LearningMilestone.position"
    )


class LearningMilestone(UUIDPk, Timestamps, Base):
    __tablename__ = "learning_milestones"

    path_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learning_paths.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    objective: Mapped[str] = mapped_column(Text)
    skill_slugs: Mapped[list[Any]] = mapped_column(default=list)
    prerequisites: Mapped[list[Any]] = mapped_column(default=list)
    resource_ids: Mapped[list[Any]] = mapped_column(default=list)
    exercises: Mapped[list[Any]] = mapped_column(default=list)  # [{title, challenge_template_slug}]
    checkpoint: Mapped[dict[str, Any]] = mapped_column(default=dict)  # assessment checkpoint description
    estimated_hours: Mapped[float] = mapped_column(Float, default=2.0)
    target_week: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="todo")  # todo|in_progress|done
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    adaptation_note: Mapped[str | None] = mapped_column(Text)

    path: Mapped[LearningPath] = relationship(back_populates="milestones")


class LearningProgress(UUIDPk, Timestamps, Base):
    __tablename__ = "learning_progress"
    __table_args__ = (UniqueConstraint("user_id", "resource_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resource_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learning_resources.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="started")  # started|completed
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rating: Mapped[int | None] = mapped_column(Integer)


class Recommendation(UUIDPk, Timestamps, Base):
    __tablename__ = "recommendations"
    __table_args__ = (Index("ix_recommendations_user_active", "user_id", "dismissed_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))  # challenge|resource|project|skill|milestone
    target_id: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(255))
    reason: Mapped[str] = mapped_column(Text)
    priority: Mapped[float] = mapped_column(Float, default=0.5)
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
