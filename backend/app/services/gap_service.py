"""Career gap analysis built on the deterministic scoring module."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.ml.scoring import ReadinessReport, SkillInput, compute_readiness, learning_sequence
from app.models import CareerRequiredSkill, CareerTrack, Skill, SkillEvidence, SkillPrerequisite, UserProfile, UserSkill


def get_track(db: Session, slug_or_id: str) -> CareerTrack:
    q = select(CareerTrack).options(selectinload(CareerTrack.required_skills))
    try:
        track = db.scalar(q.where(CareerTrack.id == uuid.UUID(slug_or_id)))
    except ValueError:
        track = db.scalar(q.where(CareerTrack.slug == slug_or_id))
    if track is None:
        raise NotFoundError("Career track not found")
    return track


def prerequisite_map(db: Session) -> dict[str, list[str]]:
    skills = {s.id: s.slug for s in db.scalars(select(Skill))}
    out: dict[str, list[str]] = {}
    for p in db.scalars(select(SkillPrerequisite)):
        out.setdefault(skills[p.skill_id], []).append(skills[p.prerequisite_id])
    return out


def user_target_track(db: Session, user_id: uuid.UUID) -> CareerTrack | None:
    prof = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    if prof and prof.target_track_id:
        return get_track(db, str(prof.target_track_id))
    return None


def build_inputs(db: Session, user_id: uuid.UUID, track: CareerTrack) -> list[SkillInput]:
    prereqs = prerequisite_map(db)
    user_skills = {us.skill_id: us for us in db.scalars(select(UserSkill).where(UserSkill.user_id == user_id))}
    counts = dict(db.execute(
        select(SkillEvidence.user_skill_id, func.count()).where(
            SkillEvidence.user_id == user_id, SkillEvidence.deleted_at.is_(None)
        ).group_by(SkillEvidence.user_skill_id)
    ).all())
    track_slugs = {r.skill.slug for r in track.required_skills}
    inputs = []
    for req in track.required_skills:
        us = user_skills.get(req.skill_id)
        inputs.append(SkillInput(
            skill_id=str(req.skill_id), slug=req.skill.slug, name=req.skill.name, importance=req.importance,
            target_level=req.target_level, is_core=req.is_core,
            status=us.status if us else "not_assessed", best_score=us.best_score if us else None,
            demonstrated_level=us.demonstrated_level if us else None,
            last_verified_at=us.last_verified_at if us else None,
            prerequisites=[p for p in prereqs.get(req.skill.slug, []) if p in track_slugs],
            evidence_count=counts.get(us.id, 0) if us else 0,
        ))
    return inputs


def analyze(db: Session, user_id: uuid.UUID, track: CareerTrack) -> dict:
    report: ReadinessReport = compute_readiness(build_inputs(db, user_id, track))
    seq = learning_sequence(report, prerequisite_map(db))
    strengths = [s for s in report.skills if s.gap_severity == "none"]
    missing = [s for s in report.skills if s.status in ("not_assessed", "self_reported")]
    weak_prereqs = sorted({p for s in report.skills for p in s.weak_prerequisites})
    priorities = sorted(
        (s for s in report.skills if s.gap_severity != "none"),
        key=lambda s: ({"critical": 0, "high": 1, "medium": 2, "low": 3}[s.gap_severity], -s.importance),
    )[:5]
    return {
        "track": {"id": str(track.id), "slug": track.slug, "name": track.name},
        "readiness": report.as_dict(),
        "strengths": [s.slug for s in strengths],
        "missing_skills": [s.slug for s in missing],
        "weak_prerequisites": weak_prereqs,
        "priorities": [{"slug": s.slug, "name": s.name, "severity": s.gap_severity, "next_action": s.next_action}
                       for s in priorities],
        "learning_sequence": seq,
        "disclaimer": "This readiness overview is a transparent platform calculation based on the evidence you have "
                      "added. It is not an employer's hiring decision or an accredited certification.",
    }
