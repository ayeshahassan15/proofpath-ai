from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, Timestamps, UUIDPk
from app.models.career import CareerTrack


class InterviewSession(UUIDPk, Timestamps, Base):
    """A practice job interview. It is practice only: it never becomes skill evidence."""

    __tablename__ = "interview_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    track_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("career_tracks.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="in_progress")  # in_progress|answered|completed
    language: Mapped[str] = mapped_column(String(8), default="en")
    questions: Mapped[list[Any]] = mapped_column(default=list)  # [{question, kind, skill}]
    hidden: Mapped[dict[str, Any]] = mapped_column(default=dict)  # {"looks_for": [[...], ...]}, never sent to learners
    answers: Mapped[list[Any]] = mapped_column(default=list)  # answer texts, in question order
    score: Mapped[float | None] = mapped_column(Float)  # 0..1, average of the question scores, computed in Python
    feedback: Mapped[dict[str, Any]] = mapped_column(default=dict)
    generated_by: Mapped[str] = mapped_column(String(80), default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    track: Mapped[CareerTrack | None] = relationship(lazy="joined")
