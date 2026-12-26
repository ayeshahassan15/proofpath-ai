from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user, require_non_demo
from app.core.config import SUPPORTED_LANGUAGES, get_settings
from app.core.exceptions import ValidationFailed
from app.core.rate_limit import hit
from app.database.session import get_db
from app.llm.service import ai_status
from app.services import dashboard_service, notification_service, privacy_service, strategist_service

router = APIRouter(tags=["me"])


@router.get("/dashboard")
def dashboard(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return dashboard_service.dashboard(db, current.id)


@router.get("/notifications")
def notifications(unread_only: bool = False, current: CurrentUser = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    return notification_service.list_for(db, current.id, unread_only=unread_only)


@router.post("/notifications/read-all", status_code=204)
def read_all(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    notification_service.mark_read(db, current.id)


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_one(notification_id: uuid.UUID, current: CurrentUser = Depends(get_current_user),
             db: Session = Depends(get_db)):
    notification_service.mark_read(db, current.id, notification_id)


@router.get("/me/export")
def export(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    hit(f"export:{current.id}", 5, 3600)
    data = privacy_service.export_user_data(db, current.id)
    return Response(json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="proofpath-export.json"'})


class DeleteAccount(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    confirm: str = Field(description="Type DELETE to confirm")


@router.post("/me/delete-account", status_code=204)
def delete_account(body: DeleteAccount, response: Response, current: CurrentUser = Depends(require_non_demo),
                   db: Session = Depends(get_db)):
    if body.confirm != "DELETE":
        raise ValidationFailed("Type DELETE to confirm account deletion")
    privacy_service.delete_account(db, current.id, body.password)
    s = get_settings()
    response.delete_cookie(s.session_cookie_name, path="/")
    response.delete_cookie(s.csrf_cookie_name, path="/")


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    language: str | None = None


@router.post("/ai/strategist")
def strategist(body: Ask, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.language and body.language not in SUPPORTED_LANGUAGES:
        raise ValidationFailed("Unsupported language")
    hit(f"strategist:{current.id}", 20, 3600)
    return strategist_service.ask(db, current.id, body.question, body.language)


@router.get("/ai/status")
def ai_availability(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return ai_status(db, current.id)


@router.get("/ai/gap-explanation")
def gap_explanation(language: str | None = None, current: CurrentUser = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if language and language not in SUPPORTED_LANGUAGES:
        raise ValidationFailed("Unsupported language")
    hit(f"gap-explain:{current.id}", 20, 3600)
    return strategist_service.explain_gap(db, current.id, language)
