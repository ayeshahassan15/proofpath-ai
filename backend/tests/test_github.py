import base64

import httpx
import pytest

from app.integrations import github as gh

REPO = {"id": 101, "full_name": "ada/sales-api", "html_url": "https://github.com/ada/sales-api",
        "description": "Sales API", "private": False, "fork": False, "language": "Python",
        "pushed_at": "2026-11-01T10:00:00Z", "default_branch": "main"}
PRIVATE = {**REPO, "id": 102, "full_name": "ada/secret", "html_url": "https://github.com/ada/secret", "private": True}


def b64(text):
    return base64.b64encode(text.encode()).decode()


def handler(request: httpx.Request) -> httpx.Response:
    assert request.headers["Authorization"] == "Bearer ghp_testtoken_1234567890abcdef"
    p = request.url.path
    if p == "/user":
        return httpx.Response(200, json={"id": 7, "login": "ada"})
    if p == "/user/repos":
        return httpx.Response(200, json=[REPO, PRIVATE])
    if p == "/repos/ada/sales-api":
        return httpx.Response(200, json=REPO)
    if p.endswith("/languages"):
        return httpx.Response(200, json={"Python": 9000, "Dockerfile": 1000})
    if p.endswith("/readme"):
        return httpx.Response(200, json={"content": b64("# Sales API\n" + "word " * 120)})
    if "/git/trees/" in p:
        tree = ["app/main.py", "tests/test_api.py", "requirements.txt", "Dockerfile", ".github/workflows/ci.yml"]
        return httpx.Response(200, json={"tree": [{"path": t, "type": "blob"} for t in tree]})
    if p.endswith("/contents/requirements.txt"):
        return httpx.Response(200, json={"content": b64("fastapi==0.110\npytest\n# comment\n"), "size": 30})
    if p.endswith("/commits"):
        return httpx.Response(200, json=[{"sha": str(i)} for i in range(6)])
    if p.endswith("/contributors"):
        return httpx.Response(200, json=[{"login": "ada", "contributions": 30}])
    return httpx.Response(404, json={})


@pytest.fixture
def github_mock(monkeypatch):
    monkeypatch.setattr(gh, "TRANSPORT", httpx.MockTransport(handler))


def connect(client):
    client.register()
    client.post("/api/v1/onboarding", json={"target_track": "python-backend-developer", "experience_level": "beginner"})
    r = client.post("/api/v1/github/token", json={"token": "ghp_testtoken_1234567890abcdef"})
    assert r.status_code == 200, r.text
    return r


def test_status_and_oauth_not_configured(client):
    client.register()
    s = client.get("/api/v1/github/status").json()
    assert s == {**s, "connected": False, "oauth_configured": False}
    r = client.post("/api/v1/github/oauth/start", json={})
    assert r.status_code == 503 and r.json()["error"]["code"] == "github_not_configured"


def test_token_stored_encrypted(client, db, github_mock):
    from app.models import GithubConnection

    connect(client)
    c = db.query(GithubConnection).one()
    assert c.login == "ada" and "ghp_" not in c.access_token_encrypted


def test_sync_skips_private_unless_allowed(client, github_mock):
    connect(client)
    client.post("/api/v1/github/sync")
    names = [r["full_name"] for r in client.get("/api/v1/github/repos").json()["items"]]
    assert names == ["ada/sales-api"]


def test_analyze_adds_supporting_evidence_only(client, github_mock):
    connect(client)
    client.post("/api/v1/github/sync")
    repo = client.get("/api/v1/github/repos").json()["items"][0]
    r = client.post(f"/api/v1/github/repos/{repo['id']}/analyze")
    assert r.status_code == 200, r.text
    report = r.json()["report"]
    found = {s["skill"] for s in report["skills"]}
    assert {"python", "fastapi", "testing", "docker"} <= found
    assert report["evidence_strength"] == "moderate"
    assert "No repository code was executed." in report["limitations"]
    skills = {s["skill"]["slug"]: s for s in client.get("/api/v1/me/skills").json()["items"]}
    assert skills["fastapi"]["status"] == "evidence_submitted"  # never "demonstrated" from a repo alone
    # Re-analysis replaces evidence instead of duplicating it.
    client.post(f"/api/v1/github/repos/{repo['id']}/analyze")
    detail = client.get("/api/v1/me/skills/fastapi").json()
    assert len([e for e in detail["evidence"] if e["source_type"] == "github_repo"]) == 1


def test_disconnect_removes_token_repos_and_evidence(client, db, github_mock):
    from app.models import GithubConnection, GithubRepository

    connect(client)
    client.post("/api/v1/github/sync")
    repo = client.get("/api/v1/github/repos").json()["items"][0]
    client.post(f"/api/v1/github/repos/{repo['id']}/analyze")
    assert client.delete("/api/v1/github/connection").status_code == 204
    db.expire_all()
    assert db.query(GithubConnection).count() == 0 and db.query(GithubRepository).count() == 0
    skills = {s["skill"]["slug"]: s for s in client.get("/api/v1/me/skills").json()["items"]}
    assert skills.get("fastapi", {"status": "not_assessed"})["status"] in ("not_assessed", "self_reported")


def test_oauth_state_is_bound_and_signed():
    st = gh.sign_state("user-1", True)
    assert gh.verify_state(st)["u"] == "user-1"
    from app.core.exceptions import ValidationFailed

    with pytest.raises(ValidationFailed):
        gh.verify_state(st[:-2] + "xx")
