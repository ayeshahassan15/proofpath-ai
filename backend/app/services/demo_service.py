"""Demo account. All demo records are produced by the real application flows (onboarding rules, deterministic
grading, the planner, project templates) — nothing is written as a fake result — and the account is flagged
`is_demo`, which the UI labels everywhere and which blocks account-level and external actions."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, new_token
from app.database.base import utcnow
from app.models import Challenge, User, UserPreferences, UserProfile
from app.services import (
    assessment_service,
    auth_service,
    evidence_service,
    gap_service,
    learning_service,
    project_service,
)

DEMO_EMAIL = "demo@proofpath.local"


def get_demo_user(db: Session) -> User | None:
    return db.scalar(select(User).where(User.email == DEMO_EMAIL, User.is_demo.is_(True)))


def seed_demo(db: Session, *, reset: bool = False) -> User:
    user = get_demo_user(db)
    if user and not reset:
        return user
    if user:
        db.delete(user)
        db.flush()
    user = User(email=DEMO_EMAIL, name="Demo Learner", password_hash=hash_password(new_token(32)), is_demo=True,
                email_verified_at=utcnow(), onboarding_completed_at=utcnow())
    db.add(user)
    db.flush()
    auth_service.grant_role(db, user, "learner")
    track = gap_service.get_track(db, "data-analyst")
    db.add(UserProfile(user_id=user.id, headline="Demo profile — aspiring data analyst", country=None,
                       experience_level="beginner", career_objective="Become a junior data analyst (demo data).",
                       target_track_id=track.id))
    db.add(UserPreferences(user_id=user.id, weekly_hours=6, learning_styles=["hands_on", "reading"]))
    for slug, level in (("excel", 2), ("sql", 1), ("python", 1), ("data-visualization", 1)):
        evidence_service.set_self_reported(db, user.id, evidence_service.skill_by_slug(db, slug).id, level)
    db.commit()

    # Real deterministic grading of multiple-choice challenges (one answered incorrectly on purpose).
    assessment_service.ensure_library(db)
    track_skill_ids = [r.skill_id for r in track.required_skills]
    mcqs = list(db.scalars(select(Challenge)
                           .where(Challenge.challenge_type == "mcq", Challenge.created_for_user_id.is_(None),
                                  Challenge.skill_id.in_(track_skill_ids))
                           .order_by(Challenge.title)))
    picked = mcqs[:3]
    for i, ch in enumerate(picked):
        att = assessment_service.start_attempt(db, user.id, ch.id)
        options = [o["id"] if isinstance(o, dict) else o for o in ch.options]
        correct = ch.hidden.get("correct_option")
        answer = correct if i < len(picked) - 1 or not options else next((o for o in options if o != correct), correct)
        assessment_service.submit(db, user.id, att.id, {"selected_option": answer}, "en")
    learning_service.generate_path(db, user.id, weekly_hours=6, language="en")
    project_service.generate_project(db, user.id, use_ai=False)
    db.commit()
    return user
