from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.core.exceptions import NotFoundError
from app.database.session import get_db
from app.models import AssessmentAttempt, AssessmentResult, SkillEvidence, UserSkill
from app.services import evidence_service, gap_service

router = APIRouter(tags=["skills"])


def user_skill_dict(us: UserSkill, evidence: list[SkillEvidence] | None = None) -> dict:
    d = {
        "id": str(us.id), "skill": {"id": str(us.skill.id), "slug": us.skill.slug, "name": us.skill.name,
                                    "category": us.skill.category.name if us.skill.category else None},
        "status": us.status, "self_reported": us.self_reported, "self_reported_level": us.self_reported_level,
        "demonstrated_level": us.demonstrated_level, "best_score": us.best_score, "confidence": us.confidence,
        "verification_method": us.verification_method,
        "last_verified_at": us.last_verified_at.isoformat() if us.last_verified_at else None,
        "status_reason": us.status_reason, "updated_at": us.updated_at.isoformat(),
    }
    if evidence is not None:
        d["evidence"] = [evidence_dict(e) for e in evidence]
    return d


def evidence_dict(e: SkillEvidence) -> dict:
    return {
        "id": str(e.id), "source_type": e.source_type, "source_id": e.source_id, "title": e.title,
        "description": e.description, "url": e.url, "strength": e.strength, "score": e.score,
        "details": e.details, "created_at": e.created_at.isoformat(),
    }


@router.get("/me/skills")
def my_skills(status: str | None = None, current: CurrentUser = Depends(get_current_user),
              db: Session = Depends(get_db)):
    q = select(UserSkill).where(UserSkill.user_id == current.id)
    if status:
        q = q.where(UserSkill.status == status)
    rows = list(db.scalars(q))
    track = gap_service.user_target_track(db, current.id)
    track_skill_ids = {r.skill_id for r in track.required_skills} if track else set()
    items = [user_skill_dict(us) | {"in_target_track": us.skill_id in track_skill_ids} for us in rows]
    items.sort(key=lambda x: (not x["in_target_track"], x["skill"]["name"]))
    return {"items": items, "total": len(items)}


@router.get("/me/skills/{slug}")
def my_skill_detail(slug: str, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    skill = evidence_service.skill_by_slug(db, slug)
    us = evidence_service.get_or_create_user_skill(db, current.id, skill.id)
    evidence = list(db.scalars(select(SkillEvidence).where(
        SkillEvidence.user_skill_id == us.id, SkillEvidence.deleted_at.is_(None)
    ).order_by(SkillEvidence.created_at.desc())))
    attempts = db.execute(
        select(AssessmentAttempt, AssessmentResult).join(AssessmentResult, AssessmentResult.attempt_id == AssessmentAttempt.id)
        .where(AssessmentAttempt.user_id == current.id, AssessmentAttempt.skill_id == skill.id)
        .order_by(AssessmentAttempt.created_at.desc())
    ).all()
    db.commit()
    prereqs = gap_service.prerequisite_map(db).get(slug, [])
    return {
        **user_skill_dict(us, evidence),
        "definition": {"description": skill.description, "levels": skill.levels,
                       "evidence_requirements": skill.evidence_requirements,
                       "assessment_criteria": skill.assessment_criteria, "prerequisites": prereqs},
        "assessment_history": [
            {"attempt_id": str(a.id), "challenge_title": a.challenge.title, "difficulty": a.challenge.difficulty,
             "score": r.score, "outcome": r.outcome, "date": r.created_at.isoformat()}
            for a, r in attempts
        ],
        "status_ladder": ["not_assessed", "self_reported", "evidence_submitted", "partially_demonstrated",
                          "demonstrated", "independently_reviewed"],
    }


class SelfReport(BaseModel):
    reported: bool = True
    level: int | None = Field(default=None, ge=1, le=4)


@router.put("/me/skills/{slug}/self-report")
def self_report(slug: str, body: SelfReport, current: CurrentUser = Depends(get_current_user),
                db: Session = Depends(get_db)):
    skill = evidence_service.skill_by_slug(db, slug)
    us = evidence_service.set_self_reported(db, current.id, skill.id, body.level, body.reported)
    db.commit()
    return user_skill_dict(us)


class EvidenceIn(BaseModel):
    skill_slug: str
    source_type: Literal["manual", "certificate", "document", "portfolio_project", "external"]
    title: str = Field(min_length=2, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    url: HttpUrl | None = None
    document_id: uuid.UUID | None = None


@router.post("/evidence", status_code=201)
def add_evidence(body: EvidenceIn, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    skill = evidence_service.skill_by_slug(db, body.skill_slug)
    if body.document_id:
        from app.models import UserDocument

        doc = db.get(UserDocument, body.document_id)
        if doc is None or doc.user_id != current.id or doc.deleted_at is not None:
            raise NotFoundError("Document not found")
    ev = evidence_service.add_evidence(
        db, current.id, skill.id, source_type=body.source_type, title=body.title, description=body.description,
        url=str(body.url) if body.url else None, source_id=str(body.document_id) if body.document_id else None,
    )
    db.commit()
    return evidence_dict(ev)


@router.delete("/evidence/{evidence_id}", status_code=204)
def delete_evidence(evidence_id: uuid.UUID, current: CurrentUser = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    evidence_service.delete_evidence(db, current.id, evidence_id)
    db.commit()
