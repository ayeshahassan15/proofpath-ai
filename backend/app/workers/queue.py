"""Small Postgres-backed job queue (background_jobs table). Claims use FOR UPDATE SKIP LOCKED so several workers
can run safely. Retries with exponential backoff up to max_attempts. Run: python -m app.workers.run"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.base import utcnow
from app.database.session import SessionLocal
from app.models import BackgroundJob

logger = get_logger(__name__)
HANDLERS: dict[str, Callable[[Session, dict], dict]] = {}


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn

    return deco


def enqueue(db: Session, kind: str, payload: dict | None = None, user_id: uuid.UUID | None = None,
            delay_seconds: int = 0) -> BackgroundJob:
    job = BackgroundJob(kind=kind, payload=payload or {}, user_id=user_id,
                        run_after=utcnow() + timedelta(seconds=delay_seconds) if delay_seconds else None)
    db.add(job)
    db.flush()
    return job


def claim(db: Session) -> BackgroundJob | None:
    q = (select(BackgroundJob).where(BackgroundJob.status == "queued",
                                     or_(BackgroundJob.run_after.is_(None), BackgroundJob.run_after <= utcnow()))
         .order_by(BackgroundJob.created_at).limit(1))
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        q = q.with_for_update(skip_locked=True)
    job = db.scalar(q)
    if job:
        job.status, job.started_at, job.attempts = "running", utcnow(), job.attempts + 1
        db.commit()
    return job


def run_one(db: Session) -> bool:
    job = claim(db)
    if job is None:
        return False
    fn = HANDLERS.get(job.kind)
    try:
        if fn is None:
            raise LookupError(f"No handler for job kind '{job.kind}'")
        job.result = fn(db, job.payload) or {}
        job.status, job.error = "succeeded", None
    except Exception as exc:
        db.rollback()
        job = db.get(BackgroundJob, job.id)
        job.error = f"{type(exc).__name__}: {str(exc)[:500]}"
        if job.attempts < job.max_attempts:
            job.status, job.run_after = "queued", utcnow() + timedelta(seconds=30 * 2 ** job.attempts)
        else:
            job.status = "failed"
        logger.warning("job %s (%s) failed: %s", job.id, job.kind, type(exc).__name__)
    job.finished_at = utcnow()
    db.commit()
    return True


@handler("reindex_resources")
def _reindex(db: Session, payload: dict) -> dict:
    from app.rag.store import index_resources

    return {"indexed": index_resources(db)}


@handler("adapt_learning_paths")
def _adapt_all(db: Session, payload: dict) -> dict:
    from app.models import LearningPath
    from app.services.learning_service import adapt_path

    n = 0
    for path in db.scalars(select(LearningPath).where(LearningPath.status == "active",
                                                      LearningPath.deleted_at.is_(None))):
        n += bool(adapt_path(db, path))
    return {"adapted": n}


@handler("cleanup_expired_sessions")
def _cleanup(db: Session, payload: dict) -> dict:
    from sqlalchemy import delete

    from app.models import AuthToken, UserSession

    now = utcnow()
    a = db.execute(delete(UserSession).where(UserSession.expires_at < now)).rowcount
    b = db.execute(delete(AuthToken).where(AuthToken.expires_at < now)).rowcount
    return {"sessions": a, "tokens": b}


DAILY_KINDS = ("adapt_learning_paths", "cleanup_expired_sessions")


def enqueue_daily_if_due(db: Session) -> list[str]:
    """Queue each daily housekeeping job unless one was queued in the last 23 hours (idempotent)."""
    since = utcnow() - timedelta(hours=23)
    queued = []
    for kind in DAILY_KINDS:
        recent = db.scalar(select(BackgroundJob.id).where(BackgroundJob.kind == kind,
                                                          BackgroundJob.created_at >= since).limit(1))
        if recent is None:
            enqueue(db, kind)
            queued.append(kind)
    db.commit()
    return queued


def run_due(max_seconds: float = 240.0, max_jobs: int = 50) -> dict:
    """Serverless replacement for the always-on worker: called by a scheduled request (Vercel Cron)."""
    start = time.monotonic()
    with SessionLocal() as db:
        queued = enqueue_daily_if_due(db)
        ran = 0
        while ran < max_jobs and time.monotonic() - start < max_seconds and run_one(db):
            ran += 1
    return {"queued": queued, "ran": ran}


def loop(poll_seconds: float = 2.0, max_jobs: int | None = None) -> None:
    done = 0
    last_daily = 0.0
    while max_jobs is None or done < max_jobs:
        with SessionLocal() as db:
            if time.time() - last_daily > 24 * 3600:  # daily housekeeping
                for kind in ("adapt_learning_paths", "cleanup_expired_sessions"):
                    enqueue(db, kind)
                db.commit()
                last_daily = time.time()
            worked = run_one(db)
        if worked:
            done += 1
        else:
            time.sleep(poll_seconds)
