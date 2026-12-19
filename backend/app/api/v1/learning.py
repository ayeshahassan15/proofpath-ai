from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.core.config import SUPPORTED_LANGUAGES
from app.core.exceptions import ValidationFailed
from app.core.rate_limit import hit
from app.database.session import get_db
from app.rag.store import search
from app.services import learning_service

router = APIRouter(tags=["learning"])


class GeneratePath(BaseModel):
    track: str | None = None
    weekly_hours: int | None = Field(default=None, ge=1, le=60)
    language: str | None = None


@router.post("/learning-paths", status_code=201)
def generate(body: GeneratePath, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.language and body.language not in SUPPORTED_LANGUAGES:
        raise ValidationFailed("Unsupported language")
    hit(f"plan:{current.id}", 10, 3600)
    path = learning_service.generate_path(db, current.id, track_slug=body.track, weekly_hours=body.weekly_hours,
                                          language=body.language)
    return learning_service.path_dict(db, learning_service.get_path(db, current.id, path.id))


@router.get("/learning-paths")
def list_paths(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"items": [{k: v for k, v in learning_service.path_dict(db, p).items() if k != "milestones"}
                      for p in learning_service.active_paths(db, current.id)]}


@router.get("/learning-paths/{path_id}")
def get_path(path_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return learning_service.path_dict(db, learning_service.get_path(db, current.id, path_id))


@router.post("/learning-paths/{path_id}/adapt")
def adapt_path(path_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    path = learning_service.get_path(db, current.id, path_id)
    changes = learning_service.adapt_path(db, path)
    db.commit()
    return {"changes": changes, "path": learning_service.path_dict(db, path)}


@router.delete("/learning-paths/{path_id}", status_code=204)
def delete_path(path_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.database.base import utcnow

    path = learning_service.get_path(db, current.id, path_id)
    path.deleted_at = utcnow()
    db.commit()


class MilestoneStatus(BaseModel):
    status: Literal["todo", "in_progress", "done"]


@router.patch("/learning-milestones/{milestone_id}")
def update_milestone(milestone_id: uuid.UUID, body: MilestoneStatus, current: CurrentUser = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    m = learning_service.set_milestone_status(db, current.id, milestone_id, body.status)
    return {"id": str(m.id), "status": m.status}


@router.get("/resources")
def resources(skill: str | None = None, track: str | None = None, language: str | None = None,
              q: str | None = Query(default=None, max_length=100), page: int = Query(1, ge=1),
              page_size: int = Query(30, ge=1, le=100), current: CurrentUser = Depends(get_current_user),
              db: Session = Depends(get_db)):
    return learning_service.list_resources(db, current.id, skill=skill, track=track, language=language, q=q,
                                           page=page, page_size=page_size)


@router.get("/resources/search")
def search_resources(q: str = Query(min_length=2, max_length=200), skill: str | None = None,
                     language: str | None = None, k: int = Query(5, ge=1, le=20),
                     current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    hits = search(db, q, user_id=current.id, skill=skill, language=language, k=k, doc_type="resource")
    return {"items": [{"resource_id": h.meta.get("resource_id"), "title": h.title, "url": h.url,
                       "language": h.language, "level": h.difficulty, "score": h.score,
                       "excerpt": h.text[:300]} for h in hits]}


class ResourceProgress(BaseModel):
    status: Literal["started", "completed"]
    rating: int | None = Field(default=None, ge=1, le=5)


@router.put("/resources/{resource_id}/progress")
def resource_progress(resource_id: uuid.UUID, body: ResourceProgress, current: CurrentUser = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    p = learning_service.set_resource_progress(db, current.id, resource_id, body.status, body.rating)
    return {"resource_id": str(resource_id), "status": p.status}
