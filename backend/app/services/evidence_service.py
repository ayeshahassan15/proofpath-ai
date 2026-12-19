"""Skill Evidence Engine: stores evidence and derives each skill's status deterministically.

Status is never set directly by an LLM or by a client request; it is recomputed from stored evidence.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationFailed
from app.database.base import utcnow
from app.ml.scoring import DEFAULT_CONFIG
from app.models import Skill, SkillEvidence, SkillStatus, UserSkill
from app.services.audit import record_activity

# Strength of each evidence type. Supporting evidence can at most reach `evidence_submitted`.
SOURCE_STRENGTH = {
    "manual": "claim",
    "resume": "claim",
    "certificate": "supporting",
    "document": "supporting",
    "github_repo": "supporting",
    "portfolio_project": "supporting",
    "external": "supporting",
    "assessment": "demonstration",
    "project_milestone": "demonstration",
    "review": "review",
}
USER_SUBMITTABLE = {"manual", "certificate", "document", "portfolio_project", "external"}


def get_or_create_user_skill(db: Session, user_id: uuid.UUID, skill_id: uuid.UUID) -> UserSkill:
    us = db.scalar(select(UserSkill).where(UserSkill.user_id == user_id, UserSkill.skill_id == skill_id))
    if us is None:
        us = UserSkill(user_id=user_id, skill_id=skill_id, status=SkillStatus.not_assessed)
        db.add(us)
        db.flush()
    return us


def skill_by_slug(db: Session, slug: str) -> Skill:
    s = db.scalar(select(Skill).where(Skill.slug == slug))
    if s is None:
        raise NotFoundError(f"Unknown skill '{slug}'")
    return s


def set_self_reported(db: Session, user_id: uuid.UUID, skill_id: uuid.UUID, level: int | None,
                      reported: bool = True) -> UserSkill:
    us = get_or_create_user_skill(db, user_id, skill_id)
    us.self_reported = reported
    us.self_reported_level = level if reported else None
    recompute_status(db, us)
    return us


def add_evidence(
    db: Session, user_id: uuid.UUID, skill_id: uuid.UUID, *, source_type: str, title: str,
    description: str | None = None, url: str | None = None, source_id: str | None = None,
    score: float | None = None, details: dict[str, Any] | None = None, reviewed_by: uuid.UUID | None = None,
) -> SkillEvidence:
    if source_type not in SOURCE_STRENGTH:
        raise ValidationFailed(f"Unsupported evidence source '{source_type}'")
    us = get_or_create_user_skill(db, user_id, skill_id)
    ev = SkillEvidence(
        user_id=user_id, user_skill_id=us.id, source_type=source_type, source_id=source_id, title=title[:255],
        description=description, url=url, strength=SOURCE_STRENGTH[source_type], score=score,
        details=details or {}, reviewed_by=reviewed_by,
    )
    db.add(ev)
    db.flush()
    db.refresh(us)
    recompute_status(db, us)
    record_activity(db, user_id, "evidence_added", ev.id, source_type=source_type)
    return ev


def recompute_status(db: Session, us: UserSkill) -> UserSkill:
    cfg = DEFAULT_CONFIG
    evidence = [e for e in db.scalars(
        select(SkillEvidence).where(SkillEvidence.user_skill_id == us.id, SkillEvidence.deleted_at.is_(None))
    )]
    # Written answers scored only by the keyword heuristic (no AI provider) are too weak to count as a
    # demonstration; they are treated as supporting evidence instead.
    weak = [e for e in evidence if e.strength == "demonstration" and (e.details or {}).get("evaluator")
            == "keyword-heuristic"]
    demos = [e for e in evidence if e.strength == "demonstration" and e.score is not None and e not in weak]
    reviews = [e for e in evidence if e.strength == "review"]
    supporting = [e for e in evidence if e.strength == "supporting"] + weak
    claims = [e for e in evidence if e.strength == "claim"]

    best = max((e.score for e in demos), default=None)
    mastered = [e for e in demos if e.score >= cfg.mastery_pass_score]
    partial = [e for e in demos if e.score >= cfg.partial_pass_score]

    def level_of(e: SkillEvidence) -> int:
        return int((e.details or {}).get("difficulty", 1))

    reason: str
    if reviews and (mastered or partial or supporting):
        status, method = SkillStatus.independently_reviewed, "human_review"
        reason = f"Reviewed by a platform reviewer ({len(reviews)} review(s))."
    elif mastered:
        status, method = SkillStatus.demonstrated, "assessment"
        reason = f"Passed {len(mastered)} practical assessment(s) at ≥{int(cfg.mastery_pass_score * 100)}%."
    elif partial:
        status, method = SkillStatus.partially_demonstrated, "assessment"
        reason = f"Best assessment score {best:.0%}; below the {int(cfg.mastery_pass_score * 100)}% mastery threshold."
    elif supporting:
        status, method = SkillStatus.evidence_submitted, "evidence"
        reason = f"{len(supporting)} supporting item(s) submitted (not yet demonstrated in an assessment)."
    elif us.self_reported or claims:
        status, method = SkillStatus.self_reported, "self_report"
        reason = "Listed by you or found in your resume; not yet supported by evidence."
    else:
        status, method = SkillStatus.not_assessed, None
        reason = "No evidence yet."

    us.status = status
    us.verification_method = method
    us.best_score = best
    us.demonstrated_level = max((level_of(e) for e in (mastered or partial)), default=None)
    verified = [e.created_at for e in (reviews + demos)]
    us.last_verified_at = max(verified) if verified else (max((e.created_at for e in supporting), default=None))
    # Deterministic confidence: grows with independent, strong evidence; capped at 1.
    conf = 0.0
    conf += min(len(claims) + (1 if us.self_reported else 0), 1) * 0.05
    conf += min(len(supporting), 3) * 0.1
    conf += min(len(partial), 2) * 0.15
    conf += min(len(mastered), 2) * 0.2
    conf += min(len(reviews), 1) * 0.2
    us.confidence = round(min(conf, 1.0), 2)
    us.status_reason = reason
    us.updated_at = utcnow()
    db.flush()
    return us


def delete_evidence(db: Session, user_id: uuid.UUID, evidence_id: uuid.UUID) -> None:
    ev = db.get(SkillEvidence, evidence_id)
    if ev is None or ev.user_id != user_id or ev.deleted_at is not None:
        raise NotFoundError("Evidence not found")
    if ev.source_type not in USER_SUBMITTABLE:
        raise ValidationFailed("Assessment and review evidence cannot be deleted individually")
    ev.deleted_at = utcnow()
    db.flush()
    us = db.get(UserSkill, ev.user_skill_id)
    if us:
        recompute_status(db, us)
