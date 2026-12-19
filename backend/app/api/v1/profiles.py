from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.api.v1.auth import user_out
from app.core.exceptions import NotFoundError
from app.database.base import utcnow
from app.database.session import get_db
from app.models import CareerTrack, ProfileItem, UserPreferences, UserProfile
from app.schemas.profile import (
    OnboardingRequest,
    PreferencesOut,
    PreferencesUpdate,
    ProfileItemIn,
    ProfileItemOut,
    ProfileOut,
    ProfileUpdate,
)
from app.services import evidence_service, gap_service
from app.services.audit import record_activity

router = APIRouter(tags=["profile"])


def _profile(db: Session, user_id: uuid.UUID) -> UserProfile:
    p = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    if p is None:
        p = UserProfile(user_id=user_id)
        db.add(p)
        db.flush()
    return p


def _prefs(db: Session, user_id: uuid.UUID) -> UserPreferences:
    p = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    if p is None:
        p = UserPreferences(user_id=user_id)
        db.add(p)
        db.flush()
    return p


def profile_out(db: Session, p: UserProfile) -> ProfileOut:
    out = ProfileOut.model_validate(p)
    if p.target_track_id:
        t = db.get(CareerTrack, p.target_track_id)
        out.target_track_slug = t.slug if t else None
    return out


@router.post("/onboarding")
def complete_onboarding(body: OnboardingRequest, current: CurrentUser = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    user = current.user
    track = gap_service.get_track(db, body.target_track)
    if body.name:
        user.name = body.name.strip()
    prof = _profile(db, user.id)
    prof.country = body.country
    prof.education_level = body.education_level
    prof.experience_level = body.experience_level
    prof.current_occupation = body.current_occupation
    prof.career_objective = body.career_objective
    prof.target_track_id = track.id
    prefs = _prefs(db, user.id)
    prefs.ui_language = body.preferred_language
    prefs.explanation_language = body.explanation_language or body.preferred_language
    prefs.learning_styles = list(body.learning_styles)
    prefs.weekly_hours = body.weekly_hours
    prefs.assessment_difficulty = body.assessment_difficulty
    for claim in body.existing_skills:
        skill = evidence_service.skill_by_slug(db, claim.slug)
        evidence_service.set_self_reported(db, user.id, skill.id, claim.level)
    user.onboarding_completed_at = user.onboarding_completed_at or utcnow()
    record_activity(db, user.id, "onboarding_completed", track.id)
    db.commit()
    db.refresh(user)
    return {"user": user_out(user), "profile": profile_out(db, prof), "next": "/app/overview"}


@router.get("/profile", response_model=ProfileOut)
def get_profile(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _profile(db, current.id)
    db.commit()
    return profile_out(db, p)


@router.patch("/profile", response_model=ProfileOut)
def update_profile(body: ProfileUpdate, current: CurrentUser = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    p = _profile(db, current.id)
    data = body.model_dump(exclude_unset=True)
    if "target_track" in data:
        slug = data.pop("target_track")
        p.target_track_id = gap_service.get_track(db, slug).id if slug else None
    if "links" in data and data["links"] is not None:
        data["links"] = {k: str(v) for k, v in data["links"].items()}
    for k, v in data.items():
        setattr(p, k, v)
    db.commit()
    return profile_out(db, p)


@router.get("/preferences", response_model=PreferencesOut)
def get_preferences(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _prefs(db, current.id)
    db.commit()
    return p


@router.patch("/preferences", response_model=PreferencesOut)
def update_preferences(body: PreferencesUpdate, current: CurrentUser = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    p = _prefs(db, current.id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(p, k, v)
    db.commit()
    return p


@router.get("/profile/items", response_model=list[ProfileItemOut])
def list_items(kind: str | None = None, current: CurrentUser = Depends(get_current_user),
               db: Session = Depends(get_db)):
    q = select(ProfileItem).where(ProfileItem.user_id == current.id, ProfileItem.deleted_at.is_(None))
    if kind:
        q = q.where(ProfileItem.kind == kind)
    return list(db.scalars(q.order_by(ProfileItem.kind, ProfileItem.created_at.desc())))


def _sync_item_skills(db: Session, user_id: uuid.UUID, item: ProfileItem) -> None:
    """Certificates and projects listed manually count as supporting evidence for linked skills."""
    source = {"certificate": "certificate", "project": "portfolio_project"}.get(item.kind)
    for slug in item.skills:
        try:
            skill = evidence_service.skill_by_slug(db, slug)
        except NotFoundError:
            continue
        if source:
            evidence_service.add_evidence(db, user_id, skill.id, source_type=source, title=item.title,
                                          description=item.description, url=item.url, source_id=str(item.id))
        else:
            evidence_service.set_self_reported(db, user_id, skill.id, None)


@router.post("/profile/items", response_model=ProfileItemOut, status_code=201)
def create_item(body: ProfileItemIn, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    data = body.model_dump()
    data["url"] = str(data["url"]) if data["url"] else None
    item = ProfileItem(user_id=current.id, source="manual", **data)
    db.add(item)
    db.flush()
    _sync_item_skills(db, current.id, item)
    db.commit()
    return item


@router.put("/profile/items/{item_id}", response_model=ProfileItemOut)
def update_item(item_id: uuid.UUID, body: ProfileItemIn, current: CurrentUser = Depends(get_current_user),
                db: Session = Depends(get_db)):
    item = db.get(ProfileItem, item_id)
    if item is None or item.user_id != current.id or item.deleted_at is not None:
        raise NotFoundError("Profile item not found")
    data = body.model_dump()
    data["url"] = str(data["url"]) if data["url"] else None
    for k, v in data.items():
        setattr(item, k, v)
    db.commit()
    return item


@router.delete("/profile/items/{item_id}", status_code=204)
def delete_item(item_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(ProfileItem, item_id)
    if item is None or item.user_id != current.id or item.deleted_at is not None:
        raise NotFoundError("Profile item not found")
    item.deleted_at = utcnow()
    db.commit()
