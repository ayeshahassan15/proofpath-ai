from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.database.session import get_db
from app.models import CareerTrack, JobDescription, Skill, SkillCategory
from app.services import gap_service

router = APIRouter(tags=["careers"])


def skill_dict(s: Skill, prereqs: list[str] | None = None) -> dict:
    return {
        "id": str(s.id), "slug": s.slug, "name": s.name, "description": s.description,
        "category": s.category.slug if s.category else None,
        "category_name": s.category.name if s.category else None, "aliases": s.aliases, "levels": s.levels,
        "evidence_requirements": s.evidence_requirements, "assessment_criteria": s.assessment_criteria,
        "related": s.related, "prerequisites": prereqs or [], "esco_uri": s.esco_uri,
    }


@router.get("/careers")
def list_tracks(db: Session = Depends(get_db)):
    tracks = db.scalars(select(CareerTrack).where(CareerTrack.is_active.is_(True)).order_by(CareerTrack.sort_order))
    return {"items": [
        {"id": str(t.id), "slug": t.slug, "name": t.name, "summary": t.summary, "level": t.level,
         "skill_count": len(t.required_skills), "core_skill_count": sum(r.is_core for r in t.required_skills)}
        for t in tracks
    ]}


@router.get("/careers/{slug}")
def track_detail(slug: str, db: Session = Depends(get_db)):
    t = gap_service.get_track(db, slug)
    prereqs = gap_service.prerequisite_map(db)
    jds = db.scalars(select(JobDescription).where(JobDescription.track_id == t.id))
    return {
        "id": str(t.id), "slug": t.slug, "name": t.name, "summary": t.summary, "description": t.description,
        "skills": [
            {**skill_dict(r.skill, prereqs.get(r.skill.slug, [])), "importance": r.importance,
             "target_level": r.target_level, "is_core": r.is_core}
            for r in t.required_skills
        ],
        "job_descriptions": [{"title": j.title, "body": j.body, "skills": j.skills, "source": j.source} for j in jds],
        "data_sources": ["Curated ProofPath track definition", "Illustrative job descriptions (samples)",
                         "ESCO/O*NET mappings where available"],
    }


@router.get("/skills/catalog")
def skill_catalog(q: str | None = Query(default=None, max_length=80), category: str | None = None,
                  db: Session = Depends(get_db)):
    stmt = select(Skill).order_by(Skill.name)
    if category:
        stmt = stmt.join(SkillCategory, Skill.category_id == SkillCategory.id).where(SkillCategory.slug == category)
    skills = list(db.scalars(stmt))
    if q:
        ql = q.lower()
        skills = [s for s in skills if ql in s.name.lower() or ql in s.slug or any(ql in a for a in s.aliases)]
    prereqs = gap_service.prerequisite_map(db)
    return {"items": [skill_dict(s, prereqs.get(s.slug, [])) for s in skills], "total": len(skills)}


@router.get("/gap-analysis")
def gap_analysis(track: str | None = None, current: CurrentUser = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    t = gap_service.get_track(db, track) if track else gap_service.user_target_track(db, current.id)
    if t is None:
        return {"track": None, "message": "Choose a target career track to see your gap analysis."}
    return gap_service.analyze(db, current.id, t)
