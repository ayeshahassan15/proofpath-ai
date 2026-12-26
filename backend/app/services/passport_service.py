"""Career Passport: a verifiable, privacy-controlled summary of a learner's evidence.

Every skill entry shows its evidence status and how it was verified; nothing is presented as a certificate.
Visibility: private (owner only) · link (revocable share links) · public (stable public URL).
Private GitHub repositories, documents, email and country are never shown unless the owner enables that section
(private repositories are never shown publicly at all).
"""

from __future__ import annotations

import re
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationFailed
from app.core.security import hash_token, new_token
from app.database.base import utcnow
from app.ml.scoring import compute_readiness
from app.models import (
    AssessmentAttempt,
    AssessmentResult,
    CareerPassport,
    CareerTrack,
    Challenge,
    GithubRepository,
    LearningPath,
    PortfolioProject,
    ShareLink,
    Skill,
    SkillEvidence,
    User,
    UserProfile,
    UserSkill,
)
from app.services import gap_service
from app.services.assessment_service import try_numbers
from app.services.audit import audit

STATUS_ORDER = ["independently_reviewed", "demonstrated", "partially_demonstrated", "evidence_submitted",
                "self_reported"]
PROVEN_STATUSES = ("independently_reviewed", "demonstrated")
STATUS_LABEL = {
    "independently_reviewed": "Independently reviewed", "demonstrated": "Demonstrated in assessment",
    "partially_demonstrated": "Partially demonstrated", "evidence_submitted": "Evidence submitted",
    "self_reported": "Self-reported",
}
DISCLAIMER = ("This passport summarises evidence recorded on ProofPath AI. Assessments are practical exercises "
              "scored by automated tests, AI-assisted rubrics or human reviewers as labelled. It is not an "
              "accredited certification or an employer's hiring decision.")
SECTIONS = ("skills", "assessments", "projects", "github", "progress", "country", "email")


def get_or_create(db: Session, user_id: uuid.UUID) -> CareerPassport:
    p = db.scalar(select(CareerPassport).where(CareerPassport.user_id == user_id))
    if p is None:
        p = CareerPassport(user_id=user_id)
        db.add(p)
        db.flush()
    return p


