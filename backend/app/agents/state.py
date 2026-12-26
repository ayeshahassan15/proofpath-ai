"""Typed LangGraph state schemas. Reducers accumulate traces, tokens and cost across nodes."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class BaseState(TypedDict, total=False):
    workflow_id: str
    user_id: str | None
    language: str
    has_upload: bool  # the content includes text from an uploaded file
    trace: Annotated[list[dict], operator.add]
    tokens_in: Annotated[int, operator.add]
    tokens_out: Annotated[int, operator.add]
    cost_usd: Annotated[float, operator.add]
    retries: Annotated[int, operator.add]
    models_used: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]


class ResumeIntakeState(BaseState, total=False):
    document_id: str
    lines: list[list[str]]  # [[ref, text], ...]
    extraction: dict  # ExtractedProfile as dict
    extractor: str  # "<provider>:<model>" or "rule-based"
    verification: dict
    review: dict  # user-approved payload returned at resume
    applied: dict


class ChallengeState(BaseState, total=False):
    skill: dict
    valid_skills: list[str]
    skill_slug: str
    track_slug: str | None
    difficulty: int
    preferred_type: str | None
    history: list[dict]  # minimal assessment history (scores, types), no PII
    template_examples: list[dict]
    candidate: dict
    validation: dict
    attempts: int
    final_spec: dict
    source: str


class EvaluationState(BaseState, total=False):
    challenge: dict  # learner-visible + rubric + key points (no PII)
    submission: dict
    deterministic: dict
    feedback: dict
    verified: bool


class PlanState(BaseState, total=False):
    track: dict
    gaps: list[dict]
    sequence: list[str]
    skills: dict[str, dict]
    weekly_hours: int
    learning_styles: list[str]
    objective: str | None
    resources: dict[str, list[dict]]
    challenges: dict[str, list[dict]]
    plan: dict
    verification: dict


class ProjectState(BaseState, total=False):
    track: dict
    gap_skills: list[str]
    valid_skills: list[str]
    resources: dict[str, dict]
    templates: list[dict]
    candidate: dict
    project: dict
    source: str
    verification: dict


class StrategistState(BaseState, total=False):
    question: str
    context_text: str
    gap: dict | None
    plan: dict | None
    skills: dict[str, str]
    valid_refs: list[str]
    raw_answer: dict
    answer: dict
    verification: dict


Any_ = Any
