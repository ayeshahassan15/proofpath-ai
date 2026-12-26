"""Admin API (role: admin). Every mutation is audit-logged."""

from __future__ import annotations

import time
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_role
from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError, ValidationFailed
from app.database.base import utcnow
from app.database.session import get_db
from app.evaluation.suites import SUITES, run_suite
from app.llm.base import LLMError
from app.llm.registry import DEFAULT_MODELS, PRICING, TASK_TIERS, Route, get_provider, provider_status
from app.llm.service import CallContext, complete_structured
from app.models import (
    AgentWorkflow,
    AssessmentResult,
    AuditLog,
    CareerTrack,
    ChallengeTemplate,
    LearningResource,
    LLMProviderConfig,
    LLMUsageLog,
    ModelEvaluation,
    PromptVersion,
    Role,
    Skill,
    User,
    UserRole,
)
from app.rag.store import index_resources
from app.services.audit import audit

router = APIRouter(prefix="/admin", tags=["admin"])
Admin = require_role("admin")


@router.get("/overview")
def overview(current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    since = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "users": count(User, User.is_demo.is_(False)), "demo_users": count(User, User.is_demo.is_(True)),
        "assessments": count(AssessmentResult), "workflows": count(AgentWorkflow),
        "failed_workflows": count(AgentWorkflow, AgentWorkflow.status == "failed"),
        "llm_calls_today": count(LLMUsageLog, LLMUsageLog.created_at >= since),
        "llm_cost_total_usd": round(db.scalar(select(func.coalesce(func.sum(LLMUsageLog.cost_usd), 0.0))) or 0.0, 4),
        "providers": provider_status(),
    }


# ---------------------------------------------------------------- users


