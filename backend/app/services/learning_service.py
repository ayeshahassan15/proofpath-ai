"""Learning paths: generation (planner graph), progress, adaptation and resource access."""

from __future__ import annotations

import uuid
from datetime import UTC

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.agents.graph import learning_plan_graph
from app.agents.planner_agent import adapt
from app.agents.runtime import run_graph
from app.core.exceptions import NotFoundError, ValidationFailed
from app.database.base import utcnow
from app.ml.scoring import compute_readiness, learning_sequence
from app.models import (
    AssessmentAttempt,
    AssessmentResult,
    CareerTrack,
    Challenge,
    LearningMilestone,
    LearningPath,
    LearningProgress,
    LearningResource,
    Skill,
    UserPreferences,
    UserProfile,
    UserSkill,
)
from app.rag.store import resources_for_skill
from app.services import gap_service
from app.services.audit import audit, record_activity


def _prefs(db: Session, user_id: uuid.UUID) -> UserPreferences | None:
    return db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))


def resource_dict(r: LearningResource, progress: LearningProgress | None = None) -> dict:
    return {"id": str(r.id), "title": r.title, "url": r.url, "source": r.source, "type": r.resource_type,
            "language": r.language, "level": r.level, "free": r.is_free, "skills": r.skills, "tracks": r.tracks,
            "description": r.description, "minutes": r.estimated_minutes, "license": r.license,
            "progress": progress.status if progress else None}


def skill_status_map(db: Session, user_id: uuid.UUID) -> dict[str, dict]:
    skills = {s.id: s.slug for s in db.scalars(select(Skill))}
    attempts = dict(db.execute(
        select(AssessmentAttempt.skill_id, func.count(AssessmentResult.id))
        .join(AssessmentResult, AssessmentResult.attempt_id == AssessmentAttempt.id)
        .where(AssessmentAttempt.user_id == user_id).group_by(AssessmentAttempt.skill_id)).all())
    out = {}
    for us in db.scalars(select(UserSkill).where(UserSkill.user_id == user_id)):
        out[skills[us.skill_id]] = {"status": us.status, "best_score": us.best_score,
                                    "attempts": attempts.get(us.skill_id, 0)}
    return out


def generate_path(db: Session, user_id: uuid.UUID, *, track_slug: str | None = None,
                  weekly_hours: int | None = None, language: str | None = None) -> LearningPath:
    track = gap_service.get_track(db, track_slug) if track_slug else gap_service.user_target_track(db, user_id)
    if track is None:
        raise ValidationFailed("Choose a target career track first (onboarding or profile).")
    prefs = _prefs(db, user_id)
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    weekly = weekly_hours or (prefs.weekly_hours if prefs else 5)
    lang = language or (prefs.explanation_language if prefs else "en")
    report = compute_readiness(gap_service.build_inputs(db, user_id, track))
    seq = learning_sequence(report, gap_service.prerequisite_map(db))
    skills = {s.slug: s for s in db.scalars(select(Skill).where(Skill.slug.in_(seq)))} if seq else {}
    gaps = [s for s in report.as_dict()["skills"] if s["slug"] in skills]
    resources = {slug: resources_for_skill(db, slug, s.name, language=lang, k=4, user_id=user_id,
                                           level=next((g["target_level"] for g in gaps if g["slug"] == slug), None))
                 for slug, s in skills.items()}
    challenges: dict[str, list[dict]] = {}
    for c in db.scalars(select(Challenge).where(Challenge.created_for_user_id.is_(None),
                                                Challenge.skill_id.in_([s.id for s in skills.values()]))
                        .order_by(Challenge.difficulty)):
        slug = next(k for k, v in skills.items() if v.id == c.skill_id)
        challenges.setdefault(slug, []).append({"id": str(c.id), "title": c.title, "difficulty": c.difficulty})
    initial = {
        "track": {"slug": track.slug, "name": track.name}, "gaps": gaps, "sequence": seq,
        "skills": {slug: {"name": s.name, "description": s.description, "criteria": s.assessment_criteria}
                   for slug, s in skills.items()},
        "weekly_hours": weekly, "learning_styles": prefs.learning_styles if prefs else [],
        "objective": profile.career_objective if profile else None, "resources": resources,
        "challenges": challenges, "language": lang,
    }
    db.commit()  # release locks before the workflow opens its own sessions
    wf, values = run_graph(learning_plan_graph(), "learning_plan", user_id, initial,
                           {"track": track.slug, "weekly_hours": weekly, "language": lang}, "plan")
    plan = values["plan"]
    # Archive previous active paths for this track.
    for old in db.scalars(select(LearningPath).where(LearningPath.user_id == user_id, LearningPath.track_id == track.id,
                                                     LearningPath.status == "active",
                                                     LearningPath.deleted_at.is_(None))):
        old.status = "archived"
    version = (db.scalar(select(func.max(LearningPath.version)).where(LearningPath.user_id == user_id,
                                                                     LearningPath.track_id == track.id)) or 0) + 1
    path = LearningPath(user_id=user_id, track_id=track.id, title=plan["title"], objective=plan["objective"],
                        weekly_hours=weekly, generated_by=plan["generated_by"], version=version,
                        rationale={"text": plan["rationale"], "summary": plan["summary"],
                                   "verification": values.get("verification", {}), "workflow_id": str(wf.id),
                                   "language": lang, "adaptations": []})
    for m in plan["milestones"]:
        path.milestones.append(LearningMilestone(
            position=m["position"], title=m["title"], objective=m["objective"], skill_slugs=m["skill_slugs"],
            prerequisites=m["prerequisites"], resource_ids=m["resource_ids"], exercises=m["exercises"],
            checkpoint={**m["checkpoint"], "why": m.get("why")}, estimated_hours=m["estimated_hours"],
            target_week=m["target_week"]))
    db.add(path)
    db.flush()
    adapt_path(db, path)
    audit(db, "learning_path.generated", actor_id=user_id, target_type="learning_path", target_id=str(path.id))
    record_activity(db, user_id, "learning_path_generated", path.id)
    db.commit()
    return path


