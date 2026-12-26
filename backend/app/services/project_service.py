"""Portfolio projects: design (graph), milestones, submissions, evaluation and human review."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agents import project_agent
from app.agents.graph import project_design_graph
from app.agents.runtime import run_graph
from app.core.exceptions import AIProviderNotConfigured, ForbiddenError, NotFoundError, ValidationFailed
from app.database.base import utcnow
from app.llm.base import LLMError
from app.llm.service import CallContext, complete_structured
from app.ml.scoring import compute_readiness, learning_sequence
from app.models import (
    GithubRepository,
    LearningResource,
    PortfolioProject,
    ProjectMilestone,
    ProjectSubmission,
    Skill,
    UserDocument,
    UserPreferences,
)
from app.seed.projects import PROJECT_TEMPLATES
from app.services import evidence_service, gap_service
from app.services.audit import audit, record_activity

ACCEPT_SCORE = 0.7


def _lang(db: Session, user_id: uuid.UUID) -> str:
    p = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    return p.explanation_language if p else "en"


def generate_project(db: Session, user_id: uuid.UUID, *, track_slug: str | None = None,
                     focus_skills: list[str] | None = None, use_ai: bool = True) -> PortfolioProject:
    track = gap_service.get_track(db, track_slug) if track_slug else gap_service.user_target_track(db, user_id)
    if track is None:
        raise ValidationFailed("Choose a target career track first (onboarding or profile).")
    ids = [r.skill_id for r in track.required_skills]
    track_skills = {s.slug for s in db.scalars(select(Skill).where(Skill.id.in_(ids)))}
    report = compute_readiness(gap_service.build_inputs(db, user_id, track))
    gaps = learning_sequence(report, gap_service.prerequisite_map(db))
    if focus_skills:
        unknown = [s for s in focus_skills if s not in track_skills]
        if unknown:
            raise ValidationFailed(f"Skills not in this track: {', '.join(unknown)}")
        gaps = focus_skills + [g for g in gaps if g not in focus_skills]
    gaps = gaps[:8] or sorted(track_skills)[:5]
    catalogue = {str(r.id): {"title": r.title, "skills": r.skills}
                 for r in db.scalars(select(LearningResource).where(LearningResource.is_active.is_(True)))
                 if set(r.skills) & set(gaps)}
    lang = _lang(db, user_id)
    initial = {"track": {"slug": track.slug, "name": track.name}, "gap_skills": gaps,
               "valid_skills": sorted(track_skills), "resources": catalogue, "language": lang,
               "templates": PROJECT_TEMPLATES}
    db.commit()
    if use_ai:
        wf, values = run_graph(project_design_graph(), "portfolio_project", user_id, initial,
                               {"track": track.slug, "gaps": gaps}, "project")
        spec, source, wf_id = values.get("project") or {}, values.get("source", ""), str(wf.id)
        issues = values.get("verification", {}).get("issues", [])
    else:
        spec = project_agent.choose_template(PROJECT_TEMPLATES, track.slug, gaps) or {}
        source, wf_id, issues = f"template:{spec.get('slug', '')}", None, []
    if not spec:
        raise ValidationFailed("No project could be designed for this track")
    proj = PortfolioProject(
        user_id=user_id, track_id=track.id, title=spec["title"], problem_statement=spec["problem_statement"],
        description=spec.get("description", ""), target_skills=spec["target_skills"],
        dataset_guidance=spec.get("dataset_guidance"), generated_by=source[:40] or "template",
    )
    for i, m in enumerate(spec["milestones"], 1):
        proj.milestones.append(ProjectMilestone(
            position=i, title=m["title"], instructions=m["instructions"], deliverables=m["deliverables"],
            acceptance_criteria=m["acceptance_criteria"], hints=m.get("hints", []),
            references=m.get("references", []), rubric=m["rubric"], skills=m.get("skills", []),
        ))
    db.add(proj)
    db.flush()
    audit(db, "project.created", actor_id=user_id, target_type="portfolio_project", target_id=str(proj.id),
          details={"source": source, "workflow_id": wf_id, "issues": issues})
    record_activity(db, user_id, "project_created", proj.id)
    db.commit()
    return proj


def get_project(db: Session, user_id: uuid.UUID, project_id: uuid.UUID) -> PortfolioProject:
    p = db.scalar(select(PortfolioProject).options(selectinload(PortfolioProject.milestones)
                                                   .selectinload(ProjectMilestone.submissions))
                  .where(PortfolioProject.id == project_id, PortfolioProject.deleted_at.is_(None)))
    if p is None or p.user_id != user_id:
        raise NotFoundError("Project not found")
    return p


def list_projects(db: Session, user_id: uuid.UUID) -> list[PortfolioProject]:
    return list(db.scalars(select(PortfolioProject).options(selectinload(PortfolioProject.milestones))
                           .where(PortfolioProject.user_id == user_id, PortfolioProject.deleted_at.is_(None))
                           .order_by(PortfolioProject.created_at.desc())))


def submission_dict(s: ProjectSubmission) -> dict:
    return {"id": str(s.id), "notes": s.notes, "links": s.links, "document_ids": s.document_ids,
            "status": s.status, "evaluation": s.evaluation, "score": s.score, "created_at": s.created_at.isoformat()}


def project_dict(db: Session, p: PortfolioProject, detail: bool = False) -> dict:
    done = sum(1 for m in p.milestones if m.status == "accepted")
    out = {"id": str(p.id), "title": p.title, "problem_statement": p.problem_statement, "description": p.description,
           "target_skills": p.target_skills, "dataset_guidance": p.dataset_guidance, "status": p.status,
           "generated_by": p.generated_by, "repo_url": p.repo_url, "created_at": p.created_at.isoformat(),
           "progress": {"accepted": done, "total": len(p.milestones)}}
    if detail:
        ref_ids = {uuid.UUID(r) for m in p.milestones for r in m.references if _is_uuid(r)}
        refs = {str(r.id): r for r in db.scalars(select(LearningResource).where(LearningResource.id.in_(ref_ids)))} \
            if ref_ids else {}
        out["milestones"] = [{
            "id": str(m.id), "position": m.position, "title": m.title, "instructions": m.instructions,
            "deliverables": m.deliverables, "acceptance_criteria": m.acceptance_criteria, "hints": m.hints,
            "rubric": m.rubric, "skills": m.skills, "status": m.status, "score": m.score,
            "references": [{"id": r, "title": refs[r].title, "url": refs[r].url} for r in m.references if r in refs],
            "submissions": [submission_dict(s) for s in m.submissions],
        } for m in p.milestones]
    return out


def _is_uuid(v: str) -> bool:
    try:
        uuid.UUID(str(v))
        return True
    except ValueError:
        return False


def _milestone(db: Session, user_id: uuid.UUID, milestone_id: uuid.UUID) -> ProjectMilestone:
    m = db.get(ProjectMilestone, milestone_id)
    if m is None or m.project.user_id != user_id or m.project.deleted_at is not None:
        raise NotFoundError("Milestone not found")
    return m


def submit_milestone(db: Session, user_id: uuid.UUID, milestone_id: uuid.UUID, *, notes: str, links: list[str],
                     document_ids: list[uuid.UUID]) -> ProjectSubmission:
    m = _milestone(db, user_id, milestone_id)
    if m.status == "accepted":
        raise ValidationFailed("This milestone is already accepted")
    for u in links:
        if not u.startswith("https://") or len(u) > 500:
            raise ValidationFailed("Links must be https URLs")
    docs = []
    for d in document_ids:
        doc = db.get(UserDocument, d)
        if doc is None or doc.user_id != user_id or doc.deleted_at is not None:
            raise ValidationFailed("Unknown document")
        docs.append(doc)
    checks = project_agent.deterministic_checks(_mdict(m), notes, links, len(docs))
    if not checks["submittable"]:
        raise ValidationFailed("Add a link, a file, or a written explanation of at least 20 words")
    sub = ProjectSubmission(milestone_id=m.id, user_id=user_id, notes=notes, links=links,
                            document_ids=[str(d.id) for d in docs])
    db.add(sub)
    m.status = "submitted"
    db.flush()
    _evaluate(db, user_id, m, sub, checks, docs)
    record_activity(db, user_id, "project_milestone_submitted", m.id)
    db.commit()
    return sub


def _mdict(m: ProjectMilestone) -> dict:
    return {"title": m.title, "instructions": m.instructions, "deliverables": m.deliverables,
            "acceptance_criteria": m.acceptance_criteria, "rubric": m.rubric, "skills": m.skills}


def _repo_summary(db: Session, user_id: uuid.UUID, links: list[str]) -> dict | None:
    for repo in db.scalars(select(GithubRepository).where(GithubRepository.user_id == user_id,
                                                          GithubRepository.analysis.is_not(None))):
        if any(u.rstrip("/").lower() == repo.html_url.lower() for u in links):
            a = repo.analysis or {}
            return {"repository": repo.full_name, "quality": a.get("quality"), "skills": a.get("skills"),
                    "limitations": a.get("limitations")}
    return None


def _evaluate(db: Session, user_id: uuid.UUID, m: ProjectMilestone, sub: ProjectSubmission, checks: dict,
              docs: list[UserDocument]) -> None:
    from app.services.document_service import extract_text

    notes = sub.notes or ""
    for d in docs[:2]:
        try:
            notes += "\n\n[Attached file excerpt]\n" + (d.extracted_text or extract_text(d))[:3000]
        except Exception:  # unreadable attachment is reported, not fatal
            checks["notes"].append(f"Attached file '{d.filename}' could not be read.")
    lang = _lang(db, user_id)
    md = _mdict(m)
    try:
        result = complete_structured(
            db, CallContext(task="assessment_feedback", user_id=user_id, prompt_version=project_agent.PROMPT_VERSION_EVAL,
                            language=lang, has_upload=bool(docs)),
            project_agent.MilestoneEvaluation, system=project_agent.EVAL_SYSTEM,
            user=project_agent.eval_prompt(md, notes, sub.links, _repo_summary(db, user_id, sub.links), lang),
        )
    except (AIProviderNotConfigured, LLMError):
        sub.status = "awaiting_review"
        sub.evaluation = {"summary": "Automatic evaluation is not available on this server. A reviewer will "
                                     "evaluate this submission.", "checks": checks, "evaluator": None}
        return
    ev = project_agent.score_evaluation(md, result.value, checks)
    ev["evaluator"] = result.generated_by
    ev["is_mock"] = result.is_mock
    sub.evaluation, sub.score, sub.status = ev, ev["score"], "evaluated"
    m.score = ev["score"]
    m.status = "accepted" if ev["score"] >= ACCEPT_SCORE else "needs_work"
    if m.status == "accepted":
        _add_milestone_evidence(db, user_id, m, ev["score"], {"evaluator": result.generated_by,
                                                               "confidence": ev["confidence"],
                                                               "is_mock": result.is_mock,
                                                               "submission_id": str(sub.id)})
    _maybe_complete(m.project)


def _add_milestone_evidence(db: Session, user_id: uuid.UUID, m: ProjectMilestone, score: float, details: dict,
                            reviewed_by: uuid.UUID | None = None, source: str = "project_milestone") -> None:
    skills = {s.slug: s for s in db.scalars(select(Skill).where(Skill.slug.in_(m.skills)))}
    for slug in m.skills:
        if slug in skills:
            evidence_service.add_evidence(
                db, user_id, skills[slug].id, source_type=source, title=f"Project milestone: {m.title}",
                description=f"{m.project.title}", source_id=str(m.id), score=score,
                details={**details, "difficulty": 2}, reviewed_by=reviewed_by)
    from app.services.learning_service import on_skill_evidence

    for slug in m.skills:
        on_skill_evidence(db, user_id, slug)


def _maybe_complete(p: PortfolioProject) -> None:
    if p.milestones and all(x.status == "accepted" for x in p.milestones):
        p.status = "completed"


def review_submission(db: Session, reviewer_id: uuid.UUID, submission_id: uuid.UUID, *, scores: dict[str, float],
                      comment: str) -> ProjectSubmission:
    """Human reviewer evaluation (reviewer/admin role enforced by the router)."""
    sub = db.get(ProjectSubmission, submission_id)
    if sub is None:
        raise NotFoundError("Submission not found")
    if sub.user_id == reviewer_id:
        raise ForbiddenError("You cannot review your own submission")
    m = sub.milestone
    criteria = []
    for c in m.rubric:
        if c["criterion"] not in scores:
            raise ValidationFailed(f"Missing score for '{c['criterion']}'")
        s = max(0.0, min(1.0, float(scores[c["criterion"]])))
        criteria.append({"criterion": c["criterion"], "weight": c["weight"], "score": s, "notes": ""})
    score = round(sum(c["weight"] * c["score"] for c in criteria), 4)
    sub.evaluation = {**(sub.evaluation or {}), "criteria": criteria, "score": score, "summary": comment,
                      "evaluator": "human-reviewer", "reviewed_by": str(reviewer_id), "reviewed_at": utcnow().isoformat()}
    sub.score, sub.status = score, "evaluated"
    m.score = score
    m.status = "accepted" if score >= ACCEPT_SCORE else "needs_work"
    if m.status == "accepted":
        details = {"evaluator": "human-reviewer"}
        _add_milestone_evidence(db, sub.user_id, m, score, details, reviewed_by=reviewer_id)
        _add_milestone_evidence(db, sub.user_id, m, score, details, reviewed_by=reviewer_id, source="review")
    _maybe_complete(m.project)
    from app.services.notification_service import notify

    notify(db, sub.user_id, "project_reviewed", f"Milestone reviewed: {m.title}", f"Score {score:.0%}.",
           f"/app/projects/{m.project_id}")
    audit(db, "project.submission_reviewed", actor_id=reviewer_id, target_type="project_submission",
          target_id=str(sub.id), details={"score": score})
    db.commit()
    return sub


def pending_reviews(db: Session) -> list[dict]:
    rows = db.scalars(select(ProjectSubmission).where(ProjectSubmission.status == "awaiting_review")
                      .order_by(ProjectSubmission.created_at))
    return [{**submission_dict(s), "milestone": {"id": str(s.milestone.id), "title": s.milestone.title,
                                                 "rubric": s.milestone.rubric,
                                                 "acceptance_criteria": s.milestone.acceptance_criteria},
             "project_title": s.milestone.project.title} for s in rows]


def update_project(db: Session, user_id: uuid.UUID, project_id: uuid.UUID, *, repo_url: str | None = None,
                   status: str | None = None) -> PortfolioProject:
    p = get_project(db, user_id, project_id)
    if repo_url is not None:
        if repo_url and not repo_url.startswith("https://"):
            raise ValidationFailed("Repository URL must be an https URL")
        p.repo_url = repo_url or None
    if status is not None:
        if status not in ("active", "archived"):
            raise ValidationFailed("Invalid status")
        p.status = status
    db.commit()
    return p


def delete_project(db: Session, user_id: uuid.UUID, project_id: uuid.UUID) -> None:
    p = get_project(db, user_id, project_id)
    p.deleted_at = utcnow()
    db.commit()
