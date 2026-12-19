from sqlalchemy import select

from app.agents.planner_agent import adapt, draft_plan
from app.models import LearningResource, User, UserRole


def setup_user(client, track="data-analyst", hours=6):
    client.register()
    r = client.post("/api/v1/onboarding", json={"target_track": track, "experience_level": "beginner",
                                                "weekly_hours": hours})
    assert r.status_code in (200, 201), r.text


def no_ai(monkeypatch):
    monkeypatch.setattr("app.core.config.Settings.mock_llm_allowed", property(lambda self: False))


# ------------------------------------------------------------------ RAG


def test_resource_search_returns_only_catalogue_urls(client, db):
    setup_user(client)
    hits = client.get("/api/v1/resources/search", params={"q": "group by aggregate queries", "skill": "sql"}).json()
    assert hits["items"], "expected curated SQL resources"
    urls = {r.url for r in db.scalars(select(LearningResource))}
    assert all(h["url"] in urls for h in hits["items"])


def test_private_documents_are_isolated(db, seeded):
    import uuid

    from app.rag.store import ingest, search

    a, b = uuid.uuid4(), uuid.uuid4()
    for uid, email in ((a, "a@example.com"), (b, "b@example.com")):
        db.add(User(id=uid, email=email, name="x", password_hash="x"))
    db.flush()
    ingest(db, source="notes", source_key="note:1", title="Secret note", text="quarterly zebra migration plan",
           owner_user_id=a, doc_type="note")
    db.flush()
    assert search(db, "zebra migration", user_id=a, doc_type="note")
    assert not search(db, "zebra migration", user_id=b, doc_type="note")
    assert not search(db, "zebra migration", user_id=None, doc_type="note")
    db.rollback()


# ------------------------------------------------------------------ planner (unit)


def gap(slug, sev="high", status="not_assessed", target=2, imp=1.0, weak=()):
    return {"slug": slug, "gap_severity": sev, "status": status, "target_level": target, "importance": imp,
            "weak_prerequisites": list(weak)}


def test_draft_plan_orders_and_schedules():
    plan = draft_plan(track={"slug": "t", "name": "Data Analyst"},
                      gaps=[gap("python", "critical"), gap("pandas", "high", weak=["python"]), gap("x", "none")],
                      sequence=["python", "pandas", "x"],
                      skills={"python": {"name": "Python", "description": "d", "criteria": []},
                              "pandas": {"name": "pandas", "description": "d", "criteria": []}},
                      resources={"python": [{"id": "r1", "minutes": 60, "type": "docs", "score": 0.5}]},
                      challenges={"pandas": [{"id": "c1", "title": "T", "difficulty": 2}]}, weekly_hours=5,
                      styles=["reading"])
    ms = plan["milestones"]
    assert [m["skill_slugs"][0] for m in ms] == ["python", "pandas"]
    assert ms[1]["prerequisites"] == ["python"]
    assert ms[0]["resource_ids"] == ["r1"] and ms[1]["exercises"][0]["challenge_id"] == "c1"
    assert ms[0]["target_week"] == 1 and ms[1]["target_week"] >= 2  # 5h/week, first milestone takes > 4h
    assert plan["summary"]["total_hours"] == round(sum(m["estimated_hours"] for m in ms), 1)


def test_adapt_rules():
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    ms = [{"position": 1, "status": "in_progress", "skill_slugs": ["python"], "prerequisites": [],
           "estimated_hours": 4.0, "target_week": 1, "adaptation_note": None},
          {"position": 2, "status": "todo", "skill_slugs": ["pandas"], "prerequisites": ["python"],
           "estimated_hours": 4.0, "target_week": 2, "adaptation_note": None},
          {"position": 3, "status": "todo", "skill_slugs": ["sql"], "prerequisites": [],
           "estimated_hours": 4.0, "target_week": 3, "adaptation_note": None}]
    status = {"python": {"status": "demonstrated", "best_score": 0.9, "attempts": 1},
              "pandas": {"status": "partially_demonstrated", "best_score": 0.3, "attempts": 2},
              "sql": {"status": "demonstrated", "best_score": 0.85, "attempts": 1}}
    out, changes = adapt(ms, status, now - timedelta(days=21), now, 4)
    assert out[0]["status"] == "done" and "Checkpoint passed" in out[0]["adaptation_note"]
    assert out[1]["estimated_hours"] == 6.0 and out[1]["adaptation_note"].startswith("Extra practice")
    assert out[2]["status"] == "done" and "skipped ahead" in out[2]["adaptation_note"]
    assert out[1]["target_week"] == 4  # behind schedule -> rescheduled from the current week
    assert {c["change"] for c in changes} == {"completed", "extra_practice", "rescheduled"}


# ------------------------------------------------------------------ learning paths (API)


def test_generate_learning_path_without_ai(client, monkeypatch):
    no_ai(monkeypatch)
    setup_user(client)
    r = client.post("/api/v1/learning-paths", json={})
    assert r.status_code == 201, r.text
    path = r.json()
    assert path["generated_by"] == "planner-rules"
    assert path["milestones"], "a beginner has gaps, so the plan has milestones"
    first = path["milestones"][0]
    assert first["checkpoint"]["type"] == "assessment"
    for m in path["milestones"]:
        for res in m["resources"]:
            assert res["url"].startswith("https://")
    # A second plan archives the first one
    client.post("/api/v1/learning-paths", json={"weekly_hours": 10})
    items = client.get("/api/v1/learning-paths").json()["items"]
    assert [i["status"] for i in items] == ["active", "archived"]