def get_path(db: Session, user_id: uuid.UUID, path_id: uuid.UUID) -> LearningPath:
    path = db.scalar(select(LearningPath).options(selectinload(LearningPath.milestones))
                     .where(LearningPath.id == path_id, LearningPath.deleted_at.is_(None)))
    if path is None or path.user_id != user_id:
        raise NotFoundError("Learning path not found")
    return path


def active_paths(db: Session, user_id: uuid.UUID) -> list[LearningPath]:
    return list(db.scalars(select(LearningPath).options(selectinload(LearningPath.milestones))
                           .where(LearningPath.user_id == user_id, LearningPath.deleted_at.is_(None))
                           .order_by(LearningPath.created_at.desc())))


def adapt_path(db: Session, path: LearningPath) -> list[dict]:
    if path.status != "active":
        return []
    ms = [{"position": m.position, "status": m.status, "skill_slugs": m.skill_slugs, "prerequisites": m.prerequisites,
           "estimated_hours": m.estimated_hours, "target_week": m.target_week, "adaptation_note": m.adaptation_note}
          for m in path.milestones]
    start = path.created_at if path.created_at.tzinfo else path.created_at.replace(tzinfo=UTC)
    new, changes = adapt(ms, skill_status_map(db, path.user_id), start, utcnow(), path.weekly_hours)
    by_pos = {m["position"]: m for m in new}
    for m in path.milestones:
        n = by_pos[m.position]
        if n["status"] == "done" and m.status != "done":
            m.completed_at = utcnow()
        m.status, m.target_week = n["status"], n["target_week"]
        m.estimated_hours, m.adaptation_note = n["estimated_hours"], n["adaptation_note"]
    if changes:
        from app.services.notification_service import notify

        notify(db, path.user_id, "plan_adapted", "Your learning plan was updated",
               "; ".join(c["reason"] for c in changes)[:1000], f"/app/learning/{path.id}")
        r = dict(path.rationale)
        r["adaptations"] = [*r.get("adaptations", []), *({**c, "at": utcnow().isoformat()} for c in changes)][-50:]
        path.rationale = r
    if path.milestones and all(m.status == "done" for m in path.milestones):
        path.status = "completed"
    return changes


def on_skill_evidence(db: Session, user_id: uuid.UUID, skill_slug: str) -> None:
    """Called after an assessment result so active plans containing the skill adapt immediately."""
    for path in active_paths(db, user_id):
        if path.status == "active" and any(skill_slug in m.skill_slugs for m in path.milestones):
            adapt_path(db, path)


