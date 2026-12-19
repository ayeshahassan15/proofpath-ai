"""LangGraph workflow definitions.

Each workflow: typed state, traced nodes, conditional routing, Postgres checkpointing, retry policy and (for
resume intake) a human-approval interrupt. Business rules and scoring stay in services, outside the LLM.
"""

from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents import planner_agent, profile_agent, project_agent, strategist_agent, verification_agent
from app.agents.runtime import NODE_RETRY, get_checkpointer, llm_structured, traced
from app.agents.state import PlanState, ProjectState, ResumeIntakeState, StrategistState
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


# ============================================================== challenge generation
from app.agents import challenge_agent, evaluator_agent  # noqa: E402
from app.agents.state import ChallengeState, EvaluationState  # noqa: E402
from app.schemas.challenge import GeneratedChallenge  # noqa: E402

MAX_DESIGN_ATTEMPTS = 2


@traced("design")
def _challenge_design(state: ChallengeState) -> dict:
    skill = state["skill"]
    try:
        result, usage = llm_structured(
            state, "challenge_generation", GeneratedChallenge, system=challenge_agent.SYSTEM,
            user=challenge_agent.build_prompt(skill, state["difficulty"], state.get("preferred_type"),
                                              state.get("history", []), state.get("template_examples", [])),
            prompt_version=challenge_agent.PROMPT_VERSION, max_tokens=6000,
        )
        return {"candidate": challenge_agent.to_spec(result.value, skill["slug"]), "source": result.generated_by,
                "attempts": state.get("attempts", 0) + 1, **usage}
    except (AIProviderNotConfigured, LLMError) as exc:
        return {"candidate": {}, "attempts": MAX_DESIGN_ATTEMPTS, "source": "unavailable",
                "errors": [f"AI generation unavailable: {type(exc).__name__}"]}


@traced("validate")
def _challenge_validate(state: ChallengeState) -> dict:
    if not state.get("candidate"):
        return {"validation": {"ok": False, "issues": ["no candidate"]}}
    spec, issues = verification_agent.validate_challenge_spec(state["candidate"], set(state["valid_skills"]))
    if spec is not None and spec.challenge_type == "sql" and spec.hidden.reference_sql:
        from app.seed.loader import compute_sql_expected

        cols, rows = compute_sql_expected(spec.hidden.sql_setup or "", spec.hidden.reference_sql)
        spec.hidden.expected_columns, spec.hidden.expected_rows = cols, rows
    return {"validation": {"ok": spec is not None, "issues": issues},
            "final_spec": spec.model_dump() if spec else {}, "retries": 0 if spec else 1}


def _after_validate(state: ChallengeState) -> str:
    if state["validation"]["ok"]:
        return "done"
    if state.get("attempts", 0) < MAX_DESIGN_ATTEMPTS:
        return "retry"
    return "fallback"


@traced("template_fallback")
def _challenge_fallback(state: ChallengeState) -> dict:
    examples = state.get("template_examples", [])
    if not examples:
        return {"final_spec": {}, "source": "none"}
    return {"final_spec": examples[0], "source": f"template:{examples[0].get('slug', '')}"}


@lru_cache
def challenge_generation_graph():
    g = StateGraph(ChallengeState)
    g.add_node("design", _challenge_design, retry_policy=NODE_RETRY)
    g.add_node("validate", _challenge_validate)
    g.add_node("template_fallback", _challenge_fallback)
    g.add_edge(START, "design")
    g.add_edge("design", "validate")
    g.add_conditional_edges("validate", _after_validate,
                            {"done": END, "retry": "design", "fallback": "template_fallback"})
    g.add_edge("template_fallback", END)
    return g.compile(checkpointer=get_checkpointer())


# ============================================================== assessment evaluation


