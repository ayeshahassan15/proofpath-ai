"""Upload validation, storage and text extraction for user documents."""

from __future__ import annotations

import hashlib
import io
import re
import uuid
import zipfile
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationFailed
from app.database.base import utcnow
from app.models import UserDocument

ALLOWED = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".csv": "text/csv",
    ".py": "text/x-python",
    ".sql": "text/x-sql",
    ".ipynb": "application/x-ipynb+json",
}
TEXT_KINDS = {".txt", ".md", ".csv", ".py", ".sql", ".ipynb"}
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _sniff(ext: str, head: bytes) -> bool:
    """Magic-byte validation so a renamed executable cannot pose as a document."""
    if ext == ".pdf":
        return head.startswith(b"%PDF-")
    if ext == ".docx":
        return head.startswith(b"PK\x03\x04")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext in TEXT_KINDS:
        if b"\x00" in head:
            return False
        try:
            head.decode("utf-8")
        except UnicodeDecodeError:
            # may be cut mid-character; accept if the prefix decodes with a small tail trimmed
            try:
                head[:-4].decode("utf-8")
            except UnicodeDecodeError:
                return False
        return True
    return False


def _validate_docx(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            if "word/document.xml" not in names:
                raise ValidationFailed("The file is not a valid Word document")
            if any(n.endswith((".bin", ".exe", ".dll")) or n.startswith("word/vbaProject") for n in names):
                raise ValidationFailed("Documents with macros or embedded binaries are not accepted")
            total = sum(i.file_size for i in z.infolist())
            if total > 50 * 1024 * 1024:
                raise ValidationFailed("Document expands to an unsafe size")
    except zipfile.BadZipFile as exc:
        raise ValidationFailed("The file is not a valid Word document") from exc


async def save_upload(db: Session, user_id: uuid.UUID, upload: UploadFile, kind: str,
                      allowed_exts: set[str] | None = None) -> UserDocument:
    settings = get_settings()
    filename = upload.filename or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED or (allowed_exts and ext not in allowed_exts):
        raise ValidationFailed(f"File type {ext or '(none)'} is not allowed")
    limit = settings.max_upload_mb * 1024 * 1024
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise ValidationFailed(f"File is larger than {settings.max_upload_mb} MB")
    if not data:
        raise ValidationFailed("File is empty")
    if not _sniff(ext, data[:2048]):
        raise ValidationFailed("File content does not match its extension")
    if ext == ".docx":
        _validate_docx(data)
    digest = hashlib.sha256(data).hexdigest()
    doc_id = uuid.uuid4()
    folder = Path(settings.upload_dir) / str(user_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{doc_id}{ext}"
    path.write_bytes(data)
    safe_name = _SAFE.sub("_", Path(filename).name)[:200]
    doc = UserDocument(id=doc_id, user_id=user_id, kind=kind, filename=safe_name, mime_type=ALLOWED[ext],
                       size_bytes=len(data), storage_path=str(path), sha256=digest, status="uploaded")
    db.add(doc)
    db.flush()
    return doc


def extract_text(doc: UserDocument) -> str:
    path = Path(doc.storage_path)
    ext = path.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        if len(reader.pages) > 30:
            raise ValidationFailed("PDF has too many pages for a resume (max 30)")
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    elif ext == ".docx":
        import docx

        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        text = "\n".join(parts)
    elif ext in TEXT_KINDS:
        text = path.read_text(encoding="utf-8", errors="replace")
    else:
        raise ValidationFailed("Text cannot be extracted from this file type")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:60_000]


def numbered_lines(text: str) -> list[tuple[str, str]]:
    """Split text into referencable lines: [("L1", "..."), ...]. Used for source attribution."""
    lines = [ln.strip() for ln in text.splitlines()]
    return [(f"L{i + 1}", ln) for i, ln in enumerate(lines) if ln]


def get_user_document(db: Session, user_id: uuid.UUID, doc_id: uuid.UUID) -> UserDocument:
    doc = db.get(UserDocument, doc_id)
    if doc is None or doc.user_id != user_id or doc.deleted_at is not None:
        raise NotFoundError("Document not found")
    return doc


def delete_document(db: Session, user_id: uuid.UUID, doc_id: uuid.UUID) -> None:
    doc = get_user_document(db, user_id, doc_id)
    try:
        Path(doc.storage_path).unlink(missing_ok=True)
    except OSError:
        pass
    doc.deleted_at = utcnow()
    doc.extracted_text = None
    doc.extraction = None
    db.flush()