def set_milestone_status(db: Session, user_id: uuid.UUID, milestone_id: uuid.UUID, status: str) -> LearningMilestone:
    m = db.get(LearningMilestone, milestone_id)
    if m is None or m.path.user_id != user_id:
        raise NotFoundError("Milestone not found")
    if status not in ("todo", "in_progress", "done"):
        raise ValidationFailed("Invalid status")
    # Marking done is the learner's own planning choice; it never changes skill verification status.
    m.status = status
    m.completed_at = utcnow() if status == "done" else None
    record_activity(db, user_id, f"milestone_{status}", m.id)
    db.commit()
    return m


def path_dict(db: Session, path: LearningPath) -> dict:
    ids = {uuid.UUID(r) for m in path.milestones for r in m.resource_ids}
    res = {str(r.id): r for r in db.scalars(select(LearningResource).where(LearningResource.id.in_(ids)))} if ids else {}
    prog = {str(p.resource_id): p for p in db.scalars(select(LearningProgress).where(
        LearningProgress.user_id == path.user_id, LearningProgress.resource_id.in_(ids)))} if ids else {}
    track = db.get(CareerTrack, path.track_id) if path.track_id else None
    done = sum(1 for m in path.milestones if m.status == "done")
    return {
        "id": str(path.id), "title": path.title, "objective": path.objective, "status": path.status,
        "weekly_hours": path.weekly_hours, "version": path.version, "generated_by": path.generated_by,
        "track": {"slug": track.slug, "name": track.name} if track else None,
        "rationale": path.rationale, "created_at": path.created_at.isoformat(),
        "progress": {"done": done, "total": len(path.milestones),
                     "percent": round(100 * done / len(path.milestones)) if path.milestones else 0},
        "milestones": [{
            "id": str(m.id), "position": m.position, "title": m.title, "objective": m.objective,
            "skill_slugs": m.skill_slugs, "prerequisites": m.prerequisites, "exercises": m.exercises,
            "checkpoint": m.checkpoint, "estimated_hours": m.estimated_hours, "target_week": m.target_week,
            "status": m.status, "adaptation_note": m.adaptation_note,
            "completed_at": m.completed_at.isoformat() if m.completed_at else None,
            "resources": [resource_dict(res[r], prog.get(r)) for r in m.resource_ids if r in res],
        } for m in path.milestones],
    }


def list_resources(db: Session, user_id: uuid.UUID, *, skill: str | None = None, track: str | None = None,
                   language: str | None = None, q: str | None = None, page: int = 1, page_size: int = 30) -> dict:
    stmt = select(LearningResource).where(LearningResource.is_active.is_(True))
    if language:
        stmt = stmt.where(LearningResource.language == language)
    rows = list(db.scalars(stmt.order_by(LearningResource.level, LearningResource.title)))
    if skill:
        rows = [r for r in rows if skill in r.skills]
    if track:
        rows = [r for r in rows if track in r.tracks]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r.title.lower() or ql in r.description.lower()]
    prog = {p.resource_id: p for p in db.scalars(select(LearningProgress).where(LearningProgress.user_id == user_id))}
    total = len(rows)
    rows = rows[(page - 1) * page_size: page * page_size]
    return {"items": [resource_dict(r, prog.get(r.id)) for r in rows], "total": total, "page": page,
            "page_size": page_size}


def set_resource_progress(db: Session, user_id: uuid.UUID, resource_id: uuid.UUID, status: str,
                          rating: int | None = None) -> LearningProgress:
    if db.get(LearningResource, resource_id) is None:
        raise NotFoundError("Resource not found")
    if status not in ("started", "completed"):
        raise ValidationFailed("Invalid status")
    p = db.scalar(select(LearningProgress).where(LearningProgress.user_id == user_id,
                                                 LearningProgress.resource_id == resource_id))
    if p is None:
        p = LearningProgress(user_id=user_id, resource_id=resource_id)
        db.add(p)
    p.status = status
    p.completed_at = utcnow() if status == "completed" else None
    if rating is not None:
        p.rating = max(1, min(5, rating))
    record_activity(db, user_id, f"resource_{status}", resource_id)
    db.commit()
    return p
