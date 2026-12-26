from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.core.rate_limit import limit_by_ip
from app.database.session import get_db
from app.services import passport_service

router = APIRouter(tags=["passport"])


def _owner_payload(db: Session, current: CurrentUser) -> dict:
    p = passport_service.get_or_create(db, current.id)
    db.commit()
    return {"settings": {"visibility": p.visibility, "public_slug": p.public_slug, "headline": p.headline,
                         "summary": p.summary, "sections": p.sections, "hidden_skill_ids": p.hidden_skill_ids},
            "view": passport_service.build_view(db, p, audience="owner"),
            "public_preview": passport_service.build_view(db, p, audience="public")}


@router.get("/passport")
def my_passport(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return _owner_payload(db, current)


class PassportUpdate(BaseModel):
    visibility: Literal["private", "link", "public"] | None = None
    headline: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=3000)
    sections: dict[str, bool] | None = None
    hidden_skill_ids: list[uuid.UUID] | None = Field(default=None, max_length=200)


@router.patch("/passport")
def update_passport(body: PassportUpdate, current: CurrentUser = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    passport_service.update(db, current.id, **body.model_dump(exclude_none=True))
    return _owner_payload(db, current)


class LinkCreate(BaseModel):
    label: str | None = Field(default=None, max_length=120)
    expires_days: int | None = Field(default=30, ge=1, le=365)


@router.get("/passport/links")
def links(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"items": [passport_service.link_dict(x) for x in passport_service.list_links(db, current.id)]}


@router.post("/passport/links", status_code=201)
def create_link(body: LinkCreate, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    link, token = passport_service.create_link(db, current.id, label=body.label, expires_days=body.expires_days)
    # The token is shown once; only its hash is stored.
    return {**passport_service.link_dict(link), "token": token, "path": f"/passport/shared/{token}"}


@router.delete("/passport/links/{link_id}", status_code=204)
def revoke_link(link_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    passport_service.revoke_link(db, current.id, link_id)


# ---------------------------------------------------------------- public (no auth)


@router.get("/public/passport/shared/{token}")
def shared(token: str, request: Request, db: Session = Depends(get_db)):
    limit_by_ip(request, "passport:view", 60)
    return passport_service.view_by_token(db, token)


@router.get("/public/passport/{slug}")
def public(slug: str, request: Request, db: Session = Depends(get_db)):
    limit_by_ip(request, "passport:view", 60)
    return passport_service.view_public(db, slug)


@router.get("/public/passport/{slug}/preview")
def public_preview(slug: str, request: Request, db: Session = Depends(get_db)):
    # Called by the web server for every visitor, so many people can share one IP address here.
    limit_by_ip(request, "passport:preview", 600)
    return passport_service.preview_public(db, slug)
