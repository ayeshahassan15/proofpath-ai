from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.rate_limit import hit
from app.database.session import get_db
from app.models import AssessmentAttempt, AssessmentResult, UserPreferences
from app.services import assessment_service, evidence_service

router = APIRouter(tags=["assessments"])


def _language(db: Session, user_id: uuid.UUID) -> str:
    p = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    return p.explanation_language if p else "en"


@router.get("/challenges")
def list_challenges(track: str | None = None, skill: str | None = None, type: str | None = None,
                    difficulty: int | None = Query(default=None, ge=1, le=4), q: str | None = None,
                    page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
                    current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return assessment_service.list_challenges(db, current.id, track=track, skill=skill, challenge_type=type,
                                              difficulty=difficulty, q=q, page=page, page_size=page_size)


@router.get("/challenges/{challenge_id}")
def get_challenge(challenge_id: uuid.UUID, current: CurrentUser = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    return assessment_service.learner_view(assessment_service.get_challenge_for_user(db, current.id, challenge_id))


class GenerateRequest(BaseModel):
    skill_slug: str
    difficulty: int | None = Field(default=None, ge=1, le=4)
    challenge_type: Literal["mcq", "short_answer", "code", "sql", "debugging", "dataset_analysis", "scenario",
                            "explanation"] | None = None


@router.post("/challenges/generate", status_code=201)
def generate(body: GenerateRequest, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    hit(f"ai:{current.id}", get_settings().rate_limit_ai)
    ch, info = assessment_service.generate_challenge(db, current.id, body.skill_slug, difficulty=body.difficulty,
                                                     challenge_type=body.challenge_type,
                                                     language=_language(db, current.id))
    return {"challenge": assessment_service.learner_view(ch), **info}


@router.get("/skills/{slug}/next-difficulty")
def next_difficulty(slug: str, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return assessment_service.recommend_difficulty(db, current.id, evidence_service.skill_by_slug(db, slug))


@router.post("/challenges/{challenge_id}/attempts", status_code=201)
def start_attempt(challenge_id: uuid.UUID, current: CurrentUser = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    att = assessment_service.start_attempt(db, current.id, challenge_id)
    db.commit()
    return {"attempt_id": str(att.id), "status": att.status, "started_at": att.started_at.isoformat()}


class SubmitRequest(BaseModel):
    answer_text: str | None = Field(default=None, max_length=20_000)
    code: str | None = Field(default=None, max_length=50_000)
    selected_option: str | None = Field(default=None, max_length=20)
    answers: dict[str, str] | None = Field(default=None, max_length=50)  # quiz: question id -> option id
    document_id: uuid.UUID | None = None
    answer_language: str | None = Field(default=None, max_length=8)


@router.post("/attempts/{attempt_id}/submit")
def submit(attempt_id: uuid.UUID, body: SubmitRequest, current: CurrentUser = Depends(get_current_user),
           db: Session = Depends(get_db)):
    hit(f"submit:{current.id}", get_settings().rate_limit_ai)
    assessment_service.submit(db, current.id, attempt_id, body.model_dump(), _language(db, current.id))
    att = db.get(AssessmentAttempt, attempt_id)
    return assessment_service.result_view(db, att)


@router.post("/attempts/{attempt_id}/hint")
def use_hint(attempt_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    att = db.get(AssessmentAttempt, attempt_id)
    if att is None or att.user_id != current.id:
        raise NotFoundError("Attempt not found")
    hints = att.challenge.hints
    if att.hints_used < len(hints):
        att.hints_used += 1
        db.commit()
    return {"hints": hints[: att.hints_used], "remaining": len(hints) - att.hints_used}


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    att = db.get(AssessmentAttempt, attempt_id)
    if att is None or att.user_id != current.id:
        raise NotFoundError("Attempt not found")
    return assessment_service.result_view(db, att)


@router.get("/assessments/history")
def history(skill: str | None = None, page: int = Query(default=1, ge=1),
            page_size: int = Query(default=20, ge=1, le=100),
            current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    q = (select(AssessmentAttempt, AssessmentResult).join(AssessmentResult)
         .where(AssessmentAttempt.user_id == current.id))
    if skill:
        q = q.where(AssessmentAttempt.skill_id == evidence_service.skill_by_slug(db, skill).id)
    rows = db.execute(q.order_by(AssessmentAttempt.created_at.desc())).all()
    total = len(rows)
    rows = rows[(page - 1) * page_size: page * page_size]
    return {"items": [{"attempt_id": str(a.id), "challenge_id": str(a.challenge_id), "title": a.challenge.title,
                       "skill": a.challenge.skill.slug, "skill_name": a.challenge.skill.name,
                       "type": a.challenge.challenge_type, "difficulty": a.challenge.difficulty, "score": r.score,
                       "outcome": r.outcome, "evaluator": r.evaluator, "date": r.created_at.isoformat()}
                      for a, r in rows], "total": total, "page": page, "page_size": page_size}
