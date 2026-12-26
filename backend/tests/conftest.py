"""Test fixtures. Tests run against a real PostgreSQL database (TEST_DATABASE_URL)."""

from __future__ import annotations

import os
import tempfile

os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://postgres@localhost:5432/proofpath_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["SECRET_KEY"] = "test-secret-key-for-unit-tests-only"
os.environ["RATE_LIMIT_AUTH"] = "10000"
os.environ["ENABLE_MOCK_LLM"] = "true"  # tests opt in; development servers default to labelled rule-based fallbacks
os.environ["RATE_LIMIT_AI"] = "10000"
os.environ.pop("GEMINI_PLAN", None)
os.environ["UPLOAD_DIR"] = os.path.join(tempfile.gettempdir(), "proofpath-test-uploads")
for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "REDIS_URL", "SMTP_HOST",
            "GITHUB_CLIENT_ID", "GITHUB_CLIENT_SECRET"):
    os.environ.pop(key, None)
os.environ.setdefault("SANDBOX_URL", "")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

import app.models  # noqa: E402,F401
from app.core import rate_limit  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import SessionLocal, get_engine  # noqa: E402
from app.llm import registry  # noqa: E402


@pytest.fixture(scope="session")
def engine():
    eng = get_engine()
    if os.environ.get("TEST_PGVECTOR") == "1":  # CI: exercise the native pgvector column and search path
        from sqlalchemy import text

        from app.database.session import detect_vector_backend

        with eng.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        assert detect_vector_backend(eng) == "pgvector"
    with eng.begin() as conn:
        Base.metadata.drop_all(conn)
        Base.metadata.create_all(conn)
    yield eng


@pytest.fixture(scope="session")
def seeded(engine):
    from app.seed.loader import seed_reference_data

    with SessionLocal() as db:
        seed_reference_data(db)
        db.commit()
    return True


USER_TABLES_KEEP = {
    "career_tracks", "occupations", "skills", "skill_categories", "skill_prerequisites", "career_required_skills",
    "challenge_templates", "learning_resources", "roles", "job_descriptions", "retrieval_documents",
    "document_chunks", "llm_providers", "prompt_versions", "application_settings",
}


@pytest.fixture(autouse=True)
def clean_db(engine, seeded):
    yield
    tables = [t.name for t in Base.metadata.sorted_tables if t.name not in USER_TABLES_KEEP]
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " CASCADE"))
        # user-private retrieval docs
        conn.execute(text("DELETE FROM retrieval_documents WHERE owner_user_id IS NOT NULL"))
        conn.execute(text("DELETE FROM challenges WHERE created_for_user_id IS NOT NULL"))
    # TRUNCATE ... CASCADE also empties tables that reference users (e.g. the knowledge base); restore it.
    with SessionLocal() as db:
        from app.models import RetrievalDocument
        from app.rag.store import index_resources

        if db.query(RetrievalDocument).count() == 0:
            index_resources(db)
            db.commit()
    rate_limit.reset_memory()
    registry.reset_providers()


@pytest.fixture
def db(engine):
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def mock_llm():
    provider = registry.get_provider("mock")
    provider.reset()
    return provider


class ApiClient:
    def __init__(self, client: TestClient):
        self.c = client
        self.csrf: str | None = None

    def _h(self, headers=None):
        h = dict(headers or {})
        if self.csrf:
            h["X-CSRF-Token"] = self.csrf
        return h

    def get(self, url, **kw):
        return self.c.get(url, headers=self._h(kw.pop("headers", None)), **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers=self._h(kw.pop("headers", None)), **kw)

    def put(self, url, **kw):
        return self.c.put(url, headers=self._h(kw.pop("headers", None)), **kw)

    def patch(self, url, **kw):
        return self.c.patch(url, headers=self._h(kw.pop("headers", None)), **kw)

    def delete(self, url, **kw):
        return self.c.delete(url, headers=self._h(kw.pop("headers", None)), **kw)

    def register(self, email="ada@example.com", password="Str0ng-Passw0rd!", name="Ada Learner"):
        r = self.post("/api/v1/auth/register", json={"name": name, "email": email, "password": password})
        assert r.status_code == 201, r.text
        self.csrf = r.json()["csrf_token"]
        return r.json()["user"]

    def onboard(self, track="data-analyst", **overrides):
        r = self.post("/api/v1/onboarding", json={
            "name": "Ada Learner", "country": "Pakistan", "education_level": "Bachelor's degree",
            "current_occupation": "Student", "career_objective": "Get a first job in tech",
            "experience_level": "beginner", "target_track": track, "learning_styles": ["hands_on"], **overrides,
        })
        assert r.status_code == 200, r.text
        return r.json()


@pytest.fixture
def app_instance(engine, seeded):
    from app.main import create_app

    return create_app()


@pytest.fixture
def client(app_instance):
    with TestClient(app_instance) as c:
        yield ApiClient(c)


@pytest.fixture
def make_client(app_instance):
    clients = []

    def _make():
        c = TestClient(app_instance)
        clients.append(c)
        return ApiClient(c)

    yield _make
    for c in clients:
        c.close()


@pytest.fixture
def sandbox(monkeypatch):
    """Route sandbox calls to the real sandbox service app (in-process TestClient, separate child processes)."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sandbox"))
    from sandbox_service.main import app as sandbox_app

    sb = TestClient(sandbox_app)

    def _post(path, payload):
        r = sb.post(path, json=payload)
        assert r.status_code == 200, r.text
        return r.json()

    monkeypatch.setattr("app.sandbox.client._post", _post)
    return sb
