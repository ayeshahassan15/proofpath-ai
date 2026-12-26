"""Provider registry, model catalogue, pricing and task routing policy."""

from __future__ import annotations

import json
from dataclasses import dataclass

from app.core.config import get_settings
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import LLMProvider
from app.llm.gemini_provider import GeminiProvider
from app.llm.mock_provider import MockProvider
from app.llm.openai_provider import OpenAIProvider

# Default models per provider and tier. Override with LLM_ROUTING (JSON) or admin settings.
# Model ids change often; verify them against each provider's model list before production use.
DEFAULT_MODELS: dict[str, dict[str, str]] = {
    "anthropic": {"economy": "claude-haiku-5-5", "standard": "claude-sonnet-5-5", "strong": "claude-sonnet-5-5"},
    "openai": {"economy": "gpt-5.4-mini", "standard": "gpt-5.4", "strong": "gpt-5.5"},
    # The 2.5 models only answer projects that already used them, so a new key needs the 3.x models.
    "gemini": {"economy": "gemini-3.5-flash-lite", "standard": "gemini-4-hydrogen", "strong": "gemini-4-hydrogen"},
    "mock": {"economy": "mock-1", "standard": "mock-1", "strong": "mock-1"},
}

# Google's models are often overloaded one at a time (503, or no answer for a minute), so other models take over.
GEMINI_BACKUPS = ["gemini-3.5-flash-lite", "gemini-3.6-flash"]

# USD per million tokens (input, output). Sources, checked 2026-12-19:
#  - Anthropic: platform.claude.com/docs/en/about-claude/pricing
#  - OpenAI: openai.com/api/pricing
#  - Gemini: aistudio.google.com/docs/pricing (checked 2026-12-26). gemini-3.6-flash is listed at the price that
#    starts on 2027-01-01; it is half that until then. On Google's free plan nothing is charged.
PRICING: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-opus-5-5": (4.0, 20.0),
    "gpt-5.5": (5.0, 30.0),
    "gpt-5.4": (2.5, 15.0),
    "gpt-5.4-mini": (0.75, 4.5),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.6-flash": (1.50, 7.50),
    "gemini-4-hydrogen": (1.50, 7.50),
    "mock-1": (0.0, 0.0),
}

# Task → tier. Routing policies, not claims about provider capability.
TASK_TIERS: dict[str, str] = {
    "resume_extraction": "economy",
    "evidence_analysis": "economy",
    "challenge_generation": "standard",
    "assessment_feedback": "strong",
    "learning_plan": "standard",
    "learning_explanation": "standard",
    "portfolio_project": "standard",
    "career_strategist": "strong",
    "interview_questions": "standard",
    "interview_feedback": "strong",
    "verification": "economy",
    "provider_test": "economy",
}

_PROVIDERS: dict[str, LLMProvider] = {}


def get_provider(name: str) -> LLMProvider:
    if name not in _PROVIDERS:
        cls = {"openai": OpenAIProvider, "anthropic": AnthropicProvider, "gemini": GeminiProvider,
               "mock": MockProvider}[name]
        _PROVIDERS[name] = cls()
    return _PROVIDERS[name]


def set_provider(name: str, provider: LLMProvider) -> None:
    """Test hook."""
    _PROVIDERS[name] = provider


def reset_providers() -> None:
    _PROVIDERS.clear()


def real_provider_names() -> list[str]:
    return ["anthropic", "openai", "gemini"]


def configured_real_providers() -> list[str]:
    return [n for n in real_provider_names() if get_provider(n).configured()]


def provider_status() -> dict[str, str]:
    s = get_settings()
    out = {n: ("configured" if get_provider(n).configured() else "missing_api_key") for n in real_provider_names()}
    out["mock"] = "enabled (development/test only)" if s.mock_llm_allowed else "disabled"
    return out


@dataclass
class Route:
    provider: str
    model: str


def _overrides() -> dict:
    raw = get_settings().llm_routing
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def routes_for(task: str) -> list[Route]:
    """Ordered candidates for a task: preferred provider first, then other configured providers as fallback,
    then the mock provider (development/test only)."""
    s = get_settings()
    tier = TASK_TIERS.get(task, "standard")
    overrides = _overrides().get(task)
    routes: list[Route] = []
    if isinstance(overrides, list):
        for o in overrides:
            if get_provider(o["provider"]).configured():
                routes.append(Route(o["provider"], o["model"]))
    order = configured_real_providers()
    preferred = s.llm_default_provider
    if preferred in order:
        order.remove(preferred)
        order.insert(0, preferred)
    for name in order:
        r = Route(name, DEFAULT_MODELS[name][tier])
        if r not in routes:
            routes.append(r)
    if "gemini" in order:
        routes += [r for m in GEMINI_BACKUPS if (r := Route("gemini", m)) not in routes]
    if not routes and s.mock_llm_allowed:
        routes.append(Route("mock", "mock-1"))
    return routes


def verification_route(primary: Route) -> Route | None:
    """Independent verification: prefer a different provider than the one that produced the output."""
    for name in configured_real_providers():
        if name != primary.provider:
            return Route(name, DEFAULT_MODELS[name][TASK_TIERS["verification"]])
    return None


def estimate_cost(model: str, tokens_in: int, tokens_out: int) -> tuple[float, bool]:
    price = PRICING.get(model)
    if price is None:
        return 0.0, False
    return (tokens_in * price[0] + tokens_out * price[1]) / 1_000_000, True
