"""Engine and session management."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.base import VECTOR_STATE

logger = get_logger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_init_lock = threading.Lock()


def get_engine() -> Engine:
    # Requests run in threads: without the lock, a second request during start-up could see a half-built state.
    if _engine is None:
        with _init_lock:
            if _engine is None:
                _init_engine()
    assert _engine is not None
    return _engine


def _init_engine() -> None:
    global _engine, _SessionLocal
    settings = get_settings()
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if settings.database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    elif settings.on_vercel:
        # Serverless: few connections per instance, and no server-side prepared statements so the
        # database's transaction-mode connection pooler (e.g. Neon's "-pooler" host) works.
        kwargs.update(pool_size=2, max_overflow=3, pool_recycle=300,
                      connect_args={"prepare_threshold": None})
    else:
        kwargs.update(pool_size=10, max_overflow=10)
    engine = create_engine(settings.database_url, **kwargs)
    VECTOR_STATE["dim"] = settings.embedding_dim
    detect_vector_backend(engine)
    _SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    _engine = engine  # last: other threads treat a non-None engine as "ready"


def reset_engine() -> None:
    """Used by tests that switch databases."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def detect_vector_backend(engine: Engine) -> str:
    backend = "json"
    if engine.dialect.name == "postgresql":
        try:
            with engine.connect() as conn:
                installed = conn.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")).first()
                if installed:
                    backend = "pgvector"
        except Exception:  # pragma: no cover - DB not reachable yet
            logger.warning("Could not detect pgvector; using JSON embeddings")
    VECTOR_STATE["backend"] = backend
    return backend


def SessionLocal() -> Session:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