def _slug_for(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "learner"
    return f"{base}-{secrets.token_hex(3)}"


def update(db: Session, user_id: uuid.UUID, *, visibility: str | None = None, headline: str | None = None,
           summary: str | None = None, sections: dict[str, bool] | None = None,
           hidden_skill_ids: list[uuid.UUID] | None = None) -> CareerPassport:
    p = get_or_create(db, user_id)
    if visibility is not None:
        if visibility not in ("private", "link", "public"):
            raise ValidationFailed("Invalid visibility")
        if visibility == "public" and not p.public_slug:
            user = db.get(User, user_id)
            p.public_slug = _slug_for(user.name if user else "learner")
        p.visibility = visibility
    if headline is not None:
        p.headline = headline.strip()[:200] or None
    if summary is not None:
        p.summary = summary.strip()[:3000] or None
    if sections is not None:
        unknown = set(sections) - set(SECTIONS)
        if unknown:
            raise ValidationFailed(f"Unknown sections: {', '.join(sorted(unknown))}")
        p.sections = {**p.sections, **{k: bool(v) for k, v in sections.items()}}
    if hidden_skill_ids is not None:
        p.hidden_skill_ids = [str(i) for i in hidden_skill_ids]
    p.last_generated_at = utcnow()
    audit(db, "passport.updated", actor_id=user_id, target_type="career_passport", target_id=str(p.id),
          details={"visibility": p.visibility})
    db.commit()
    return p


def build_view(db: Session, passport: CareerPassport, *, audience: str) -> dict:
    """audience: owner | link | public. The owner sees everything plus what is hidden from others."""
    user = db.get(User, passport.user_id)
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    sec = passport.sections if audience != "owner" else {k: True for k in SECTIONS}
    hidden = set(passport.hidden_skill_ids)
    track = db.get(CareerTrack, profile.target_track_id) if profile and profile.target_track_id else None

    out: dict = {
        "name": user.name, "headline": passport.headline or (profile.headline if profile else None),
        "summary": passport.summary, "target_role": track.name if track else None,
        "is_demo": user.is_demo, "generated_at": utcnow().isoformat(), "disclaimer": DISCLAIMER,
        "visibility": passport.visibility, "audience": audience,
    }
    if sec.get("email"):
        out["email"] = user.email
    if sec.get("country") and profile:
        out["country"] = profile.country
    if track and sec.get("progress"):
        report = compute_readiness(gap_service.build_inputs(db, user.id, track))
        out["readiness"] = {"overall": report.overall, "met": report.met_count, "total": report.total,
                            "core_coverage": report.core_coverage, "formula": report.formula}
        path = db.scalar(select(LearningPath).where(LearningPath.user_id == user.id, LearningPath.status == "active",
                                                    LearningPath.deleted_at.is_(None))
                         .order_by(LearningPath.created_at.desc()))
        if path:
            done = sum(1 for m in path.milestones if m.status == "done")
            out["learning"] = {"title": path.title, "done": done, "total": len(path.milestones)}

    if sec.get("skills"):
        skills = {s.id: s for s in db.scalars(select(Skill))}
        rows = []
        for us in db.scalars(select(UserSkill).where(UserSkill.user_id == user.id)):
            if us.status == "not_assessed":
                continue
            if audience != "owner" and str(us.skill_id) in hidden:
                continue
            ev = list(db.scalars(select(SkillEvidence).where(SkillEvidence.user_skill_id == us.id,
                                                             SkillEvidence.deleted_at.is_(None))
                                 .order_by(SkillEvidence.created_at.desc()).limit(5)))
            if audience != "owner":  # never leak private repository evidence
                ev = [e for e in ev if not (e.details or {}).get("private")]
            s = skills[us.skill_id]
            rows.append({
                "skill_id": str(s.id), "slug": s.slug, "name": s.name, "status": us.status,
                "status_label": STATUS_LABEL.get(us.status, us.status), "verification_method": us.verification_method,
                "best_score": us.best_score, "demonstrated_level": us.demonstrated_level,
                "last_verified_at": us.last_verified_at.isoformat() if us.last_verified_at else None,
                "hidden": str(us.skill_id) in hidden,
                "evidence": [{"source_type": e.source_type, "title": e.title, "strength": e.strength,
                              "score": e.score, "url": e.url if e.source_type in ("github_repo", "external",
                                                                                   "portfolio_project") else None,
                              "evaluator": (e.details or {}).get("evaluator"),
                              "is_mock": bool((e.details or {}).get("is_mock")),
                              "date": e.created_at.date().isoformat()} for e in ev],
            })
        rows.sort(key=lambda r: (STATUS_ORDER.index(r["status"]) if r["status"] in STATUS_ORDER else 9, r["name"]))
        out["skills"] = rows
    if sec.get("assessments"):
        q = (select(AssessmentAttempt, AssessmentResult, Challenge)
             .join(AssessmentResult, AssessmentResult.attempt_id == AssessmentAttempt.id)
             .join(Challenge, Challenge.id == AssessmentAttempt.challenge_id)
             .where(AssessmentAttempt.user_id == user.id).order_by(AssessmentAttempt.created_at.desc()).limit(20))
        tries = try_numbers(db, user.id)
        out["assessments"] = [{"title": c.title, "type": c.challenge_type, "difficulty": c.difficulty,
                               "score": r.score, "passed": r.passed, "evaluator": r.evaluator,
                               "try_number": tries[a.id],
                               "date": a.created_at.date().isoformat()}
                              for a, r, c in db.execute(q).all()
                              if audience == "owner" or str(c.skill_id) not in hidden]
    if sec.get("projects"):
        out["projects"] = [{"title": p.title, "problem": p.problem_statement[:400], "status": p.status,
                            "skills": p.target_skills, "repo_url": p.repo_url,
                            "accepted": sum(1 for m in p.milestones if m.status == "accepted"),
                            "milestones": len(p.milestones)}
                           for p in db.scalars(select(PortfolioProject).where(PortfolioProject.user_id == user.id,
                                                                             PortfolioProject.deleted_at.is_(None)))]
    if sec.get("github"):
        repos = db.scalars(select(GithubRepository).where(GithubRepository.user_id == user.id,
                                                          GithubRepository.analysis_status == "analyzed"))
        out["github"] = [{"full_name": r.full_name, "url": r.html_url, "languages": list((r.languages or {}).keys()),
                          "evidence_strength": (r.analysis or {}).get("evidence_strength"), "private": r.is_private}
                         for r in repos if audience == "owner" or not r.is_private]
    return out


# ------------------------------------------------------------------ share links


def create_link(db: Session, user_id: uuid.UUID, *, label: str | None, expires_days: int | None) -> tuple[ShareLink, str]:
    p = get_or_create(db, user_id)
    if p.visibility == "private":
        p.visibility = "link"
    token = new_token(24)
    link = ShareLink(passport_id=p.id, user_id=user_id, token_hash=hash_token(token), token_hint=token[:6],
                     label=(label or "").strip()[:120] or None,
                     expires_at=utcnow() + timedelta(days=expires_days) if expires_days else None)
    db.add(link)
    audit(db, "passport.link_created", actor_id=user_id, target_type="share_link", target_id=str(link.id))
    db.commit()
    return link, token


def list_links(db: Session, user_id: uuid.UUID) -> list[ShareLink]:
    return list(db.scalars(select(ShareLink).where(ShareLink.user_id == user_id).order_by(ShareLink.created_at.desc())))


def revoke_link(db: Session, user_id: uuid.UUID, link_id: uuid.UUID) -> None:
    link = db.get(ShareLink, link_id)
    if link is None or link.user_id != user_id:
        raise NotFoundError("Share link not found")
    link.revoked_at = link.revoked_at or utcnow()
    audit(db, "passport.link_revoked", actor_id=user_id, target_type="share_link", target_id=str(link.id))
    db.commit()


def view_by_token(db: Session, token: str) -> dict:
    link = db.scalar(select(ShareLink).where(ShareLink.token_hash == hash_token(token)))
    now = utcnow()
    if link is None or link.revoked_at is not None or (link.expires_at and link.expires_at < now):
        raise NotFoundError("This passport link is invalid, expired or was revoked")
    p = db.get(CareerPassport, link.passport_id)
    if p is None or p.visibility == "private":
        raise NotFoundError("This passport is not shared")
    link.view_count += 1
    link.last_viewed_at = now
    db.commit()
    return build_view(db, p, audience="link")


def view_public(db: Session, slug: str) -> dict:
    p = db.scalar(select(CareerPassport).where(CareerPassport.public_slug == slug))
    if p is None or p.visibility != "public":
        raise NotFoundError("Passport not found")
    return build_view(db, p, audience="public")


def preview_public(db: Session, slug: str) -> dict:
    """The few facts used for link previews (LinkedIn, WhatsApp) of a public passport.

    Only what the public page already shows: hidden skills and a switched-off skills section stay out. Social apps
    keep their own copy of a preview, so e-mail, country, scores and the summary are never included.
    """
    p = db.scalar(select(CareerPassport).where(CareerPassport.public_slug == slug))
    if p is None or p.visibility != "public":
        raise NotFoundError("Passport not found")
    user = db.get(User, p.user_id)
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    track = db.get(CareerTrack, profile.target_track_id) if profile and profile.target_track_id else None
    skills: list[str] = []
    if p.sections.get("skills"):
        rows = db.execute(select(Skill.id, Skill.name).join(UserSkill, UserSkill.skill_id == Skill.id)
                          .where(UserSkill.user_id == user.id, UserSkill.status.in_(PROVEN_STATUSES))
                          .order_by(Skill.name)).all()
        skills = [name for skill_id, name in rows if str(skill_id) not in set(p.hidden_skill_ids)]
    return {"name": user.name, "headline": p.headline or (profile.headline if profile else None),
            "target_role": track.name if track else None, "is_demo": user.is_demo, "proven_skills": skills}


def link_dict(link: ShareLink) -> dict:
    now = utcnow()
    state = "revoked" if link.revoked_at else ("expired" if link.expires_at and link.expires_at < now else "active")
    return {"id": str(link.id), "label": link.label, "token_hint": link.token_hint, "state": state,
            "expires_at": link.expires_at.isoformat() if link.expires_at else None,
            "view_count": link.view_count, "created_at": link.created_at.isoformat(),
            "last_viewed_at": link.last_viewed_at.isoformat() if link.last_viewed_at else None}
