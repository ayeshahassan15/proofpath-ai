"""Resume intake: upload → parse → extract (agent) → verify → user review → apply to profile."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.graph import resume_intake_graph
from app.agents.runtime import resume_graph, run_graph
from app.core.exceptions import NotFoundError, ValidationFailed
from app.models import AgentWorkflow, ProfileItem, UserDocument
from app.services import document_service, evidence_service
from app.services.audit import record_activity


def analyse_resume(db: Session, user_id: uuid.UUID, doc: UserDocument) -> dict:
    text = document_service.extract_text(doc)
    if len(text) < 50:
        doc.status = "failed"
        db.commit()
        raise ValidationFailed("We could not read enough text from this file. If it is a scanned PDF, upload a "
                               "text-based PDF or DOCX instead.")
    doc.extracted_text = text
    doc.status = "parsed"
    db.commit()
    lines = [list(x) for x in document_service.numbered_lines(text)][:800]
    wf, values = run_graph(
        resume_intake_graph(), "resume_intake", user_id,
        {"document_id": str(doc.id), "lines": lines, "language": "en"},
        {"document_id": str(doc.id), "line_count": len(lines)}, "extraction",
    )
    doc.status = "extracted"
    doc.extraction = values.get("extraction")
    doc.extraction_meta = {"workflow_id": str(wf.id), "extractor": values.get("extractor"),
                           "issues": (values.get("verification") or {}).get("issues", []),
                           "notes": values.get("errors", [])}
    db.commit()
    return resume_payload(doc)


def resume_payload(doc: UserDocument) -> dict:
    return {
        "document_id": str(doc.id), "filename": doc.filename, "status": doc.status,
        "extraction": doc.extraction, "meta": doc.extraction_meta,
        "line_index": {ref: text for ref, text in document_service.numbered_lines(doc.extracted_text or "")},
        "notice": "Extracted items are shown for your review. Nothing is added to your profile until you approve. "
                  "Skills from a resume are recorded as self-reported claims, not verified skills.",
    }


class ApprovedSkill(BaseModel):
    taxonomy_slug: str
    level: int | None = Field(default=None, ge=1, le=4)
    evidence_quote: str = ""
    source_refs: list[str] = []


class ApprovedItem(BaseModel):
    kind: str  # experience|education|project|certificate
    title: str = Field(min_length=1, max_length=200)
    organization: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    description: str | None = None
    url: str | None = None
    skills: list[str] = []
    source_refs: list[str] = []


class ReviewDecision(BaseModel):
    approved: bool = True
    skills: list[ApprovedSkill] = []
    items: list[ApprovedItem] = []


def apply_review(db: Session, user_id: uuid.UUID, doc: UserDocument, decision: ReviewDecision) -> dict:
    meta = doc.extraction_meta or {}
    wf_id = meta.get("workflow_id")
    wf = db.get(AgentWorkflow, uuid.UUID(wf_id)) if wf_id else None
    if wf is None or wf.user_id != user_id:
        raise NotFoundError("Extraction workflow not found")
    if wf.status != "interrupted":
        raise ValidationFailed("This resume has already been reviewed")
    resume_graph(resume_intake_graph(), wf, decision.model_dump(), "applied")
    if not decision.approved:
        doc.status = "rejected"
        db.commit()
        return {"applied": False}

    lines = dict(document_service.numbered_lines(doc.extracted_text or ""))
    created_items = 0
    for item in decision.items:
        if item.kind not in ("experience", "education", "project", "certificate"):
            continue
        excerpt = " ".join(lines.get(r, "") for r in item.source_refs)[:2000] or None
        db.add(ProfileItem(
            user_id=user_id, kind=item.kind, title=item.title, organization=item.organization,
            start_date=item.start_date, end_date=item.end_date, description=item.description, url=item.url,
            skills=item.skills, source="resume", source_document_id=doc.id, source_excerpt=excerpt,
        ))
        created_items += 1
    applied_skills = 0
    for s in decision.skills:
        skill = evidence_service.skill_by_slug(db, s.taxonomy_slug)
        quote = s.evidence_quote or " ".join(lines.get(r, "") for r in s.source_refs)[:300]
        evidence_service.set_self_reported(db, user_id, skill.id, s.level)
        evidence_service.add_evidence(
            db, user_id, skill.id, source_type="resume", title=f"Listed in resume ({doc.filename})",
            description=quote, source_id=str(doc.id), details={"source_refs": s.source_refs},
        )
        applied_skills += 1
    doc.status = "applied"
    record_activity(db, user_id, "resume_applied", doc.id, skills=applied_skills, items=created_items)
    db.commit()
    return {"applied": True, "skills": applied_skills, "items": created_items}


def resume_analysis(doc: UserDocument) -> dict:
    """Deterministic completeness analysis of the extracted profile."""
    ex = doc.extraction or {}
    checks = [
        ("skills", bool(ex.get("skills")), "List the technical skills you use."),
        ("experience", bool(ex.get("experience")), "Add work, volunteering or internship experience with dates."),
        ("education", bool(ex.get("education")), "Add your education."),
        ("projects", bool(ex.get("projects")), "Add projects — they are the strongest resume evidence."),
        ("project_links", any(p.get("url") for p in ex.get("projects", [])),
         "Link projects to GitHub or live demos so they can be verified."),
        ("achievements", any(e.get("achievements") for e in ex.get("experience", [])),
         "Describe measurable achievements, not only responsibilities."),
        ("certifications", bool(ex.get("certifications")), "Optional: add relevant certificates."),
    ]
    score = sum(ok for _, ok, _ in checks) / len(checks)
    return {
        "completeness": round(score, 2),
        "checks": [{"key": k, "present": ok, "suggestion": None if ok else tip} for k, ok, tip in checks],
        "missing_information": ex.get("missing_information", []),
        "disclaimer": "This is a completeness check, not a prediction of hiring or ATS outcomes.",
    }


def latest_resume(db: Session, user_id: uuid.UUID) -> UserDocument | None:
    return db.scalars(select(UserDocument).where(
        UserDocument.user_id == user_id, UserDocument.kind == "resume", UserDocument.deleted_at.is_(None)
    ).order_by(UserDocument.created_at.desc()).limit(1)).first()
