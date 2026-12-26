from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.core.config import SUPPORTED_LANGUAGES, get_settings
from app.core.exceptions import ValidationFailed
from app.core.rate_limit import hit
from app.database.session import get_db
from app.services import interview_service

router = APIRouter(prefix="/interviews", tags=["interviews"])


class StartRequest(BaseModel):
    language: str = "en"


class AnswerRequest(BaseModel):
    number: int = Field(ge=1, le=20)
    text: str = Field(min_length=2, max_length=5000)


@router.get("")
def overview(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return interview_service.overview(db, current.id)


@router.post("", status_code=201)
def start(body: StartRequest, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.language not in SUPPORTED_LANGUAGES:
        raise ValidationFailed("Unsupported language")
    hit(f"ai:{current.id}", get_settings().rate_limit_ai)
    return interview_service.view(interview_service.start(db, current.id, body.language))


@router.get("/{interview_id}")
def get(interview_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return interview_service.view(interview_service.get(db, current.id, interview_id))


@router.post("/{interview_id}/answers")
def answer(interview_id: uuid.UUID, body: AnswerRequest, current: CurrentUser = Depends(get_current_user),
           db: Session = Depends(get_db)):
    if len(body.text.strip()) < 2:
        raise ValidationFailed("Write your answer before submitting")
    return interview_service.view(interview_service.answer(db, current.id, interview_id, body.number, body.text))


@router.post("/{interview_id}/review")
def review(interview_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    hit(f"ai:{current.id}", get_settings().rate_limit_ai)
    return interview_service.view(interview_service.review(db, current.id, interview_id))


@router.delete("/{interview_id}", status_code=204)
def delete(interview_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    interview_service.delete(db, current.id, interview_id)
