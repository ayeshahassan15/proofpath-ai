"""Practice job interviews: AI-written questions for the learner's target role, then AI feedback on the answers.

Answers are saved before the AI is asked for feedback, so a failed AI call never loses what the learner wrote; they
can ask for the feedback again.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents import interview_agent as agent
from app.agents.profile_agent import mask_pii
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    RateLimitedError,
    ServiceUnavailableError,
    ValidationFailed,
)
from app.database.base import utcnow
from app.llm.base import LLMError
from app.llm.registry import routes_for
from app.llm.service import CallContext, complete_structured, ensure_ai_available
from app.models import ActivityEvent, InterviewSession
from app.services import gap_service
from app.services.audit import record_activity

# Every interview costs the owner AI credit, so each learner has a daily limit.
DAILY_LIMIT = 5


def available() -> bool:
    return bool(routes_for("interview_questions"))


def _busy() -> ServiceUnavailableError:
    return ServiceUnavailableError("The AI interviewer is busy right now. Please try again in a minute.",
                                   code="ai_unavailable")


def view(s: InterviewSession) -> dict:
    return {
        "id": str(s.id), "status": s.status, "track": s.track.name if s.track else None, "language": s.language,
        "questions": s.questions, "answers": s.answers, "score": s.score, "feedback": s.feedback or None,
        "generated_by": s.generated_by, "is_mock": s.generated_by.startswith("mock"),
        "created_at": s.created_at.isoformat(),
        "completed_at": s.completed_at.isoformat() if s.completed_at else None,
    }


def overview(db: Session, user_id: uuid.UUID) -> dict:
    rows = db.scalars(select(InterviewSession).where(InterviewSession.user_id == user_id)
                      .order_by(InterviewSession.created_at.desc()).limit(20))
    track = gap_service.user_target_track(db, user_id)
    return {"available": available(), "track": track.name if track else None, "daily_limit": DAILY_LIMIT,
            "items": [{"id": str(s.id), "status": s.status, "track": s.track.name if s.track else None,
                       "score": s.score, "created_at": s.created_at.isoformat()} for s in rows]}


def get(db: Session, user_id: uuid.UUID, interview_id: uuid.UUID, *, lock: bool = False) -> InterviewSession:
    stmt = select(InterviewSession).where(InterviewSession.id == interview_id, InterviewSession.user_id == user_id)
    if lock:
        stmt = stmt.with_for_update(of=InterviewSession).execution_options(populate_existing=True)
    s = db.scalar(stmt)
    if s is None:
        raise NotFoundError("Interview not found")
    return s


def start(db: Session, user_id: uuid.UUID, language: str) -> InterviewSession:
    ensure_ai_available("interview_questions")
    track = gap_service.user_target_track(db, user_id)
    if track is None:
        raise ValidationFailed("Choose a target job in your profile first.", code="no_target_track")
    # Counted from the activity log, so deleting an interview does not reset the limit.
    recent = db.scalar(select(func.count()).select_from(ActivityEvent).where(
        ActivityEvent.user_id == user_id, ActivityEvent.kind == "interview_started",
        ActivityEvent.created_at > utcnow() - timedelta(days=1))) or 0
    if recent >= DAILY_LIMIT:
        raise RateLimitedError(f"You can start {DAILY_LIMIT} practice interviews a day. Please come back tomorrow.",
                               code="interview_limit")
    gaps = {p["slug"] for p in gap_service.analyze(db, user_id, track)["priorities"]}
    skills = [{"slug": r.skill.slug, "name": r.skill.name, "gap": r.skill.slug in gaps} for r in track.required_skills]
    last = db.scalar(select(InterviewSession).where(InterviewSession.user_id == user_id)
                     .order_by(InterviewSession.created_at.desc()).limit(1))
    previous = [q["question"] for q in last.questions] if last else []
    try:
        result = complete_structured(
            db, CallContext(task="interview_questions", user_id=user_id,
                            prompt_version=agent.PROMPT_VERSION_QUESTIONS, language=language),
            agent.InterviewPlan, system=agent.questions_system(language),
            user=agent.questions_prompt(track.name, skills, previous))
    except LLMError as exc:
        db.commit()  # keep the usage log of the failed call
        raise _busy() from exc
    names = {k["slug"]: k["name"] for k in skills}
    questions = [q for q in result.value.questions if q.question.strip()][:agent.QUESTION_COUNT]
    if not questions:
        db.commit()
        raise _busy()
    s = InterviewSession(
        user_id=user_id, track_id=track.id, language=language, generated_by=result.generated_by, answers=[],
        questions=[{"question": q.question.strip(),
                    "kind": q.kind if q.kind in ("technical", "scenario", "behavioural") else "technical",
                    "skill": names.get(q.skill)} for q in questions],
        hidden={"looks_for": [q.looks_for for q in questions]},
    )
    db.add(s)
    db.flush()
    record_activity(db, user_id, "interview_started", s.id)
    db.commit()
    return s


def answer(db: Session, user_id: uuid.UUID, interview_id: uuid.UUID, number: int, text: str) -> InterviewSession:
    """Save the answer to question `number` (from 1). Answers are given in order and cannot be changed."""
    s = get(db, user_id, interview_id, lock=True)
    if s.status != "in_progress" or number != len(s.answers) + 1:
        raise ConflictError("This question was already answered.", code="already_answered")
    s.answers = [*s.answers, text.strip()]
    if len(s.answers) == len(s.questions):
        s.status = "answered"
    db.commit()
    return s


def review(db: Session, user_id: uuid.UUID, interview_id: uuid.UUID) -> InterviewSession:
    s = get(db, user_id, interview_id)
    if s.status == "completed":
        return s
    if s.status != "answered":
        raise ConflictError("Answer every question first.", code="interview_not_finished")
    ensure_ai_available("interview_feedback")
    looks_for, language = s.hidden["looks_for"], s.language
    prompt = agent.review_prompt(s.track.name if s.track else "", s.questions, looks_for,
                                 [mask_pii(a) for a in s.answers])
    count = len(s.questions)
    db.commit()  # do not hold a database transaction open while the model works
    try:
        result = complete_structured(
            db, CallContext(task="interview_feedback", user_id=user_id,
                            prompt_version=agent.PROMPT_VERSION_FEEDBACK, language=language),
            agent.InterviewReview, system=agent.review_system(language), user=prompt)
    except LLMError as exc:
        db.commit()
        raise _busy() from exc
    by_number = {r.number: r for r in result.value.reviews}
    if set(by_number) != set(range(1, count + 1)):  # a missing review must not count as a zero
        db.commit()
        raise _busy()
    s = get(db, user_id, interview_id, lock=True)
    if s.status == "completed":  # a second request finished first; keep its result
        db.commit()
        return s
    reviews = [{**by_number[i].model_dump(), "score": round(max(0.0, min(1.0, by_number[i].score)), 2)}
               for i in range(1, count + 1)]
    s.score = round(sum(r["score"] for r in reviews) / count, 4)
    s.feedback = {"summary": result.value.summary, "reviews": reviews, "next_steps": result.value.next_steps[:3]}
    s.generated_by = result.generated_by
    s.status, s.completed_at = "completed", utcnow()
    record_activity(db, user_id, "interview_completed", s.id, score=s.score)
    db.commit()
    return s


def delete(db: Session, user_id: uuid.UUID, interview_id: uuid.UUID) -> None:
    db.delete(get(db, user_id, interview_id))
    db.commit()
