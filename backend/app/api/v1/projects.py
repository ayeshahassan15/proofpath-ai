from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user, require_role
from app.core.rate_limit import hit
from app.database.session import get_db
from app.services import project_service

router = APIRouter(tags=["projects"])


class GenerateProject(BaseModel):
    track: str | None = None
    focus_skills: list[str] | None = Field(default=None, max_length=6)
    use_ai: bool = True


@router.post("/projects", status_code=201)
def generate(body: GenerateProject, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    hit(f"project:{current.id}", 10, 3600)
    p = project_service.generate_project(db, current.id, track_slug=body.track, focus_skills=body.focus_skills,
                                         use_ai=body.use_ai)
    return project_service.project_dict(db, project_service.get_project(db, current.id, p.id), detail=True)


@router.get("/projects")
def list_projects(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"items": [project_service.project_dict(db, p) for p in project_service.list_projects(db, current.id)]}


@router.get("/projects/{project_id}")
def get_project(project_id: uuid.UUID, current: CurrentUser = Depends(get_current_user),
                db: Session = Depends(get_db)):
    return project_service.project_dict(db, project_service.get_project(db, current.id, project_id), detail=True)


class UpdateProject(BaseModel):
    repo_url: str | None = Field(default=None, max_length=500)
    status: Literal["active", "archived"] | None = None


@router.patch("/projects/{project_id}")
def update_project(project_id: uuid.UUID, body: UpdateProject, current: CurrentUser = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    p = project_service.update_project(db, current.id, project_id, repo_url=body.repo_url, status=body.status)
    return project_service.project_dict(db, p)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: uuid.UUID, current: CurrentUser = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    project_service.delete_project(db, current.id, project_id)


class Submission(BaseModel):
    notes: str = Field(default="", max_length=20_000)
    links: list[str] = Field(default_factory=list, max_length=5)
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=3)


@router.post("/project-milestones/{milestone_id}/submissions", status_code=201)
def submit(milestone_id: uuid.UUID, body: Submission, current: CurrentUser = Depends(get_current_user),
           db: Session = Depends(get_db)):
    hit(f"project-submit:{current.id}", 20, 3600)
    sub = project_service.submit_milestone(db, current.id, milestone_id, notes=body.notes, links=body.links,
                                           document_ids=body.document_ids)
    m = sub.milestone
    return {"submission": project_service.submission_dict(sub), "milestone_status": m.status,
            "project_status": m.project.status}


@router.get("/reviews/project-submissions")
def pending(current: CurrentUser = Depends(require_role("reviewer", "admin")), db: Session = Depends(get_db)):
    return {"items": project_service.pending_reviews(db)}


class Review(BaseModel):
    scores: dict[str, float]
    comment: str = Field(min_length=5, max_length=5000)


@router.post("/reviews/project-submissions/{submission_id}")
def review(submission_id: uuid.UUID, body: Review, current: CurrentUser = Depends(require_role("reviewer", "admin")),
           db: Session = Depends(get_db)):
    sub = project_service.review_submission(db, current.id, submission_id, scores=body.scores, comment=body.comment)
    return project_service.submission_dict(sub)
