from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, SoftDelete, Timestamps, UUIDPk
from app.models.career import Skill


class SkillStatus(enum.StrEnum):
    not_assessed = "not_assessed"
    self_reported = "self_reported"
    evidence_submitted = "evidence_submitted"
    partially_demonstrated = "partially_demonstrated"
    demonstrated = "demonstrated"
    independently_reviewed = "independently_reviewed"


STATUS_RANK = {s: i for i, s in enumerate(SkillStatus)}


class UserSkill(UUIDPk, Timestamps, Base):
    __tablename__ = "user_skills"
    __table_args__ = (UniqueConstraint("user_id", "skill_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    status: Mapped[SkillStatus] = mapped_column(
        Enum(SkillStatus, name="skill_status", native_enum=False, length=30), default=SkillStatus.not_assessed
    )
    self_reported: Mapped[bool] = mapped_column(Boolean, default=False)
    self_reported_level: Mapped[int | None] = mapped_column(Integer)  # 1..4 as claimed by user
    demonstrated_level: Mapped[int | None] = mapped_column(Integer)  # highest level passed in assessments
    best_score: Mapped[float | None] = mapped_column(Float)  # 0..1 best assessment score
    confidence: Mapped[float] = mapped_column(Float, default=0.0)  # deterministic, see evidence_service
    verification_method: Mapped[str | None] = mapped_column(String(40))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_reason: Mapped[str | None] = mapped_column(Text)

    skill: Mapped[Skill] = relationship(lazy="joined")
    evidence: Mapped[list[SkillEvidence]] = relationship(
        back_populates="user_skill", cascade="all, delete-orphan", order_by="SkillEvidence.created_at.desc()"
    )


class SkillEvidence(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "skill_evidence"
    __table_args__ = (Index("ix_skill_evidence_user_skill", "user_id", "user_skill_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    user_skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_skills.id", ondelete="CASCADE"))
    # assessment|github_repo|portfolio_project|certificate|document|manual|external|resume|review
    source_type: Mapped[str] = mapped_column(String(30))
    source_id: Mapped[str | None] = mapped_column(String(64))  # id of the referenced record
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String(500))
    strength: Mapped[str] = mapped_column(String(20), default="claim")  # claim|supporting|demonstration|review
    score: Mapped[float | None] = mapped_column(Float)
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    user_skill: Mapped[UserSkill] = relationship(back_populates="evidence")


class GithubConnection(UUIDPk, Timestamps, Base):
    __tablename__ = "github_connections"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    github_user_id: Mapped[int] = mapped_column(Integer)
    login: Mapped[str] = mapped_column(String(100))
    access_token_encrypted: Mapped[str] = mapped_column(Text)
    scopes: Mapped[str] = mapped_column(String(300), default="")
    allow_private: Mapped[bool] = mapped_column(Boolean, default=False)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GithubRepository(UUIDPk, Timestamps, Base):
    __tablename__ = "github_repositories"
    __table_args__ = (UniqueConstraint("user_id", "github_repo_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    github_repo_id: Mapped[int] = mapped_column(Integer)
    full_name: Mapped[str] = mapped_column(String(200))
    html_url: Mapped[str] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    is_private: Mapped[bool] = mapped_column(Boolean, default=False)
    is_fork: Mapped[bool] = mapped_column(Boolean, default=False)
    selected: Mapped[bool] = mapped_column(Boolean, default=False)
    languages: Mapped[dict[str, Any]] = mapped_column(default=dict)
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    analysis_status: Mapped[str] = mapped_column(String(20), default="not_analyzed")
    analysis: Mapped[dict[str, Any] | None] = mapped_column()
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PortfolioProject(UUIDPk, Timestamps, SoftDelete, Base):
    __tablename__ = "portfolio_projects"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    track_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("career_tracks.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))
    problem_statement: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    target_skills: Mapped[list[Any]] = mapped_column(default=list)  # skill slugs
    dataset_guidance: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|completed|archived
    generated_by: Mapped[str] = mapped_column(String(40), default="template")  # template|<provider>:<model>
    repo_url: Mapped[str | None] = mapped_column(String(500))

    milestones: Mapped[list[ProjectMilestone]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="ProjectMilestone.position"
    )


class ProjectMilestone(UUIDPk, Timestamps, Base):
    __tablename__ = "project_milestones"

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("portfolio_projects.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    instructions: Mapped[str] = mapped_column(Text)
    deliverables: Mapped[list[Any]] = mapped_column(default=list)
    acceptance_criteria: Mapped[list[Any]] = mapped_column(default=list)
    hints: Mapped[list[Any]] = mapped_column(default=list)
    references: Mapped[list[Any]] = mapped_column(default=list)  # learning resource ids/urls
    rubric: Mapped[list[Any]] = mapped_column(default=list)  # [{criterion, weight, description}]
    skills: Mapped[list[Any]] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(String(20), default="todo")  # todo|submitted|accepted|needs_work
    score: Mapped[float | None] = mapped_column(Float)

    project: Mapped[PortfolioProject] = relationship(back_populates="milestones")
    submissions: Mapped[list[ProjectSubmission]] = relationship(
        back_populates="milestone", cascade="all, delete-orphan", order_by="ProjectSubmission.created_at.desc()"
    )


class ProjectSubmission(UUIDPk, Timestamps, Base):
    __tablename__ = "project_submissions"

    milestone_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("project_milestones.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    links: Mapped[list[Any]] = mapped_column(default=list)
    document_ids: Mapped[list[Any]] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(String(20), default="submitted")  # submitted|evaluated|failed
    evaluation: Mapped[dict[str, Any] | None] = mapped_column()
    score: Mapped[float | None] = mapped_column(Float)

    milestone: Mapped[ProjectMilestone] = relationship(back_populates="submissions")
