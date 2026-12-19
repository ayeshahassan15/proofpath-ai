"""LangGraph workflow definitions.

Each workflow: typed state, traced nodes, conditional routing, Postgres checkpointing, retry policy and (for
resume intake) a human-approval interrupt. Business rules and scoring stay in services, outside the LLM.
"""

from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents import profile_agent, verification_agent
from app.agents.runtime import NODE_RETRY, get_checkpointer, llm_structured, traced
from app.agents.state import ResumeIntakeState
from app.core.exceptions import AIProviderNotConfigured
from app.database.session import session_scope
from app.llm.base import LLMError
from app.ml.skill_matching import matcher_from_db

# ============================================================== resume intake


@traced("extract")
def _resume_extract(state: ResumeIntakeState) -> dict:
    lines = state["lines"]
    try:
        result, usage = llm_structured(
            state, "resume_extraction", profile_agent.ExtractedProfile, system=profile_agent.SYSTEM,
            user=profile_agent.build_user_prompt(lines), prompt_version=profile_agent.PROMPT_VERSION,
        )
        return {"extraction": result.value.model_dump(), "extractor": result.generated_by, **usage}
    except (AIProviderNotConfigured, LLMError) as exc:
        with session_scope() as db:
            matcher = matcher_from_db(db)
        profile = profile_agent.rule_based_extract(lines, matcher)
        return {"extraction": profile.model_dump(), "extractor": "rule-based",
                "errors": [f"AI extraction unavailable ({type(exc).__name__}); used rule-based extractor"]}


@traced("verify")
def _resume_verify(state: ResumeIntakeState) -> dict:
    with session_scope() as db:
        matcher = matcher_from_db(db)
    result = verification_agent.verify_profile_extraction(state["extraction"], state["lines"], matcher)
    return {"extraction": result["extraction"], "verification": {"issues": result["issues"]}}


@traced("await_review")
def _resume_review(state: ResumeIntakeState) -> dict:
    # Human approval: nothing touches the profile until the user reviews and approves.
    decision = interrupt({"type": "review_extraction", "extraction": state["extraction"]})
    return {"review": decision}


@traced("finalize")
def _resume_finalize(state: ResumeIntakeState) -> dict:
    review = state.get("review") or {}
    return {"applied": {"approved": bool(review.get("approved")), "items": review.get("items", {})}}


@lru_cache
def resume_intake_graph():
    g = StateGraph(ResumeIntakeState)
    g.add_node("extract", _resume_extract, retry_policy=NODE_RETRY)
    g.add_node("verify", _resume_verify)
    g.add_node("await_review", _resume_review)
    g.add_node("finalize", _resume_finalize)
    g.add_edge(START, "extract")
    g.add_edge("extract", "verify")
    g.add_edge("verify", "await_review")
    g.add_edge("await_review", "finalize")
    g.add_edge("finalize", END)
    return g.compile(checkpointer=get_checkpointer())
