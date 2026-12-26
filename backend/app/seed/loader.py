"""Idempotent seeding of reference data (taxonomy, tracks, challenge templates, resources, roles)."""

from __future__ import annotations

import sqlite3

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    CareerRequiredSkill,
    CareerTrack,
    ChallengeTemplate,
    JobDescription,
    LearningResource,
    LLMProviderConfig,
    Occupation,
    Skill,
    SkillCategory,
    SkillPrerequisite,
)
from app.schemas.challenge import ChallengeSpec
from app.seed.challenges import TEMPLATES
from app.seed.job_descriptions import JOB_DESCRIPTIONS
from app.seed.resources import RESOURCES
from app.seed.skill_quizzes import QUIZZES
from app.seed.skill_tasks import TASKS
from app.seed.taxonomy import CATEGORIES, SKILLS, TRACKS
from app.services.auth_service import ensure_roles

logger = get_logger(__name__)


def compute_sql_expected(setup_sql: str, query: str) -> tuple[list[str], list[list]]:
    """Run a TRUSTED reference query (curated content, never learner input) on an in-memory SQLite db."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(setup_sql)
        cur = conn.execute(query)
        cols = [d[0] for d in cur.description]
        rows = [list(r) for r in cur.fetchall()]
        return cols, rows
    finally:
        conn.close()


def prepare_template_spec(raw: dict) -> dict:
    spec = ChallengeSpec.model_validate(raw)
    if spec.challenge_type == "sql" and spec.hidden.reference_sql and spec.hidden.expected_rows is None:
        cols, rows = compute_sql_expected(spec.hidden.sql_setup or "", spec.hidden.reference_sql)
        spec.hidden.expected_columns = cols
        spec.hidden.expected_rows = rows
    return spec.model_dump()


def seed_reference_data(db: Session) -> dict[str, int]:
    ensure_roles(db)
    counts = {"skills": 0, "tracks": 0, "templates": 0, "resources": 0}

    cats = {c.slug: c for c in db.scalars(select(SkillCategory))}
    for slug, name in CATEGORIES.items():
        if slug not in cats:
            cats[slug] = SkillCategory(slug=slug, name=name)
            db.add(cats[slug])
    db.flush()

    skills = {s.slug: s for s in db.scalars(select(Skill))}
    for data in SKILLS:
        s = skills.get(data["slug"])
        if s is None:
            s = Skill(slug=data["slug"])
            db.add(s)
            skills[data["slug"]] = s
            counts["skills"] += 1
        s.name = data["name"]
        s.category_id = cats[data["category"]].id
        s.description = data["description"]
        s.aliases = data["aliases"]
        s.levels = data["levels"]
        s.evidence_requirements = data["evidence_requirements"]
        s.assessment_criteria = data["assessment_criteria"]
        s.related = data["related"]
    db.flush()

    existing_prereqs = {(p.skill_id, p.prerequisite_id) for p in db.scalars(select(SkillPrerequisite))}
    for data in SKILLS:
        for pre in data["prereqs"]:
            key = (skills[data["slug"]].id, skills[pre].id)
            if key not in existing_prereqs:
                db.add(SkillPrerequisite(skill_id=key[0], prerequisite_id=key[1]))
                existing_prereqs.add(key)

    tracks = {t.slug: t for t in db.scalars(select(CareerTrack))}
    for order, (slug, data) in enumerate(TRACKS.items()):
        t = tracks.get(slug)
        if t is None:
            occ = Occupation(title=data["occupation"], esco_uri=data["esco_uri"], onet_code=data["onet_code"],
                             description=data["summary"], source="curated")
            db.add(occ)
            db.flush()
            t = CareerTrack(slug=slug, occupation_id=occ.id)
            db.add(t)
            tracks[slug] = t
            counts["tracks"] += 1
        t.name, t.summary, t.description, t.sort_order = data["name"], data["summary"], data["description"], order
        db.flush()
        current = {r.skill_id: r for r in db.scalars(select(CareerRequiredSkill).where(CareerRequiredSkill.track_id == t.id))}
        for i, (skill_slug, importance, target, core) in enumerate(data["skills"]):
            sid = skills[skill_slug].id
            r = current.get(sid)
            if r is None:
                r = CareerRequiredSkill(track_id=t.id, skill_id=sid)
                db.add(r)
            r.importance, r.target_level, r.is_core, r.sort_order = importance, target, core, i
    db.flush()

    templates = {t.slug: t for t in db.scalars(select(ChallengeTemplate))}
    for item in [*TEMPLATES, *TASKS, *QUIZZES]:
        spec = prepare_template_spec(item["spec"])
        tpl = templates.get(item["slug"])
        if tpl is None:
            tpl = ChallengeTemplate(slug=item["slug"])
            db.add(tpl)
            counts["templates"] += 1
        tpl.track_id = tracks[item["track"]].id
        tpl.skill_id = skills[spec["skill_slug"]].id
        tpl.challenge_type = spec["challenge_type"]
        tpl.difficulty = spec["difficulty"]
        tpl.spec = spec

    resources = {r.url: r for r in db.scalars(select(LearningResource))}
    for data in RESOURCES:
        r = resources.get(data["url"])
        if r is None:
            r = LearningResource(url=data["url"])
            db.add(r)
            counts["resources"] += 1
        for k, v in data.items():
            if k != "url":
                setattr(r, k, v)

    if not db.scalar(select(JobDescription.id).limit(1)):
        for jd in JOB_DESCRIPTIONS:
            db.add(JobDescription(track_id=tracks[jd["track"]].id, title=jd["title"], body=jd["body"],
                                  skills=jd["skills"], source="ProofPath illustrative sample"))

    from app.llm.registry import DEFAULT_MODELS, PRICING

    providers = {p.name: p for p in db.scalars(select(LLMProviderConfig))}
    for name in ("anthropic", "openai", "gemini"):
        if name not in providers:
            db.add(LLMProviderConfig(
                name=name, default_model=DEFAULT_MODELS[name]["standard"],
                models={m: {"input_per_mtok": PRICING.get(m, (None, None))[0],
                            "output_per_mtok": PRICING.get(m, (None, None))[1]}
                        for m in set(DEFAULT_MODELS[name].values())},
            ))
    db.flush()
    from app.rag.store import index_resources

    counts["indexed_resources"] = index_resources(db)
    logger.info("seed complete %s", counts)
    return counts
