from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, get_current_user
from app.core.config import get_settings
from app.core.exceptions import ValidationFailed
from app.core.rate_limit import hit
from app.database.session import get_db
from app.models import UserDocument
from app.services import document_service, resume_service

router = APIRouter(tags=["documents"])

DOC_KINDS = {"resume", "certificate", "project_doc", "submission", "other"}


def doc_dict(d: UserDocument) -> dict:
    return {"id": str(d.id), "kind": d.kind, "filename": d.filename, "mime_type": d.mime_type,
            "size_bytes": d.size_bytes, "status": d.status, "created_at": d.created_at.isoformat()}


@router.post("/documents", status_code=201)
async def upload_document(request: Request, file: UploadFile = File(...), kind: str = Form("other"),
                          current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    if kind not in DOC_KINDS:
        raise ValidationFailed("Invalid document kind")
    hit(f"upload:{current.id}", 30)
    doc = await document_service.save_upload(db, current.id, file, kind)
    db.commit()
    return doc_dict(doc)


@router.get("/documents")
def list_documents(kind: str | None = None, current: CurrentUser = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    q = select(UserDocument).where(UserDocument.user_id == current.id, UserDocument.deleted_at.is_(None))
    if kind:
        q = q.where(UserDocument.kind == kind)
    return {"items": [doc_dict(d) for d in db.scalars(q.order_by(UserDocument.created_at.desc()))]}


@router.get("/documents/{doc_id}/download")
def download_document(doc_id: uuid.UUID, current: CurrentUser = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    doc = document_service.get_user_document(db, current.id, doc_id)
    from app.services import storage

    return Response(storage.read(doc.storage_path), media_type=doc.mime_type,
                    headers={"Content-Disposition": f'attachment; filename="{doc.filename}"',
                             "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    document_service.delete_document(db, current.id, doc_id)
    db.commit()


@router.post("/resume", status_code=201)
async def upload_resume(file: UploadFile = File(...), current: CurrentUser = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    hit(f"ai:{current.id}", get_settings().rate_limit_ai)
    doc = await document_service.save_upload(db, current.id, file, "resume", {".pdf", ".docx", ".txt", ".md"})
    db.commit()
    return resume_service.analyse_resume(db, current.id, doc)


@router.get("/resume/latest")
def latest_resume(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = resume_service.latest_resume(db, current.id)
    if doc is None:
        return {"document": None}
    return {"document": resume_service.resume_payload(doc), "analysis": resume_service.resume_analysis(doc)}


@router.get("/resume/{doc_id}")
def get_resume(doc_id: uuid.UUID, current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = document_service.get_user_document(db, current.id, doc_id)
    return {"document": resume_service.resume_payload(doc), "analysis": resume_service.resume_analysis(doc)}


@router.post("/resume/{doc_id}/review")
def review_resume(doc_id: uuid.UUID, body: resume_service.ReviewDecision,
                  current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = document_service.get_user_document(db, current.id, doc_id)
    return resume_service.apply_review(db, current.id, doc, body)
