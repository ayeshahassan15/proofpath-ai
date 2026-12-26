from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.llm.base import LLMServerError, LLMTimeout
from app.llm.mock_provider import MockProvider
from app.llm.registry import DEFAULT_MODELS, GEMINI_BACKUPS, set_provider
from app.services import interview_service

QUESTIONS = {"questions": [
    {"question": f"Question {i}?", "kind": "technical", "skill": "sql", "looks_for": [f"secret point {i}"]}
    for i in range(1, 6)]}
REVIEW = {"summary": "A solid practice run.", "next_steps": ["Practise joins"], "reviews": [
    {"number": i, "score": s, "good": "Clear", "improve": "Add an example", "better_answer": "For example..."}
    for i, s in enumerate([1.0, 0.5, 0.5, 0.0, 1.4], start=1)]}


@pytest.fixture
def learner(client):
    client.register()
    r = client.patch("/api/v1/profile", json={"target_track": "data-analyst"})
    assert r.status_code == 200, r.text
    return client


def _start(c, mock_llm):
    mock_llm.queue.append(QUESTIONS)
    r = c.post("/api/v1/interviews", json={"language": "en"})
    assert r.status_code == 201, r.text
    return r.json()


def _answer_all(c, iv):
    for n in range(1, 6):
        r = c.post(f"/api/v1/interviews/{iv['id']}/answers", json={"number": n, "text": f"My answer {n}, me@mail.com"})
        assert r.status_code == 200, r.text
    return r.json()


def test_full_interview_is_scored_in_python_and_adds_no_evidence(learner, mock_llm):
    iv = _start(learner, mock_llm)
    assert len(iv["questions"]) == 5 and "secret point" not in str(iv)
    assert _answer_all(learner, iv)["status"] == "answered"
    mock_llm.queue.append(REVIEW)
    done = learner.post(f"/api/v1/interviews/{iv['id']}/review").json()
    assert done["status"] == "completed"
    assert done["score"] == pytest.approx(0.6)  # 1.4 is capped at 1.0
    assert "me@mail.com" not in str(mock_llm.calls[-1])  # emails are masked before they reach the AI
    calls = len(mock_llm.calls)
    assert learner.post(f"/api/v1/interviews/{iv['id']}/review").json()["score"] == done["score"]
    assert len(mock_llm.calls) == calls  # a finished interview is not scored (or paid for) twice
    listed = learner.get("/api/v1/interviews").json()
    assert listed["ai"]["available"] and listed["items"][0]["score"] == done["score"]
    skills = learner.get("/api/v1/me/export").json()["tables"]
    assert "skill_evidence" not in skills and "secret point" not in str(skills["interview_sessions"])


def test_answers_go_in_order_and_only_once(learner, mock_llm):
    iv = _start(learner, mock_llm)
    url = f"/api/v1/interviews/{iv['id']}"
    assert learner.post(f"{url}/answers", json={"number": 2, "text": "skipping"}).status_code == 409
    assert learner.post(f"{url}/answers", json={"number": 1, "text": "first"}).status_code == 200
    assert learner.post(f"{url}/answers", json={"number": 1, "text": "again"}).status_code == 409
    assert learner.post(f"{url}/review").status_code == 409


@pytest.mark.parametrize("bad", [LLMServerError("down"), {**REVIEW, "reviews": REVIEW["reviews"][:4]}])
def test_failed_review_keeps_the_answers(learner, mock_llm, bad):
    iv = _start(learner, mock_llm)
    _answer_all(learner, iv)
    mock_llm.queue.extend([bad] * 3 if isinstance(bad, Exception) else [bad])
    url = f"/api/v1/interviews/{iv['id']}"
    assert learner.post(f"{url}/review").status_code == 503
    saved = learner.get(url).json()
    assert saved["status"] == "answered" and len(saved["answers"]) == 5
    mock_llm.queue.clear()
    mock_llm.queue.append(REVIEW)
    assert learner.post(f"{url}/review").json()["status"] == "completed"