@router.get("/users")
def users(q: str | None = Query(default=None, max_length=100), page: int = Query(1, ge=1),
          current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    stmt = select(User).order_by(User.created_at.desc())
    if q:
        stmt = stmt.where(User.email.ilike(f"%{q}%") | User.name.ilike(f"%{q}%"))
    rows = list(db.scalars(stmt.offset((page - 1) * 50).limit(50)))
    return {"items": [{"id": str(u.id), "email": u.email, "name": u.name, "is_active": u.is_active,
                       "is_demo": u.is_demo, "roles": [r.name for r in u.roles],
                       "email_verified": u.email_verified_at is not None, "created_at": u.created_at.isoformat(),
                       "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None} for u in rows]}


class UserUpdate(BaseModel):
    is_active: bool | None = None
    roles: list[Literal["learner", "reviewer", "admin"]] | None = None


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserUpdate, current: CurrentUser = Depends(Admin),
                db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if u is None:
        raise NotFoundError("User not found")
    if u.id == current.id and (body.is_active is False or (body.roles is not None and "admin" not in body.roles)):
        raise ValidationFailed("You cannot deactivate yourself or remove your own admin role")
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.roles is not None:
        roles = {r.name: r for r in db.scalars(select(Role))}
        db.query(UserRole).filter(UserRole.user_id == u.id).delete()
        for name in set(body.roles) | {"learner"}:
            db.add(UserRole(user_id=u.id, role_id=roles[name].id))
    audit(db, "admin.user_updated", actor_id=current.id, target_type="user", target_id=str(u.id),
          details=body.model_dump(exclude_none=True))
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- taxonomy & content


@router.get("/tracks")
def tracks(current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    return {"items": [{"id": str(t.id), "slug": t.slug, "name": t.name, "is_active": t.is_active,
                       "skills": len(t.required_skills)} for t in db.scalars(select(CareerTrack))]}


@router.get("/skills")
def skills(current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    return {"items": [{"id": str(s.id), "slug": s.slug, "name": s.name, "description": s.description,
                       "aliases": s.aliases, "assessment_criteria": s.assessment_criteria,
                       "esco_uri": s.esco_uri} for s in db.scalars(select(Skill).order_by(Skill.name))]}


class SkillUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=2000)
    aliases: list[str] | None = Field(default=None, max_length=40)
    assessment_criteria: list[str] | None = Field(default=None, max_length=20)
    esco_uri: HttpUrl | None = None


@router.patch("/skills/{skill_id}")
def update_skill(skill_id: uuid.UUID, body: SkillUpdate, current: CurrentUser = Depends(Admin),
                 db: Session = Depends(get_db)):
    s = db.get(Skill, skill_id)
    if s is None:
        raise NotFoundError("Skill not found")
    data = body.model_dump(exclude_none=True)
    if "esco_uri" in data:
        data["esco_uri"] = str(data["esco_uri"])
    for k, v in data.items():
        setattr(s, k, v)
    audit(db, "admin.skill_updated", actor_id=current.id, target_type="skill", target_id=str(s.id),
          details={"fields": list(data)})
    db.commit()  # the skill matcher cache is keyed by skill content, so alias changes apply immediately
    return {"ok": True}


@router.get("/challenge-templates")
def templates(current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    return {"items": [{"id": str(t.id), "slug": t.slug, "title": t.spec.get("title", t.slug), "challenge_type": t.challenge_type,
                       "difficulty": t.difficulty, "is_active": t.is_active}
                      for t in db.scalars(select(ChallengeTemplate).order_by(ChallengeTemplate.slug))]}


class Toggle(BaseModel):
    is_active: bool


@router.patch("/challenge-templates/{template_id}")
def toggle_template(template_id: uuid.UUID, body: Toggle, current: CurrentUser = Depends(Admin),
                    db: Session = Depends(get_db)):
    t = db.get(ChallengeTemplate, template_id)
    if t is None:
        raise NotFoundError("Template not found")
    t.is_active = body.is_active
    audit(db, "admin.template_toggled", actor_id=current.id, target_type="challenge_template", target_id=str(t.id),
          details={"is_active": body.is_active})
    db.commit()
    return {"ok": True}


@router.get("/resources")
def resources(current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    return {"items": [{"id": str(r.id), "title": r.title, "url": r.url, "source": r.source, "language": r.language,
                       "skills": r.skills, "is_active": r.is_active}
                      for r in db.scalars(select(LearningResource).order_by(LearningResource.title))]}


class ResourceCreate(BaseModel):
    url: HttpUrl
    title: str = Field(min_length=3, max_length=300)
    source: str = Field(min_length=2, max_length=120)
    resource_type: Literal["docs", "course", "tutorial", "video", "article", "book"]
    language: str = Field(default="en", max_length=8)
    level: int = Field(default=1, ge=1, le=4)
    skills: list[str] = Field(min_length=1, max_length=10)
    tracks: list[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=1000)
    license: str | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=10_000)


@router.post("/resources", status_code=201)
def create_resource(body: ResourceCreate, current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    """Resources are human-curated: an admin adds the URL, the AI never does."""
    if not str(body.url).startswith("https://"):
        raise ValidationFailed("Resource URLs must use https")
    known = set(db.scalars(select(Skill.slug)))
    if set(body.skills) - known:
        raise ValidationFailed(f"Unknown skills: {', '.join(sorted(set(body.skills) - known))}")
    if db.scalar(select(LearningResource).where(LearningResource.url == str(body.url))):
        raise ConflictError("A resource with this URL already exists")
    r = LearningResource(**{**body.model_dump(), "url": str(body.url)})
    db.add(r)
    db.flush()
    index_resources(db)
    audit(db, "admin.resource_created", actor_id=current.id, target_type="learning_resource", target_id=str(r.id))
    db.commit()
    return {"id": str(r.id)}


@router.patch("/resources/{resource_id}")
def toggle_resource(resource_id: uuid.UUID, body: Toggle, current: CurrentUser = Depends(Admin),
                    db: Session = Depends(get_db)):
    r = db.get(LearningResource, resource_id)
    if r is None:
        raise NotFoundError("Resource not found")
    r.is_active = body.is_active
    audit(db, "admin.resource_toggled", actor_id=current.id, target_type="learning_resource", target_id=str(r.id),
          details={"is_active": body.is_active})
    db.commit()
    return {"ok": True}


@router.post("/resources/reindex")
def reindex(current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    n = index_resources(db)
    audit(db, "admin.resources_reindexed", actor_id=current.id, details={"count": n})
    db.commit()
    return {"indexed": n}


# ---------------------------------------------------------------- AI providers, usage, workflows


@router.get("/providers")
def providers(current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    status = provider_status()
    rows = {p.name: p for p in db.scalars(select(LLMProviderConfig))}
    out = []
    for name in ("anthropic", "openai", "gemini"):
        p = rows.get(name)
        out.append({"name": name, "status": status[name], "models": DEFAULT_MODELS[name],
                    "pricing": {m: PRICING.get(m) for m in set(DEFAULT_MODELS[name].values())},
                    "last_test_at": p.last_test_at.isoformat() if p and p.last_test_at else None,
                    "last_test_ok": p.last_test_ok if p else None,
                    "last_test_message": p.last_test_message if p else None})
    return {"items": out, "task_tiers": TASK_TIERS, "mock": status["mock"]}


class ProviderTestOut(BaseModel):
    ok: bool
    reply: str


@router.post("/providers/{name}/test")
def test_provider(name: Literal["anthropic", "openai", "gemini"], current: CurrentUser = Depends(Admin),
                  db: Session = Depends(get_db)):
    if not get_provider(name).configured():
        raise ServiceUnavailableError(f"{name} has no API key configured on this server", code="provider_not_configured")
    model = DEFAULT_MODELS[name]["economy"]
    t0 = time.perf_counter()
    row = db.scalar(select(LLMProviderConfig).where(LLMProviderConfig.name == name))
    try:
        res = complete_structured(db, CallContext(task="provider_test", user_id=current.id, prompt_version="test"),
                                  ProviderTestOut, system="Reply with ok=true and reply='pong'.", user="ping",
                                  max_tokens=500, routes=[Route(name, model)])
        ok, msg = bool(res.value.ok), f"{res.value.reply[:50]} ({int((time.perf_counter() - t0) * 1000)} ms)"
    except LLMError as exc:
        ok, msg = False, f"{type(exc).__name__}: {str(exc)[:200]}"
    if row:
        row.last_test_at, row.last_test_ok, row.last_test_message = utcnow(), ok, msg
    audit(db, "admin.provider_tested", actor_id=current.id, target_type="llm_provider", target_id=name,
          details={"ok": ok})
    db.commit()
    return {"provider": name, "model": model, "ok": ok, "message": msg}


@router.get("/usage")
def usage(days: int = Query(30, ge=1, le=365), current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    from datetime import timedelta

    since = utcnow() - timedelta(days=days)
    rows = db.execute(
        select(LLMUsageLog.provider, LLMUsageLog.model, LLMUsageLog.task, func.count(LLMUsageLog.id),
               func.sum(LLMUsageLog.tokens_in), func.sum(LLMUsageLog.tokens_out), func.sum(LLMUsageLog.cost_usd),
               func.avg(LLMUsageLog.latency_ms))
        .where(LLMUsageLog.created_at >= since)
        .group_by(LLMUsageLog.provider, LLMUsageLog.model, LLMUsageLog.task)).all()
    failures = dict(((p, m, t), n) for p, m, t, n in db.execute(
        select(LLMUsageLog.provider, LLMUsageLog.model, LLMUsageLog.task, func.count(LLMUsageLog.id))
        .where(LLMUsageLog.created_at >= since, LLMUsageLog.success.is_(False))
        .group_by(LLMUsageLog.provider, LLMUsageLog.model, LLMUsageLog.task)).all())
    return {"days": days, "items": [
        {"provider": p, "model": m, "task": t, "calls": n, "tokens_in": int(ti or 0), "tokens_out": int(to or 0),
         "cost_usd": round(float(c or 0), 5), "avg_latency_ms": int(lat or 0), "failures": failures.get((p, m, t), 0)}
        for p, m, t, n, ti, to, c, lat in rows]}


@router.get("/workflows")
def workflows(status: str | None = None, kind: str | None = None, page: int = Query(1, ge=1),
              current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    stmt = select(AgentWorkflow).order_by(AgentWorkflow.created_at.desc())
    if status:
        stmt = stmt.where(AgentWorkflow.status == status)
    if kind:
        stmt = stmt.where(AgentWorkflow.kind == kind)
    rows = db.scalars(stmt.offset((page - 1) * 50).limit(50))
    return {"items": [{"id": str(w.id), "kind": w.kind, "status": w.status, "error": w.error, "steps": w.steps,
                       "tokens_in": w.tokens_in, "tokens_out": w.tokens_out, "cost_usd": w.cost_usd,
                       "retries": w.retries, "input_summary": w.input_summary, "created_at": w.created_at.isoformat(),
                       "finished_at": w.finished_at.isoformat() if w.finished_at else None} for w in rows]}


@router.get("/audit-logs")
def audit_logs(action: str | None = None, page: int = Query(1, ge=1), current: CurrentUser = Depends(Admin),
               db: Session = Depends(get_db)):
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action))
    rows = db.scalars(stmt.offset((page - 1) * 100).limit(100))
    return {"items": [{"id": str(a.id), "at": a.created_at.isoformat(), "actor": str(a.actor_user_id)
                       if a.actor_user_id else None, "action": a.action, "target_type": a.target_type,
                       "target_id": a.target_id, "details": a.details} for a in rows]}


# ---------------------------------------------------------------- prompt registry & model comparison


@router.get("/prompt-versions")
def prompt_versions(current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    from app.agents import (
        challenge_agent,
        evaluator_agent,
        interview_agent,
        planner_agent,
        profile_agent,
        project_agent,
        strategist_agent,
    )

    in_code = {"profile": profile_agent.PROMPT_VERSION, "challenge": challenge_agent.PROMPT_VERSION,
               "evaluator_rubric": evaluator_agent.PROMPT_VERSION_RUBRIC,
               "evaluator_feedback": evaluator_agent.PROMPT_VERSION_FEEDBACK,
               "planner": planner_agent.PROMPT_VERSION, "portfolio_design": project_agent.PROMPT_VERSION_DESIGN,
               "portfolio_eval": project_agent.PROMPT_VERSION_EVAL, "strategist": strategist_agent.PROMPT_VERSION,
               "gap_explainer": strategist_agent.PROMPT_VERSION_GAP,
               "interview_questions": interview_agent.PROMPT_VERSION_QUESTIONS,
               "interview_feedback": interview_agent.PROMPT_VERSION_FEEDBACK}
    notes = [{"id": str(p.id), "key": p.key, "version": p.version, "is_active": p.is_active, "notes": p.notes,
              "created_at": p.created_at.isoformat()} for p in db.scalars(select(PromptVersion)
                                                                          .order_by(PromptVersion.key,
                                                                                    PromptVersion.version))]
    return {"active_in_code": in_code, "registry": notes,
            "note": "Agents use the prompt versions defined in code; every LLM call logs its prompt version."}


class PromptNote(BaseModel):
    key: str = Field(min_length=2, max_length=80)
    template: str = Field(min_length=10, max_length=20_000)
    notes: str | None = Field(default=None, max_length=2000)


@router.post("/prompt-versions", status_code=201)
def add_prompt_version(body: PromptNote, current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    version = (db.scalar(select(func.max(PromptVersion.version)).where(PromptVersion.key == body.key)) or 0) + 1
    p = PromptVersion(key=body.key, version=version, template=body.template, notes=body.notes, is_active=False)
    db.add(p)
    audit(db, "admin.prompt_version_added", actor_id=current.id, target_type="prompt_version",
          details={"key": body.key, "version": version})
    db.commit()
    return {"id": str(p.id), "version": version}


class EvalRequest(BaseModel):
    suite: str
    providers: list[Literal["baseline", "anthropic", "openai", "gemini"]] = Field(min_length=1, max_length=4)


@router.post("/model-evaluations", status_code=201)
def run_evaluation(body: EvalRequest, current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    if body.suite not in SUITES:
        raise ValidationFailed(f"Unknown suite. Available: {', '.join(SUITES)}")
    providers = [None if p == "baseline" else p for p in body.providers]
    skipped = [p for p in providers if p is not None and not get_provider(p).configured()]
    rows = run_suite(db, body.suite, providers, triggered_by=current.id)
    audit(db, "admin.model_evaluation_run", actor_id=current.id, details={"suite": body.suite,
                                                                          "providers": body.providers})
    db.commit()
    return {"results": [{"id": str(r.id), "provider": r.provider, "model": r.model, "metrics": r.metrics}
                        for r in rows],
            "skipped_not_configured": skipped}


@router.get("/model-evaluations")
def evaluations(suite: str | None = None, current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    stmt = select(ModelEvaluation).order_by(ModelEvaluation.created_at.desc()).limit(100)
    if suite:
        stmt = stmt.where(ModelEvaluation.suite == suite)
    return {"items": [{"id": str(r.id), "suite": r.suite, "provider": r.provider, "model": r.model,
                       "metrics": r.metrics, "created_at": r.created_at.isoformat()} for r in db.scalars(stmt)]}


@router.get("/model-evaluations/{evaluation_id}")
def evaluation_detail(evaluation_id: uuid.UUID, current: CurrentUser = Depends(Admin), db: Session = Depends(get_db)):
    r = db.get(ModelEvaluation, evaluation_id)
    if r is None:
        raise NotFoundError("Evaluation not found")
    return {"id": str(r.id), "suite": r.suite, "provider": r.provider, "model": r.model, "metrics": r.metrics,
            "cases": r.cases, "created_at": r.created_at.isoformat()}
