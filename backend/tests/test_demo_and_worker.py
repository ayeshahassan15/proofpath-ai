from sqlalchemy import select

from app.models import BackgroundJob


def test_demo_login_disabled_by_default(client):
    assert client.post("/api/v1/auth/demo").status_code == 404


def test_demo_seed_uses_real_flows_and_is_restricted(client, db, monkeypatch):
    monkeypatch.setattr("app.core.config.Settings.mock_llm_allowed", property(lambda self: False))
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "demo_mode", True)
    from app.services.demo_service import seed_demo

    seed_demo(db)
    r = client.post("/api/v1/auth/demo")
    assert r.status_code == 200, r.text
    client.csrf = r.json()["csrf_token"]
    assert r.json()["user"]["is_demo"] is True
    hist = client.get("/api/v1/assessments/history").json()
    scores = [i["score"] for i in hist["items"]]
    assert len(scores) >= 2 and scores.count(0.0) == 1 and scores.count(1.0) == len(scores) - 1  # really graded
    assert client.get("/api/v1/learning-paths").json()["items"]
    # demo accounts cannot delete the account or connect external services
    assert client.post("/api/v1/me/delete-account", json={"password": "x", "confirm": "DELETE"}).status_code == 403
    assert client.post("/api/v1/github/token", json={"token": "x" * 30}).status_code == 403


def test_worker_runs_and_retries(db):
    from app.workers import queue

    calls = {"n": 0}

    @queue.handler("flaky")
    def flaky(session, payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return {"ok": True}

    job = queue.enqueue(db, "flaky", {})
    db.commit()
    assert queue.run_one(db)
    db.refresh(job)
    assert job.status == "queued" and job.attempts == 1 and "boom" in job.error
    job.run_after = None
    db.commit()
    assert queue.run_one(db)
    db.refresh(job)
    assert job.status == "succeeded" and job.result == {"ok": True}
    queue.enqueue(db, "reindex_resources")
    db.commit()
    queue.run_one(db)
    last = db.scalar(select(BackgroundJob).where(BackgroundJob.kind == "reindex_resources"))
    assert last.status == "succeeded" and last.result["indexed"] > 40
