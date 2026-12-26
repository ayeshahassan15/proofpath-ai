from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import AgentWorkflow, LLMUsageLog, ProfileItem, UserSkill

RESUME = (Path(__file__).parent.parent / "evaluation/data/resumes/sample_data_analyst.txt").read_bytes()


def onboard(client, track="data-analyst"):
    return client.onboard(track, existing_skills=[{"slug": "excel", "level": 2}], weekly_hours=6)


def test_careers_public(client):
    r = client.get("/api/v1/careers")
    slugs = {t["slug"] for t in r.json()["items"]}
    assert slugs == {"data-analyst", "python-backend-developer", "junior-ml-engineer"}
    d = client.get("/api/v1/careers/data-analyst").json()
    assert any(s["slug"] == "sql" and s["is_core"] for s in d["skills"])
    assert all(1 <= s["target_level"] <= 4 for s in d["skills"])


def test_onboarding_creates_profile_and_self_reported_skill(client):
    client.register()
    data = onboard(client)
    assert data["user"]["onboarding_completed"] is True
    assert data["profile"]["target_track_slug"] == "data-analyst"
    skills = client.get("/api/v1/me/skills").json()["items"]
    excel = next(s for s in skills if s["skill"]["slug"] == "excel")
    assert excel["status"] == "self_reported"


@pytest.mark.parametrize("field,empty", [
    ("name", "  "), ("country", ""), ("education_level", "  "), ("current_occupation", ""),
    ("career_objective", " \n "), ("learning_styles", []),
])
def test_onboarding_refuses_empty_required_answers(client, field, empty):
    client.register()
    body = {"name": "Ada", "country": "Pakistan", "education_level": "Bachelor's degree", "current_occupation": "Student",
            "career_objective": "Get a first job", "target_track": "data-analyst", "learning_styles": ["video"]}
    assert client.post("/api/v1/onboarding", json={**body, field: empty}).status_code == 422
    missing = {k: v for k, v in body.items() if k != field}
    assert client.post("/api/v1/onboarding", json=missing).status_code == 422
    assert client.get("/api/v1/auth/session").json()["user"]["onboarding_completed"] is False


def test_onboarding_accepts_a_learner_with_no_skills_yet(client):
    client.register()
    data = client.onboard(experience_level="none", existing_skills=[], country="  Pakistan ")
    assert data["user"]["onboarding_completed"] is True
    assert data["profile"]["country"] == "Pakistan"


def test_gap_analysis_is_deterministic_and_explained(client):
    client.register()
    onboard(client)
    g = client.get("/api/v1/gap-analysis").json()
    r = g["readiness"]
    assert 0 <= r["overall"] <= 1
    assert "readiness" in r["formula"]
    excel = next(s for s in r["skills"] if s["slug"] == "excel")
    assert excel["evidence_weight"] == 0.10
    assert g["learning_sequence"]
    assert "not an employer" in g["disclaimer"]
    # repeated calls give identical numbers
    assert client.get("/api/v1/gap-analysis").json()["readiness"]["overall"] == r["overall"]


def test_resume_rule_based_extraction_and_review(client, db, monkeypatch):
    # No AI provider configured and mock disabled -> rule-based extractor is used and labelled.
    monkeypatch.setattr("app.core.config.Settings.mock_llm_allowed", property(lambda self: False))
    client.register()
    onboard(client)
    r = client.post("/api/v1/resume", files={"file": ("resume.txt", RESUME, "text/plain")})
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["meta"]["extractor"] == "rule-based"
    slugs = {s.get("taxonomy_slug") for s in data["extraction"]["skills"]}
    assert {"python", "sql", "excel", "power-bi", "pandas"} <= slugs
    # every kept skill cites a real line
    for s in data["extraction"]["skills"]:
        assert all(ref in data["line_index"] for ref in s["source_refs"])
    # nothing applied before review
    assert db.scalar(select(ProfileItem)) is None
    wf = db.scalar(select(AgentWorkflow))
    assert wf.status == "interrupted"

    review = {"approved": True,
              "skills": [{"taxonomy_slug": "sql", "level": 2, "source_refs": ["L6"]}],
              "items": [{"kind": "experience", "title": "Sales Operations Intern", "organization": "Northwind Traders",
                         "source_refs": ["L9"]}]}
    r = client.post(f"/api/v1/resume/{data['document_id']}/review", json=review)
    assert r.status_code == 200, r.text
    assert r.json() == {"applied": True, "skills": 1, "items": 1}
    db.expire_all()
    sql = db.scalar(select(UserSkill).join(UserSkill.skill).where(UserSkill.skill.has(slug="sql")))
    assert sql.status == "self_reported"  # resume never verifies a skill
    item = db.scalar(select(ProfileItem))
    assert item.source == "resume" and "Northwind" in item.source_excerpt
    assert db.get(AgentWorkflow, wf.id).status == "completed"
    # cannot review twice
    assert client.post(f"/api/v1/resume/{data['document_id']}/review", json=review).status_code == 422


def test_resume_with_mock_llm_drops_unsupported_claims(client, db, mock_llm):
    client.register()
    mock_llm.queue.append({
        "headline": "Analyst",
        "skills": [
            {"name": "SQL", "evidence_quote": "Wrote SQL queries to reconcile", "source_refs": ["L11"]},
            {"name": "Kubernetes", "evidence_quote": "Managed Kubernetes clusters", "source_refs": ["L11"]},
            {"name": "Python", "evidence_quote": "Python", "source_refs": ["L999"]},
        ],
        "experience": [], "education": [], "projects": [], "certifications": [],
        "missing_information": [],
    })
    r = client.post("/api/v1/resume", files={"file": ("resume.txt", RESUME, "text/plain")})
    assert r.status_code == 201, r.text
    data = r.json()
    names = [s["name"] for s in data["extraction"]["skills"]]
    assert names == ["SQL"]
    assert any("Kubernetes" in i for i in data["meta"]["issues"])
    assert data["meta"]["extractor"] == "mock:mock-1"
    log = db.scalar(select(LLMUsageLog))
    assert log.is_mock and log.task == "resume_extraction" and log.structured_valid
    # PII is masked before reaching the provider
    sent = mock_llm.calls[0].messages[0].content
    assert "sara.malik@example.org" not in sent and "[email]" in sent


def test_upload_rejects_spoofed_files(client):
    client.register()
    r = client.post("/api/v1/resume", files={"file": ("resume.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")})
    assert r.status_code == 422
    r = client.post("/api/v1/documents", files={"file": ("x.exe", b"MZ", "application/octet-stream")},
                    data={"kind": "other"})
    assert r.status_code == 422


def test_profile_items_crud_and_certificate_evidence(client):
    client.register()
    onboard(client)
    r = client.post("/api/v1/profile/items", json={"kind": "certificate", "title": "SQL Basics",
                                                   "organization": "Example Academy", "skills": ["sql"]})
    assert r.status_code == 201
    sql = client.get("/api/v1/me/skills/sql").json()
    assert sql["status"] == "evidence_submitted"
    assert sql["evidence"][0]["strength"] == "supporting"
    item_id = r.json()["id"]
    assert client.delete(f"/api/v1/profile/items/{item_id}").status_code == 204
    assert client.get("/api/v1/profile/items").json() == []