def test_daily_limit_survives_deleting(learner, mock_llm, monkeypatch):
    monkeypatch.setattr(interview_service, "DAILY_LIMIT", 1)
    iv = _start(learner, mock_llm)
    assert learner.delete(f"/api/v1/interviews/{iv['id']}").status_code == 204
    assert learner.post("/api/v1/interviews", json={}).status_code == 429


def test_needs_ai_and_target_job(client, monkeypatch):
    client.register()
    assert client.post("/api/v1/interviews", json={}).status_code == 422
    monkeypatch.setattr("app.llm.service.routes_for", lambda task: [])
    assert client.get("/api/v1/interviews").json()["ai"]["available"] is False
    assert client.post("/api/v1/interviews", json={}).status_code == 503


def test_other_people_cannot_see_an_interview(client, mock_llm, learner):
    iv = _start(learner, mock_llm)
    learner.post("/api/v1/auth/logout")
    client.register(email="other@example.com")
    assert client.get(f"/api/v1/interviews/{iv['id']}").status_code == 404


def test_another_gemini_model_takes_over(client, monkeypatch, learner):
    """The first model hangs, the second is overloaded, the third answers. No model is tried twice."""
    monkeypatch.setattr(get_settings(), "google_api_key", "test-key")
    p, tried = MockProvider(), []
    answer = p.generate

    def generate(request, model, timeout):
        tried.append((model, timeout))
        if len(tried) < 3:
            raise [LLMTimeout, LLMServerError][len(tried) - 1]("busy", provider="gemini")
        return answer(request, model, timeout)

    p.name, p.is_mock, p.generate = "gemini", False, generate
    p.queue.append(QUESTIONS)
    set_provider("gemini", p)
    learner.patch("/api/v1/profile", json={"country": "Pakistan"})
    r = learner.post("/api/v1/interviews", json={"language": "en"})
    assert r.status_code == 201, r.text
    assert [m for m, _ in tried] == [DEFAULT_MODELS["gemini"]["standard"], *GEMINI_BACKUPS]
    assert r.json()["generated_by"] == f"gemini:{GEMINI_BACKUPS[-1]}"
    assert all(t <= get_settings().llm_switch_seconds for _, t in tried[:2])


def test_answers_have_a_total_time_limit(client, monkeypatch, learner):
    """Vercel's proxy gives up after 120 seconds, so no new try starts once the time is used up."""
    monkeypatch.setattr(get_settings(), "google_api_key", "test-key")
    monkeypatch.setattr(get_settings(), "llm_total_seconds", 5)
    p = MockProvider()
    p.name, p.is_mock = "gemini", False
    set_provider("gemini", p)
    learner.patch("/api/v1/profile", json={"country": "Pakistan"})
    assert learner.post("/api/v1/interviews", json={"language": "en"}).status_code == 503
    assert p.calls == []


def test_gemini_adapter_request_and_errors():
    from google.genai import errors

    from app.llm.base import LLMAuthError, LLMRequest, Message
    from app.llm.gemini_provider import THINKING_HEADROOM, GeminiProvider

    p = GeminiProvider()
    cfg = p._config(LLMRequest(system="s", messages=[Message("user", "u")], max_tokens=100, json_schema={}), 5)
    assert cfg.max_output_tokens == 100 + THINKING_HEADROOM and cfg.temperature is None
    assert cfg.response_mime_type == "application/json"
    body = {"error": {"code": 400, "message": "API key not valid.", "details": [{"reason": "API_KEY_INVALID"}]}}
    assert isinstance(p._map_error(errors.ClientError(400, body)), LLMAuthError)
    gone = p._map_error(errors.ClientError(402, {"error": {"code": 402, "message": "no credit"}}))
    assert gone.status == 402 and not gone.retryable
    assert not any("2.5" in m for m in DEFAULT_MODELS["gemini"].values())  # refused for new keys