@traced("rubric")
def _eval_rubric(state: EvaluationState) -> dict:
    """Only for AI-graded criteria (written answers). Deterministic criteria were scored in the service."""
    det = dict(state["deterministic"])
    ai_criteria = [c for c in state["challenge"]["rubric"] if c["method"] == "ai"]
    if not ai_criteria:
        return {}
    answer = state["submission"].get("text", "")
    try:
        result, usage = llm_structured(
            state, "assessment_feedback", evaluator_agent.RubricEvaluation, system=evaluator_agent.RUBRIC_SYSTEM,
            user=evaluator_agent.rubric_prompt(state["challenge"], answer),
            prompt_version=evaluator_agent.PROMPT_VERSION_RUBRIC,
        )
        ratings = {r.criterion.strip().lower(): max(0.0, min(1.0, r.score)) for r in result.value.criteria}
        notes = {r.criterion.strip().lower(): r.justification for r in result.value.criteria}
        det["ai_ratings"] = {c["criterion"]: {"score": ratings.get(c["criterion"].lower(), 0.0),
                                              "notes": notes.get(c["criterion"].lower(), "")} for c in ai_criteria}
        det["key_points_covered"] = result.value.key_points_covered
        det["key_points_missing"] = result.value.key_points_missing
        det["language_quality_note"] = result.value.language_quality_note
        det["evaluator"] = result.generated_by
        det["confidence"] = max(0.0, min(1.0, result.value.confidence)) * 0.9
        return {"deterministic": det, **usage}
    except (AIProviderNotConfigured, LLMError):
        covered, missing = evaluator_agent.keyword_coverage(state["challenge"].get("key_points", []), answer)
        ratio = len(covered) / max(1, len(covered) + len(missing))
        det["ai_ratings"] = {c["criterion"]: {"score": round(ratio, 3),
                                              "notes": "Keyword-coverage heuristic (no AI provider configured)."}
                             for c in ai_criteria}
        det["key_points_covered"], det["key_points_missing"] = covered, missing
        det["evaluator"] = "keyword-heuristic"
        det["confidence"] = 0.4
        return {"deterministic": det, "errors": ["AI rubric evaluation unavailable; used keyword heuristic"]}


@traced("score")
def _eval_score(state: EvaluationState) -> dict:
    """Final score = Σ weight × criterion score (pure Python)."""
    det = dict(state["deterministic"])
    criteria = []
    for c in state["challenge"]["rubric"]:
        if c["method"] == "ai":
            r = det.get("ai_ratings", {}).get(c["criterion"], {"score": 0.0, "notes": ""})
            s, notes = r["score"], r["notes"]
        else:
            s = det.get("criterion_scores", {}).get(c["criterion"], 0.0)
            notes = det.get("criterion_notes", {}).get(c["criterion"], "")
        criteria.append({"criterion": c["criterion"], "weight": c["weight"], "method": c["method"],
                         "score": round(s, 4), "notes": notes})
    det["criteria"] = criteria
    det["score"] = round(sum(c["weight"] * c["score"] for c in criteria), 4)
    return {"deterministic": det}


@traced("feedback")
def _eval_feedback(state: EvaluationState) -> dict:
    det = state["deterministic"]
    safe = {k: det.get(k) for k in ("score", "criteria", "tests", "sql", "key_points_covered", "key_points_missing",
                                    "execution_error", "static")}
    try:
        result, usage = llm_structured(
            state, "assessment_feedback", evaluator_agent.Feedback,
            system=evaluator_agent.feedback_system(state.get("language", "en")),
            user=evaluator_agent.feedback_prompt(state["challenge"], safe, state["submission"].get("text", "")[:4000]),
            prompt_version=evaluator_agent.PROMPT_VERSION_FEEDBACK,
        )
        fb = result.value.model_dump()
        issues = verification_agent.verify_feedback(fb, {"passed": det["score"] >= 0.8})
        if issues:
            fb = evaluator_agent.rule_feedback(det).model_dump()
            return {"feedback": {**fb, "generated_by": "rules", "verification_issues": issues}, **usage}
        return {"feedback": {**fb, "generated_by": result.generated_by}, **usage}
    except (AIProviderNotConfigured, LLMError):
        fb = evaluator_agent.rule_feedback(det).model_dump()
        return {"feedback": {**fb, "generated_by": "rules"}}


@lru_cache
def assessment_evaluation_graph():
    g = StateGraph(EvaluationState)
    g.add_node("rubric", _eval_rubric, retry_policy=NODE_RETRY)
    g.add_node("score", _eval_score)
    g.add_node("feedback", _eval_feedback, retry_policy=NODE_RETRY)
    g.add_edge(START, "rubric")
    g.add_edge("rubric", "score")
    g.add_edge("score", "feedback")
    g.add_edge("feedback", END)
    return g.compile(checkpointer=get_checkpointer())


# ============================================================== learning plan


@traced("draft")
def _plan_draft(state: PlanState) -> dict:
    plan = planner_agent.draft_plan(track=state["track"], gaps=state["gaps"], sequence=state["sequence"],
                                    skills=state["skills"], resources=state["resources"],
                                    challenges=state["challenges"], weekly_hours=state["weekly_hours"],
                                    styles=state.get("learning_styles", []))
    return {"plan": plan}


@traced("personalise")
def _plan_personalise(state: PlanState) -> dict:
    plan = state["plan"]
    if not plan["milestones"]:
        return {"verification": {"issues": [], "personalised": False}}
    catalogue = {r["id"]: r for rs in state["resources"].values() for r in rs}
    try:
        result, usage = llm_structured(
            state, "learning_plan", planner_agent.PlanPersonalisation, system=planner_agent.SYSTEM,
            user=planner_agent.personalisation_prompt(plan, catalogue, state.get("language", "en"),
                                                      state.get("objective")),
            prompt_version=planner_agent.PROMPT_VERSION,
        )
    except (AIProviderNotConfigured, LLMError) as exc:
        return {"verification": {"issues": [], "personalised": False},
                "errors": [f"Plan personalisation unavailable: {type(exc).__name__}"]}
    new_plan, issues = planner_agent.apply_personalisation(plan, result.value)
    personalised = new_plan is not plan
    if personalised:
        new_plan["generated_by"] = f"planner-rules+{result.generated_by}"
    return {"plan": new_plan, "verification": {"issues": issues, "personalised": personalised}, **usage}