def test_mock_personalisation_cannot_inject_resources(client, mock_llm):
    setup_user(client)

    def handler(req):
        import re

        positions = [int(p) for p in re.findall(r"Milestone (\d+) —", req.messages[0].content)]
        return {"rationale": "Because.", "milestones": [
            {"position": p, "title": f"Step {p}", "objective": "Do it.", "resource_ids": ["not-a-real-id"]}
            for p in positions]}

    mock_llm.handlers["PlanPersonalisation"] = handler
    path = client.post("/api/v1/learning-paths", json={}).json()
    assert path["generated_by"].startswith("planner-rules+mock")
    assert path["milestones"][0]["title"] == "Step 1"
    assert all(r["id"] != "not-a-real-id" for m in path["milestones"] for r in m["resources"])
    assert any("unknown resource" in i for i in path["rationale"]["verification"]["issues"])


def test_milestone_status_and_resource_progress(client, monkeypatch):
    no_ai(monkeypatch)
    setup_user(client)
    path = client.post("/api/v1/learning-paths", json={}).json()
    m = path["milestones"][0]
    assert client.patch(f"/api/v1/learning-milestones/{m['id']}", json={"status": "in_progress"}).status_code == 200
    if m["resources"]:
        rid = m["resources"][0]["id"]
        assert client.put(f"/api/v1/resources/{rid}/progress", json={"status": "completed"}).status_code == 200
        again = client.get(f"/api/v1/learning-paths/{path['id']}").json()
        assert again["milestones"][0]["resources"][0]["progress"] == "completed"


def test_other_user_cannot_read_path(client, make_client, monkeypatch):
    no_ai(monkeypatch)
    setup_user(client)
    path = client.post("/api/v1/learning-paths", json={}).json()
    other = make_client()
    other.register(email="eve@example.com")
    assert other.get(f"/api/v1/learning-paths/{path['id']}").status_code == 404


# ------------------------------------------------------------------ portfolio projects


def test_project_from_template_and_review_flow(client, make_client, db, monkeypatch):
    no_ai(monkeypatch)
    setup_user(client, track="python-backend-developer")
    r = client.post("/api/v1/projects", json={"use_ai": True})
    assert r.status_code == 201, r.text
    proj = r.json()
    assert proj["generated_by"].startswith("template:")
    m = proj["milestones"][0]
    assert abs(sum(c["weight"] for c in m["rubric"]) - 1) < 1e-6
    # too little to evaluate
    bad = client.post(f"/api/v1/project-milestones/{m['id']}/submissions", json={"notes": "done"})
    assert bad.status_code == 422
    sub = client.post(f"/api/v1/project-milestones/{m['id']}/submissions", json={
        "notes": "I designed the resources and endpoints and wrote the models with constraints. " * 3,
        "links": ["https://github.com/example/task-api"]}).json()
    # no AI provider -> waits for a human reviewer, no invented score
    assert sub["submission"]["status"] == "awaiting_review" and sub["submission"]["score"] is None

    reviewer = make_client()
    reviewer.register(email="rev@example.com")
    assert reviewer.get("/api/v1/reviews/project-submissions").status_code == 403
    user = db.scalar(select(User).where(User.email == "rev@example.com"))
    from app.models import Role

    db.add(UserRole(user_id=user.id, role_id=db.scalar(select(Role.id).where(Role.name == "reviewer"))))
    db.commit()
    pending = reviewer.get("/api/v1/reviews/project-submissions").json()["items"]
    assert len(pending) == 1
    scores = {c["criterion"]: 0.9 for c in pending[0]["milestone"]["rubric"]}
    rv = reviewer.post(f"/api/v1/reviews/project-submissions/{pending[0]['id']}",
                       json={"scores": scores, "comment": "Solid design."})
    assert rv.status_code == 200, rv.text
    detail = client.get(f"/api/v1/projects/{proj['id']}").json()
    assert detail["milestones"][0]["status"] == "accepted"
    skills = {s["skill"]["slug"]: s["status"] for s in client.get("/api/v1/me/skills").json()["items"]}
    assert skills["rest-apis"] == "independently_reviewed"


def test_project_ai_evaluation_score_computed_and_capped(client, mock_llm):
    setup_user(client, track="python-backend-developer")
    proj = client.post("/api/v1/projects", json={"use_ai": False}).json()
    m = proj["milestones"][0]
    mock_llm.handlers["MilestoneEvaluation"] = lambda req: {
        "criteria": [{"criterion": c["criterion"], "score": 1.0, "justification": "ok"} for c in m["rubric"]],
        "acceptance_met": [], "acceptance_missing": [], "strengths": ["x"], "improvements": ["y"],
        "summary": "Good", "confidence": 0.9}
    sub = client.post(f"/api/v1/project-milestones/{m['id']}/submissions",
                      json={"notes": "I designed the resources, the endpoints, the status codes and the database "
                                          "schema with keys and constraints for projects and tasks."}).json()
    ev = sub["submission"]["evaluation"]
    # No link/file -> technical quality capped at 0.3; <40 words -> communication capped at 0.4
    assert sub["submission"]["score"] == round(0.5 * 1 + 0.3 * 0.3 + 0.2 * 0.4, 4)
    assert ev["evaluator"] == "mock:mock-1" and ev["is_mock"] is True
    assert sub["milestone_status"] == "needs_work"
