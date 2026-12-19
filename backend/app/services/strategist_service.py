from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import strategist_agent
from app.agents.graph import strategist_graph
from app.agents.runtime import run_graph
from app.core.exceptions import AIProviderNotConfigured
from app.llm.base import LLMError
from app.llm.service import CallContext, complete_structured
from app.models import (
    AssessmentAttempt,
    AssessmentResult,
    Challenge,
    LearningPath,
    Skill,
    UserPreferences,
    UserSkill,
)
from app.rag.store import search
from app.services import gap_service
from app.services.audit import record_activity


def _language(db: Session, user_id: uuid.UUID, override: str | None) -> str:
    if override:
        return override
    p = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    return p.explanation_language if p else "en"


def gather(db: Session, user_id: uuid.UUID) -> dict:
    track = gap_service.user_target_track(db, user_id)
    gap = gap_service.analyze(db, user_id, track) if track else None
    slugs = {s.id: s.slug for s in db.scalars(select(Skill))}
    skills = {slugs[us.skill_id]: us.status for us in db.scalars(select(UserSkill).where(UserSkill.user_id == user_id))}
    assessments = [{"title": c.title, "score": r.score} for r, c in db.execute(
        select(AssessmentResult, Challenge).join(AssessmentAttempt, AssessmentAttempt.id == AssessmentResult.attempt_id)
        .join(Challenge, Challenge.id == AssessmentAttempt.challenge_id).where(AssessmentResult.user_id == user_id)
        .order_by(AssessmentResult.created_at.desc()).limit(8)).all()]
    path = db.scalar(select(LearningPath).where(LearningPath.user_id == user_id, LearningPath.status == "active",
                                                LearningPath.deleted_at.is_(None)).order_by(LearningPath.created_at.desc()))
    plan = {"title": path.title, "done": sum(1 for m in path.milestones if m.status == "done"),
            "total": len(path.milestones)} if path else None
    return {"gap": gap, "skills": skills, "assessments": assessments, "plan": plan}


def ask(db: Session, user_id: uuid.UUID, question: str, language: str | None = None) -> dict:
    lang = _language(db, user_id, language)
    ctx = gather(db, user_id)
    gap = ctx["gap"]
    focus = [p["slug"] for p in gap["priorities"]] if gap else []
    resources = []
    for h in search(db, question, user_id=user_id, k=5, doc_type="resource", skills=focus or None):
        if h.meta.get("resource_id"):
            resources.append({"id": h.meta["resource_id"], "title": h.title, "url": h.url})
    challenges = []
    if focus:
        ids = [s.id for s in db.scalars(select(Skill).where(Skill.slug.in_(focus)))]
        challenges = [{"id": str(c.id), "title": c.title} for c in db.scalars(
            select(Challenge).where(Challenge.skill_id.in_(ids), Challenge.created_for_user_id.is_(None))
            .order_by(Challenge.difficulty).limit(8))]
    context_text = strategist_agent.build_context(gap, ctx["skills"], ctx["assessments"], ctx["plan"], resources,
                                                  challenges)
    db.commit()
    wf, values = run_graph(strategist_graph(), "career_strategist", user_id, {
        "question": question, "context_text": context_text, "gap": gap, "plan": ctx["plan"], "skills": ctx["skills"],
        "valid_refs": [r["id"] for r in resources] + [c["id"] for c in challenges], "language": lang,
    }, {"question_chars": len(question), "language": lang}, "answer")
    answer = values["answer"]
    links = {r["id"]: r for r in resources} | {c["id"]: c for c in challenges}
    for a in answer.get("actions", []):
        ref = links.get(a.get("ref_id") or "")
        if ref:
            a["ref"] = ref
    record_activity(db, user_id, "strategist_question", wf.id)
    db.commit()
    return {**answer, "workflow_id": str(wf.id), "verification": values.get("verification", {}),
            "readiness": gap["readiness"]["overall"] if gap else None}


def explain_gap(db: Session, user_id: uuid.UUID, language: str | None = None) -> dict:
    lang = _language(db, user_id, language)
    track = gap_service.user_target_track(db, user_id)
    if track is None:
        return {"summary": "Choose a target role first.", "priorities": [], "encouragement": "", "generated_by": "rules"}
    gap = gap_service.analyze(db, user_id, track)
    try:
        result = complete_structured(
            db, CallContext(task="learning_explanation", user_id=user_id,
                            prompt_version=strategist_agent.PROMPT_VERSION_GAP, language=lang),
            strategist_agent.GapExplanation, system=strategist_agent.GAP_SYSTEM,
            user=strategist_agent.gap_prompt(gap, lang))
    except (AIProviderNotConfigured, LLMError):
        return {**strategist_agent.rule_gap_explanation(gap), "readiness": gap["readiness"]["overall"]}
    out, issues = strategist_agent.verify_gap(result.value, gap)
    db.commit()
    return {**out, "generated_by": result.generated_by, "is_mock": result.is_mock, "verification_issues": issues,
            "readiness": gap["readiness"]["overall"]}