@lru_cache
def learning_plan_graph():
    g = StateGraph(PlanState)
    g.add_node("draft", _plan_draft)
    g.add_node("personalise", _plan_personalise, retry_policy=NODE_RETRY)
    g.add_edge(START, "draft")
    g.add_edge("draft", "personalise")
    g.add_edge("personalise", END)
    return g.compile(checkpointer=get_checkpointer())


# ============================================================== portfolio project design


@traced("design")
def _project_design(state: ProjectState) -> dict:
    try:
        result, usage = llm_structured(
            state, "portfolio_project", project_agent.GeneratedProject, system=project_agent.DESIGN_SYSTEM,
            user=project_agent.design_prompt(state["track"], state["gap_skills"], state["valid_skills"],
                                             state["resources"], state.get("language", "en"), state["templates"]),
            prompt_version=project_agent.PROMPT_VERSION_DESIGN, max_tokens=6000,
        )
        return {"candidate": result.value.model_dump(), "source": result.generated_by, **usage}
    except (AIProviderNotConfigured, LLMError) as exc:
        return {"candidate": {}, "source": "unavailable",
                "errors": [f"AI project design unavailable: {type(exc).__name__}"]}


@traced("validate")
def _project_validate(state: ProjectState) -> dict:
    if not state.get("candidate"):
        return {"verification": {"ok": False, "issues": ["no candidate"]}}
    project, issues = project_agent.validate_project(state["candidate"], set(state["valid_skills"]),
                                                     set(state["resources"]))
    return {"verification": {"ok": project is not None, "issues": issues}, "project": project or {}}


@traced("template_fallback")
def _project_fallback(state: ProjectState) -> dict:
    t = project_agent.choose_template(state["templates"], state["track"]["slug"], state["gap_skills"])
    if t is None:
        return {"project": {}, "source": "none"}
    return {"project": t, "source": f"template:{t['slug']}"}


@lru_cache
def project_design_graph():
    g = StateGraph(ProjectState)
    g.add_node("design", _project_design, retry_policy=NODE_RETRY)
    g.add_node("validate", _project_validate)
    g.add_node("template_fallback", _project_fallback)
    g.add_edge(START, "design")
    g.add_edge("design", "validate")
    g.add_conditional_edges("validate", lambda s: "done" if s["verification"]["ok"] else "fallback",
                            {"done": END, "fallback": "template_fallback"})
    g.add_edge("template_fallback", END)
    return g.compile(checkpointer=get_checkpointer())


# ============================================================== career strategist


@traced("answer")
def _strategist_answer(state: StrategistState) -> dict:
    try:
        result, usage = llm_structured(
            state, "career_strategist", strategist_agent.StrategistAnswer, system=strategist_agent.SYSTEM,
            user=strategist_agent.user_prompt(state["question"], state["context_text"], state.get("language", "en")),
            prompt_version=strategist_agent.PROMPT_VERSION, max_tokens=3000,
        )
        return {"raw_answer": {**result.value.model_dump(), "generated_by": result.generated_by,
                               "is_mock": result.is_mock}, **usage}
    except (AIProviderNotConfigured, LLMError) as exc:
        return {"raw_answer": {}, "errors": [f"Strategist unavailable: {type(exc).__name__}"]}


@traced("verify")
def _strategist_verify(state: StrategistState) -> dict:
    raw = state.get("raw_answer") or {}
    if not raw:
        return {"answer": strategist_agent.rule_based_answer(state.get("gap"), state.get("plan")),
                "verification": {"issues": [], "source": "rules"}}
    meta = {k: raw.pop(k) for k in ("generated_by", "is_mock")}
    ans = strategist_agent.StrategistAnswer.model_validate(raw)
    out, issues = strategist_agent.verify_answer(ans, state["skills"], set(state["valid_refs"]))
    return {"answer": {**out, **meta}, "verification": {"issues": issues, "source": meta["generated_by"]}}


@lru_cache
def strategist_graph():
    g = StateGraph(StrategistState)
    g.add_node("answer", _strategist_answer, retry_policy=NODE_RETRY)
    g.add_node("verify", _strategist_verify)
    g.add_edge(START, "answer")
    g.add_edge("answer", "verify")
    g.add_edge("verify", END)
    return g.compile(checkpointer=get_checkpointer())
