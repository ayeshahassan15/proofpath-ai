"""Google's free plan: no uploads to Gemini, and no Gemini for people it may not serve."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.exceptions import AIProviderNotConfigured
from app.llm import free_plan, registry
from app.llm.mock_provider import MockProvider
from app.llm.service import CallContext, complete_structured

EEA_UK_CH = ("Austria Belgium Bulgaria Croatia Cyprus Czechia Denmark Estonia Finland France Germany Greece Hungary "
             "Iceland Ireland Italy Latvia Liechtenstein Lithuania Luxembourg Malta Netherlands Norway Poland Portugal "
             "Romania Slovakia Slovenia Spain Sweden Switzerland").split() + ["United Kingdom"]


class Out(BaseModel):
    ok: bool


@pytest.fixture
def gemini(monkeypatch):
    """A stand-in registered under the name gemini, so the real routing and limits apply."""
    monkeypatch.setattr(get_settings(), "google_api_key", "test-key")
    p = MockProvider()
    p.name, p.is_mock = "gemini", False
    registry.set_provider("gemini", p)
    return p


def _country(client, country):
    assert client.patch("/api/v1/profile", json={"country": country}).status_code == 200


def test_served_list_matches_the_countries_in_the_form():
    ts = (Path(__file__).parents[2] / "frontend/src/lib/countries.ts").read_text(encoding="utf-8")
    form = set(re.findall(r'[A-Z]{2}: "([^"]+)"', ts))
    served = {" ".join(n.split()) for n in free_plan.SERVED_COUNTRIES.split(";")}
    assert served <= form and set(EEA_UK_CH) <= form
    assert not served & set(EEA_UK_CH)
    assert {"Pakistan", "India", "United States"} <= served


@pytest.mark.parametrize(("country", "reason"), [
    ("Pakistan", None), ("  pakistan ", None), ("Germany", "country"), ("United Kingdom", "country"),
    ("Switzerland", "country"), ("London", "country"), (None, "no_country")])
def test_country_limit(client, db, gemini, country, reason):
    user = client.register()
    if country:
        _country(client, country)
    status = client.get("/api/v1/ai/status").json()
    assert status == {"available": reason is None, "reason": reason, "free_plan": reason is None}
    ctx = CallContext(task="career_strategist", user_id=uuid.UUID(user["id"]))
    gemini.queue.append({"ok": True})
    if reason:
        with pytest.raises(AIProviderNotConfigured):
            complete_structured(db, ctx, Out, system="s", user="u")
        assert gemini.calls == []
    else:
        assert complete_structured(db, ctx, Out, system="s", user="u").value.ok


def test_resume_never_reaches_gemini_on_the_free_plan(client, gemini):
    client.register()
    _country(client, "Pakistan")
    cv = b"Jane Doe\nSkills\nPython, SQL\nExperience\nAnalyst at Acme 2020 - 2022\n"
    r = client.post("/api/v1/resume", files={"file": ("cv.txt", cv, "text/plain")})
    assert r.status_code in (200, 201), r.text
    assert gemini.calls == []


def test_attached_file_is_not_sent(db, gemini):
    ctx = CallContext(task="assessment_feedback", has_upload=True)
    with pytest.raises(AIProviderNotConfigured):
        complete_structured(db, ctx, Out, system="s", user="cv text")
    assert gemini.calls == []


def test_paid_plan_lifts_the_limits(client, db, gemini, monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_plan", "paid")
    user = client.register()
    _country(client, "Germany")
    assert client.get("/api/v1/ai/status").json() == {"available": True, "reason": None, "free_plan": False}
    gemini.queue.append({"ok": True})
    ctx = CallContext(task="resume_extraction", user_id=uuid.UUID(user["id"]), has_upload=True)
    assert complete_structured(db, ctx, Out, system="s", user="u").value.ok
