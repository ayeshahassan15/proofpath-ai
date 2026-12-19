"""Dashboard metrics computed from stored activity and evidence (nothing is estimated or invented)."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import UTC, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.base import utcnow
from app.models import (
    ActivityEvent,
    AssessmentAttempt,
    AssessmentResult,
    Challenge,
    LearningPath,
    PortfolioProject,
    Skill,
    UserSkill,
)
from app.services import gap_service, notification_service

VERIFIED = ("demonstrated", "independently_reviewed")


def _streak(days: set) -> int:
    today = utcnow().date()
    d = today if today in days else today - timedelta(days=1)
    n = 0
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


def dashboard(db: Session, user_id: uuid.UUID) -> dict:
    track = gap_service.user_target_track(db, user_id)
    gap = gap_service.analyze(db, user_id, track) if track else None
    statuses = Counter(us.status for us in db.scalars(select(UserSkill).where(UserSkill.user_id == user_id)))
    results = db.execute(
        select(AssessmentResult, Challenge, AssessmentAttempt)
        .join(AssessmentAttempt, AssessmentAttempt.id == AssessmentResult.attempt_id)
        .join(Challenge, Challenge.id == AssessmentAttempt.challenge_id)
        .where(AssessmentResult.user_id == user_id).order_by(AssessmentResult.created_at)).all()
    events = list(db.scalars(select(ActivityEvent).where(ActivityEvent.user_id == user_id)
                             .order_by(ActivityEvent.created_at.desc()).limit(500)))
    # Compare calendar days in UTC: the database may return timestamps in its session time zone.
    def day(e):
        return (e.created_at.astimezone(UTC) if e.created_at.tzinfo else e.created_at).date()

    days = {day(e) for e in events}
    now = utcnow()
    weekly = []
    for w in range(7, -1, -1):
        start = (now - timedelta(days=now.weekday() + 7 * w)).date()
        end = start + timedelta(days=7)
        weekly.append({"week_start": start.isoformat(),
                       "events": sum(1 for e in events if start <= day(e) < end)})
    path = db.scalar(select(LearningPath).where(LearningPath.user_id == user_id, LearningPath.status == "active",
                                                LearningPath.deleted_at.is_(None))
                     .order_by(LearningPath.created_at.desc()))
    next_milestone = next((m for m in path.milestones if m.status != "done"), None) if path else None
    projects = list(db.scalars(select(PortfolioProject).where(PortfolioProject.user_id == user_id,
                                                              PortfolioProject.deleted_at.is_(None))))

    actions = []
    if not track:
        actions.append({"kind": "onboarding", "title": "Choose your target role", "link": "/app/onboarding"})
    if next_milestone:
        actions.append({"kind": "milestone", "title": f"Continue: {next_milestone.title}",
                        "link": f"/app/learning/{path.id}", "ref_id": str(next_milestone.id)})
    elif track and not path:
        actions.append({"kind": "plan", "title": "Generate your learning plan", "link": "/app/learning"})
    if gap:
        for p in gap["priorities"][:3]:
            actions.append({"kind": "skill", "title": f"{p['name']}: {p['next_action']}", "skill": p["slug"],
                            "link": f"/app/skills/{p['slug']}"})
    if not projects and track:
        actions.append({"kind": "project", "title": "Start a portfolio project", "link": "/app/projects"})

    skills = {s.id: s.slug for s in db.scalars(select(Skill))}
    return {
        "target_role": gap["track"] if gap else None,
        "readiness": {"overall": gap["readiness"]["overall"], "met": gap["readiness"]["met_count"],
                      "total": gap["readiness"]["total"], "core_coverage": gap["readiness"]["core_coverage"]}
        if gap else None,
        "disclaimer": gap["disclaimer"] if gap else None,
        "skills_by_status": dict(statuses),
        "verified_skills": sum(statuses[s] for s in VERIFIED),
        "assessments": {
            "completed": len(results),
            "passed": sum(1 for r, _, _ in results if r.passed),
            "average_score": round(sum(r.score for r, _, _ in results) / len(results), 3) if results else None,
            "history": [{"date": a.created_at.date().isoformat(), "score": r.score, "title": c.title,
                         "skill": skills.get(c.skill_id), "difficulty": c.difficulty} for r, c, a in results[-30:]],
        },
        "learning": {"path_id": str(path.id), "title": path.title,
                     "done": sum(1 for m in path.milestones if m.status == "done"), "total": len(path.milestones)}
        if path else None,
        "projects": {"active": sum(1 for p in projects if p.status == "active"),
                     "completed": sum(1 for p in projects if p.status == "completed")},
        "streak_days": _streak(days),
        "weekly_activity": weekly,
        "recent_activity": [{"kind": e.kind, "at": e.created_at.isoformat(), "ref_id": e.ref_id, "meta": e.meta}
                            for e in events[:10]],
        "next_actions": actions[:6],
        "strengths": gap["strengths"][:8] if gap else [],
        "priorities": gap["priorities"] if gap else [],
        "notifications_unread": notification_service.list_for(db, user_id, unread_only=True, limit=1)["unread"],
    }
