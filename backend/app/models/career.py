from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, Timestamps, UUIDPk


class CareerTrack(UUIDPk, Timestamps, Base):
    __tablename__ = "career_tracks"

    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(40), default="entry")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    occupation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("occupations.id", ondelete="SET NULL"))
    translations: Mapped[dict[str, Any]] = mapped_column(default=dict)  # {lang: {name, summary}}
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    required_skills: Mapped[list[CareerRequiredSkill]] = relationship(
        back_populates="track", cascade="all, delete-orphan", order_by="CareerRequiredSkill.sort_order"
    )


class Occupation(UUIDPk, Timestamps, Base):
    __tablename__ = "occupations"

    title: Mapped[str] = mapped_column(String(200))
    esco_uri: Mapped[str | None] = mapped_column(String(300), unique=True)
    onet_code: Mapped[str | None] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(40), default="curated")  # curated|esco|onet
    labels: Mapped[dict[str, Any]] = mapped_column(default=dict)  # multilingual labels


class SkillCategory(UUIDPk, Base):
    __tablename__ = "skill_categories"

    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))


class Skill(UUIDPk, Timestamps, Base):
    __tablename__ = "skills"

    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("skill_categories.id", ondelete="SET NULL"))
    description: Mapped[str] = mapped_column(Text, default="")
    aliases: Mapped[list[Any]] = mapped_column(default=list)
    related: Mapped[list[Any]] = mapped_column(default=list)  # related skill slugs
    # Proficiency level descriptors: {"1": "...", "2": "...", "3": "...", "4": "..."}
    levels: Mapped[dict[str, Any]] = mapped_column(default=dict)
    evidence_requirements: Mapped[list[Any]] = mapped_column(default=list)
    assessment_criteria: Mapped[list[Any]] = mapped_column(default=list)
    esco_uri: Mapped[str | None] = mapped_column(String(300))
    translations: Mapped[dict[str, Any]] = mapped_column(default=dict)

    category: Mapped[SkillCategory | None] = relationship(lazy="joined")


class SkillPrerequisite(UUIDPk, Base):
    __tablename__ = "skill_prerequisites"
    __table_args__ = (UniqueConstraint("skill_id", "prerequisite_id"),)

    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"), index=True)
    prerequisite_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    strength: Mapped[str] = mapped_column(String(20), default="required")  # required|recommended


class CareerRequiredSkill(UUIDPk, Base):
    __tablename__ = "career_required_skills"
    __table_args__ = (UniqueConstraint("track_id", "skill_id"),)

    track_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("career_tracks.id", ondelete="CASCADE"), index=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    importance: Mapped[float] = mapped_column(Float, default=1.0)  # 0..1, from curated track definition
    target_level: Mapped[int] = mapped_column(Integer, default=2)  # 1..4
    is_core: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    rationale: Mapped[str | None] = mapped_column(Text)

    track: Mapped[CareerTrack] = relationship(back_populates="required_skills")
    skill: Mapped[Skill] = relationship(lazy="joined")


class JobDescription(UUIDPk, Timestamps, Base):
    """Configurable job descriptions used to cross-check track requirements."""

    __tablename__ = "job_descriptions"

    track_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("career_tracks.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(100), default="curated-sample")
    skills: Mapped[list[Any]] = mapped_column(default=list)
