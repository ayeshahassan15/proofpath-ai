"""Serverless (Vercel) adaptations: storage backends, Vercel Sandbox routing, the cron job endpoint, config."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import get_settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings_env(monkeypatch):
    def _set(**env):
        for k, v in env.items():
            if v is None:
                monkeypatch.delenv(k, raising=False)
            else:
                monkeypatch.setenv(k, v)
        get_settings.cache_clear()
        return get_settings()

    yield _set
    get_settings.cache_clear()


def test_backends_resolve_from_environment(settings_env):
    s = settings_env(VERCEL=None, BLOB_READ_WRITE_TOKEN=None, BLOB_STORE_ID=None)
    assert (s.resolved_sandbox_backend, s.resolved_storage_backend) == ("service", "local")
    s = settings_env(VERCEL="1", BLOB_READ_WRITE_TOKEN="x")
    assert (s.resolved_sandbox_backend, s.resolved_storage_backend) == ("vercel", "blob")
    assert s.upload_limit_mb == 4  # Vercel request body limit is 4.5 MB
    s = settings_env(SANDBOX_BACKEND="service", STORAGE_BACKEND="local")
    assert (s.resolved_sandbox_backend, s.resolved_storage_backend) == ("service", "local")


def test_production_on_vercel_requires_blob(settings_env):
    s = settings_env(VERCEL="1", BLOB_READ_WRITE_TOKEN=None, BLOB_STORE_ID=None, ENVIRONMENT="production",
                     TOKEN_ENCRYPTION_KEY="x" * 44, SECRET_KEY="y" * 40, SANDBOX_BACKEND=None)
    assert any("Blob" in p for p in s.validate_for_production())


class FakeBlob:
    def __init__(self):
        self.store: dict[str, bytes] = {}

    def put_blob(self, pathname, body, *, access, content_type=None, add_random_suffix=False, **_):
        assert access == "private"
        name = pathname + ("-r4nd" if add_random_suffix else "")
        self.store[name] = bytes(body)
        return SimpleNamespace(pathname=name, url=f"https://blob.invalid/{name}")

    def get_blob(self, pathname, *, access):
        assert access == "private"
        return SimpleNamespace(body=self.store[pathname])

    def delete_blob(self, pathname, **_):
        self.store.pop(pathname, None)


@pytest.fixture
def fake_blob(monkeypatch, settings_env):
    import vercel.blob

    fake = FakeBlob()
    monkeypatch.setattr(vercel.blob, "sync", fake, raising=False)
    monkeypatch.setitem(__import__("sys").modules, "vercel.blob.sync", fake)
    settings_env(STORAGE_BACKEND="blob")
    return fake


def test_blob_storage_round_trip(fake_blob):
    from app.services import storage

    path = storage.save("u1/doc.txt", b"hello", "text/plain")
    assert path == "blob:uploads/u1/doc.txt"
    assert storage.read(path) == b"hello"
    assert storage.suffix(path) == ".txt"
    storage.delete(path)
    assert fake_blob.store == {}


def test_resume_upload_and_download_use_blob(client, fake_blob):
    client.register()
    r = client.post("/api/v1/documents", files={"file": ("notes.txt", b"Python and SQL\n", "text/plain")},
                    data={"kind": "other"})
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    assert list(fake_blob.store) == [next(iter(fake_blob.store))] and len(fake_blob.store) == 1
    d = client.get(f"/api/v1/documents/{doc_id}/download")
    assert d.status_code == 200 and d.content == b"Python and SQL\n"
    assert d.headers["cache-control"] == "private, no-store"
    assert client.delete(f"/api/v1/documents/{doc_id}").status_code == 204
    assert fake_blob.store == {}


def test_vercel_sandbox_backend_is_used_and_limits_inputs(monkeypatch, settings_env):
    from app.core.exceptions import ServiceUnavailableError
    from app.sandbox import client as sc

    settings_env(SANDBOX_BACKEND="vercel")
    calls = []
    monkeypatch.setattr("app.sandbox.vercel_runner.execute",
                        lambda kind, payload, timeout, files=None: calls.append((kind, timeout)) or {"status": "completed"})
    monkeypatch.setattr(sc, "_post", lambda *a: pytest.fail("HTTP sandbox must not be called"))
    assert sc.run_python("print(1)", [], timeout=99)["status"] == "completed"
    assert sc.run_sql("select 1", "")["status"] == "completed"
    assert calls[0] == ("python", 30.0) and calls[1][0] == "sql"
    with pytest.raises(ServiceUnavailableError):
        sc.run_python("x" * 50_001, [])
    assert sc.sandbox_health().startswith("configured: Vercel Sandbox")


def test_harness_copy_matches_sandbox_service():
    a = (ROOT / "app" / "sandbox" / "harness.py").read_bytes()
    b = (ROOT.parent / "sandbox" / "sandbox_service" / "harness.py").read_bytes()
    assert a.replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n")


def test_cron_endpoint_requires_secret(client, settings_env):
    assert client.get("/api/internal/jobs/run").status_code == 404  # disabled without CRON_SECRET
    settings_env(CRON_SECRET="s" * 32)
    assert client.get("/api/internal/jobs/run").status_code == 401
    assert client.get("/api/internal/jobs/run", headers={"Authorization": "Bearer wrong"}).status_code == 401
    r = client.get("/api/internal/jobs/run", headers={"Authorization": "Bearer " + "s" * 32})
    assert r.status_code == 200, r.text
    assert set(r.json()["queued"]) == {"adapt_learning_paths", "cleanup_expired_sessions"} and r.json()["ran"] == 2
    # idempotent within a day
    r = client.get("/api/internal/jobs/run", headers={"Authorization": "Bearer " + "s" * 32})
    assert r.json() == {"queued": [], "ran": 0}


def test_deploy_config_is_consistent():
    req = sorted(ln.strip() for ln in (ROOT / "requirements.txt").read_text().splitlines()
                 if ln.strip() and not ln.startswith("#"))
    py = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert sorted(py["project"]["dependencies"]) == req
    assert py["tool"]["vercel"]["entrypoint"] == "app.main:app"
    assert not any(r.lower().startswith(("scikit-learn", "scipy")) for r in req)
    cfg = json.loads((ROOT / "vercel.json").read_text())
    assert cfg["functions"]["app/main.py"]["maxDuration"] <= 300  # Hobby maximum
    assert all(c["path"] == "/api/internal/jobs/run" and c["schedule"].startswith("0 ") for c in cfg["crons"])


def test_preview_builds_leave_the_database_alone(monkeypatch):
    import vercel_build

    monkeypatch.setenv("DATABASE_URL", "postgresql://live")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setattr(vercel_build.subprocess, "run", lambda *a, **k: pytest.fail("touched the database"))
    assert vercel_build.main() == 0
