"""Challenges, attempts, deterministic grading, AI-assisted evaluation and evidence updates."""

from __future__ import annotations

import math
import uuid
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.agents.graph import assessment_evaluation_graph, challenge_generation_graph
from app.agents.runtime import run_graph
from app.agents.verification_agent import static_python_check
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationFailed
from app.database.base import utcnow
from app.ml.analytics import Attempt, next_difficulty, outcome_for
from app.ml.scoring import DEFAULT_CONFIG
from app.models import (
    AssessmentAttempt,
    AssessmentFeedback,
    AssessmentResult,
    AssessmentSubmission,
    CareerTrack,
    Challenge,
    ChallengeRubric,
    ChallengeTemplate,
    ChallengeTestCase,
    Skill,
    UserPreferences,
    UserSkill,
)
from app.sandbox import client as sandbox
from app.schemas.challenge import ChallengeSpec
from app.services import evidence_service
from app.services.audit import record_activity

# ---------------------------------------------------------------- challenge creation


def challenge_from_spec(db: Session, spec_dict: dict, *, template: ChallengeTemplate | None = None,
                        user_id: uuid.UUID | None = None, generated_by: str = "template",
                        track_id: uuid.UUID | None = None, validation: dict | None = None) -> Challenge:
    spec = ChallengeSpec.model_validate(spec_dict)
    skill = db.scalar(select(Skill).where(Skill.slug == spec.skill_slug))
    if skill is None:
        raise ValidationFailed(f"Unknown skill {spec.skill_slug}")
    hidden = spec.hidden.model_dump()
    tests = hidden.pop("tests", [])
    ch = Challenge(
        template_id=template.id if template else None, track_id=track_id or (template.track_id if template else None),
        skill_id=skill.id, created_for_user_id=user_id, title=spec.title, description=spec.description,
        learning_objective=spec.learning_objective, challenge_type=spec.challenge_type, difficulty=spec.difficulty,
        instructions=spec.instructions, starter_code=spec.starter_code, language=spec.language,
        # A quiz stores its questions here; they contain no answers (those are in `hidden`).
        options=[o.model_dump() for o in (spec.questions if spec.challenge_type == "quiz" else spec.options)],
        files=[f.model_dump() for f in spec.files],
        deliverables=spec.deliverables, time_estimate_minutes=spec.time_estimate_minutes, hints=spec.hints,
        reference_concepts=spec.reference_concepts, visible_tests=[v.model_dump() for v in spec.visible_tests],
        hidden=hidden, generated_by=generated_by, validation=validation or {"validated": True},
    )
    db.add(ch)
    db.flush()
    for i, r in enumerate(spec.rubric):
        db.add(ChallengeRubric(challenge_id=ch.id, position=i, criterion=r.criterion, description=r.description,
                               weight=r.weight, method=r.method))
    for i, t in enumerate(tests):
        db.add(ChallengeTestCase(challenge_id=ch.id, position=i, name=t["name"], is_hidden=True,
                                 spec={"code": t["code"]}, weight=t.get("weight", 1.0)))
    db.flush()
    db.refresh(ch)
    return ch


def ensure_library(db: Session) -> None:
    """Materialise curated templates as shared library challenges (idempotent)."""
    have = set(db.scalars(select(Challenge.template_id).where(Challenge.created_for_user_id.is_(None),
                                                              Challenge.template_id.is_not(None))))
    for tpl in db.scalars(select(ChallengeTemplate).where(ChallengeTemplate.is_active.is_(True))):
        if tpl.id not in have:
            challenge_from_spec(db, tpl.spec, template=tpl, generated_by="curated")
    db.flush()


def learner_view(ch: Challenge, *, include_hidden_counts: bool = True) -> dict:
    """Serialise ONLY learner-visible fields. Hidden tests, reference answers and correct options never leave."""
    d = {
        "id": str(ch.id), "title": ch.title, "description": ch.description,
        "learning_objective": ch.learning_objective, "challenge_type": ch.challenge_type,
        "difficulty": ch.difficulty, "instructions": ch.instructions, "starter_code": ch.starter_code,
        "language": ch.language, "options": ch.options, "files": ch.files, "deliverables": ch.deliverables,
        "time_estimate_minutes": ch.time_estimate_minutes, "hint_count": len(ch.hints or []),
        "reference_concepts": ch.reference_concepts, "visible_tests": ch.visible_tests,
        "rubric": [{"criterion": r.criterion, "description": r.description, "weight": r.weight, "method": r.method}
                   for r in ch.rubric],
        "skill": {"slug": ch.skill.slug, "name": ch.skill.name},
        "generated_by": ch.generated_by, "is_ai_generated": ch.generated_by not in ("curated", "template"),
        "is_personal": ch.created_for_user_id is not None,
    }
    if include_hidden_counts:
        d["hidden_test_count"] = len(ch.test_cases)
    return d


def list_challenges(db: Session, user_id: uuid.UUID, *, track: str | None = None, skill: str | None = None,
                    challenge_type: str | None = None, difficulty: int | None = None, q: str | None = None,
                    page: int = 1, page_size: int = 20) -> dict:
    ensure_library(db)
    stmt = select(Challenge).where(or_(Challenge.created_for_user_id.is_(None), Challenge.created_for_user_id == user_id))
    if track:
        t = db.scalar(select(CareerTrack).where(CareerTrack.slug == track))
        if t:
            skill_ids = [r.skill_id for r in t.required_skills]
            stmt = stmt.where(Challenge.skill_id.in_(skill_ids))
    if skill:
        stmt = stmt.join(Skill, Skill.id == Challenge.skill_id).where(Skill.slug == skill)
    if challenge_type:
        stmt = stmt.where(Challenge.challenge_type == challenge_type)
    if difficulty:
        stmt = stmt.where(Challenge.difficulty == difficulty)
    rows = list(db.scalars(stmt.order_by(Challenge.difficulty, Challenge.title)))
    if q:
        ql = q.lower()
        rows = [c for c in rows if ql in c.title.lower() or ql in c.description.lower()]
    best = {a.challenge_id: r.score for a, r in db.execute(
        select(AssessmentAttempt, AssessmentResult).join(AssessmentResult)
        .where(AssessmentAttempt.user_id == user_id)).all()}
    total = len(rows)
    rows = rows[(page - 1) * page_size: page * page_size]
    db.commit()
    return {"items": [{**{k: v for k, v in learner_view(c).items() if k in (
        "id", "title", "description", "challenge_type", "difficulty", "time_estimate_minutes", "skill",
        "is_ai_generated", "is_personal")}, "best_score": best.get(c.id)} for c in rows],
            "total": total, "page": page, "page_size": page_size}


def get_challenge_for_user(db: Session, user_id: uuid.UUID, challenge_id: uuid.UUID) -> Challenge:
    ch = db.get(Challenge, challenge_id)
    if ch is None or (ch.created_for_user_id is not None and ch.created_for_user_id != user_id):
        raise NotFoundError("Challenge not found")
    return ch


def _skill_history(db: Session, user_id: uuid.UUID, skill_id: uuid.UUID) -> list[Attempt]:
    rows = db.execute(
        select(AssessmentAttempt, AssessmentResult, Challenge)
        .join(AssessmentResult, AssessmentResult.attempt_id == AssessmentAttempt.id)
        .join(Challenge, Challenge.id == AssessmentAttempt.challenge_id)
        .where(AssessmentAttempt.user_id == user_id, AssessmentAttempt.skill_id == skill_id)
        .order_by(AssessmentAttempt.created_at.desc()).limit(10)
    ).all()
    return [Attempt(score=r.score, difficulty=c.difficulty, challenge_type=c.challenge_type,
                    template_slug=str(c.template_id) if c.template_id else None) for _, r, c in rows]


def recommend_difficulty(db: Session, user_id: uuid.UUID, skill: Skill) -> dict:
    prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    us = db.scalar(select(UserSkill).where(UserSkill.user_id == user_id, UserSkill.skill_id == skill.id))
    a = next_difficulty(_skill_history(db, user_id, skill.id),
                        preference=prefs.assessment_difficulty if prefs else "adaptive",
                        self_level=us.self_reported_level if us else None,
                        demonstrated_level=us.demonstrated_level if us else None)
    return {"difficulty": a.difficulty, "action": a.action, "reason": a.reason,
            "recommend_prerequisites": a.recommend_prerequisites, "simpler_explanations": a.simpler_explanations}


def generate_challenge(db: Session, user_id: uuid.UUID, skill_slug: str, *, difficulty: int | None = None,
                       challenge_type: str | None = None, language: str = "en") -> tuple[Challenge, dict]:
    skill = evidence_service.skill_by_slug(db, skill_slug)
    adapt = recommend_difficulty(db, user_id, skill)
    level = difficulty or adapt["difficulty"]
    templates = list(db.scalars(select(ChallengeTemplate).where(ChallengeTemplate.skill_id == skill.id,
                                                                ChallengeTemplate.is_active.is_(True))))
    seen = {str(c.template_id) for c in db.scalars(select(Challenge).join(
        AssessmentAttempt, AssessmentAttempt.challenge_id == Challenge.id).where(AssessmentAttempt.user_id == user_id))}
    templates.sort(key=lambda t: (str(t.id) in seen, abs(t.difficulty - level),
                                  0 if not challenge_type or t.challenge_type == challenge_type else 1))
    examples = [{**t.spec, "slug": t.slug} for t in templates[:3]]
    history = [{"score": a.score, "difficulty": a.difficulty, "type": a.challenge_type}
               for a in _skill_history(db, user_id, skill.id)]
    skill_payload = {"slug": skill.slug, "name": skill.name, "description": skill.description, "levels": skill.levels,
                     "assessment_criteria": skill.assessment_criteria}
    valid = [s.slug for s in db.scalars(select(Skill))]
    wf, values = run_graph(
        challenge_generation_graph(), "challenge_generation", user_id,
        {"skill": skill_payload, "valid_skills": valid, "skill_slug": skill.slug, "difficulty": level,
         "preferred_type": challenge_type, "history": history, "template_examples": examples, "attempts": 0,
         "language": language},
        {"skill": skill.slug, "difficulty": level, "type": challenge_type}, "final_spec",
    )
    spec = values.get("final_spec") or {}
    if not spec:
        raise ValidationFailed("No challenge could be generated for this skill yet. Try another skill or the "
                               "challenge library.", code="no_challenge_available")
    source = values.get("source", "")
    template = next((t for t in templates if source == f"template:{t.slug}"), None)
    if template is not None:
        # Re-use the shared library instance instead of duplicating curated content.
        ensure_library(db)
        ch = db.scalar(select(Challenge).where(Challenge.template_id == template.id,
                                               Challenge.created_for_user_id.is_(None)))
    else:
        ch = challenge_from_spec(db, spec, user_id=user_id, generated_by=source,
                                 validation={"validated": True, "workflow_id": str(wf.id),
                                             "issues": (values.get("validation") or {}).get("issues", [])})
    db.commit()
    info = {"adaptation": adapt, "source": "curated template (AI generation unavailable or failed validation)"
            if template is not None else f"AI-generated ({source}), validated", "workflow_id": str(wf.id),
            "notes": values.get("errors", []), "is_mock": source.startswith("mock:")}
    return ch, info


# ---------------------------------------------------------------- attempts & grading


def start_attempt(db: Session, user_id: uuid.UUID, challenge_id: uuid.UUID) -> AssessmentAttempt:
    ch = get_challenge_for_user(db, user_id, challenge_id)
    open_attempt = db.scalar(select(AssessmentAttempt).where(
        AssessmentAttempt.user_id == user_id, AssessmentAttempt.challenge_id == ch.id,
        AssessmentAttempt.status == "in_progress"))
    if open_attempt:
        return open_attempt
    att = AssessmentAttempt(user_id=user_id, challenge_id=ch.id, skill_id=ch.skill_id, status="in_progress",
                            started_at=utcnow())
    db.add(att)
    record_activity(db, user_id, "assessment_started", ch.id)
    db.flush()
    return att


def _norm_cell(v: Any) -> Any:
    if isinstance(v, float):
        return round(v, 2) if not math.isnan(v) else None
    if isinstance(v, int) and not isinstance(v, bool):
        return round(float(v), 2)
    return v


def compare_sql(expected: list[list], actual: list[list], order_matters: bool) -> dict:
    exp = [[_norm_cell(c) for c in row] for row in expected]
    act = [[_norm_cell(c) for c in row] for row in actual]
    if exp and act and len(exp[0]) != len(act[0]):
        return {"match": False, "score": 0.0,
                "diff_summary": f"Expected {len(exp[0])} column(s) but your query returned {len(act[0])}."}
    key = lambda r: [str(x) for x in r]  # noqa: E731
    same_set = sorted(exp, key=key) == sorted(act, key=key)
    if same_set and (not order_matters or exp == act):
        return {"match": True, "score": 1.0, "diff_summary": "Result set matches."}
    if same_set:
        return {"match": False, "score": 0.6, "diff_summary": "Correct rows, but in the wrong order."}
    missing = len([r for r in exp if r not in act])
    extra = len([r for r in act if r not in exp])
    return {"match": False, "score": 0.0,
            "diff_summary": f"{missing} expected row(s) missing and {extra} unexpected row(s) returned "
                            f"(expected {len(exp)} rows, got {len(act)})."}


def grade_deterministic(ch: Challenge, sub: dict) -> dict:
    det: dict[str, Any] = {"criterion_scores": {}, "criterion_notes": {}, "tests": []}
    rubric = {r.method: r.criterion for r in ch.rubric}
    t = ch.challenge_type
    if t == "mcq":
        correct = sub.get("selected_option") == ch.hidden.get("correct_option")
        if "exact" in rubric:
            det["criterion_scores"][rubric["exact"]] = 1.0 if correct else 0.0
        det["mcq"] = {"correct": correct}
    elif t == "quiz":
        answers, right = sub.get("answers") or {}, ch.hidden.get("answers") or {}
        for i, question in enumerate(ch.options, 1):
            ok = answers.get(question["id"]) == right[question["id"]]
            det["tests"].append({"name": f"{i}. {question['topic']}", "status": "passed" if ok else "failed",
                                 "message": "" if ok else "Not the right answer. Review this topic and try again."})
        correct = sum(x["status"] == "passed" for x in det["tests"])
        if "exact" in rubric:
            det["criterion_scores"][rubric["exact"]] = round(correct / len(det["tests"]), 4)
            det["criterion_notes"][rubric["exact"]] = f"{correct}/{len(det['tests'])} questions correct"
    elif ch.language == "python" and t in ("code", "debugging"):
        code = sub.get("code") or ""
        static = static_python_check(code, ch.hidden.get("banned_imports", []))
        det["static"] = static
        if static.get("syntax_error"):
            det["execution_error"] = static["syntax_error"]
        if static["ok"]:
            run = sandbox.run_python(code, [{"name": tc.name, "code": tc.spec["code"]} for tc in ch.test_cases])
            det["execution"] = {"status": run.get("status"), "stdout": (run.get("stdout") or "")[:2000],
                                "ms": run.get("ms")}
            if run.get("error"):
                det["execution_error"] = run["error"]
            by_name = {r["name"]: r for r in run.get("tests", [])}
            total_w = sum(tc.weight for tc in ch.test_cases) or 1
            passed_w = 0.0
            for tc in ch.test_cases:
                r = by_name.get(tc.name, {"status": "not_run", "message": run.get("error") or ""})
                if r["status"] == "passed":
                    passed_w += tc.weight
                det["tests"].append({"name": tc.name, "status": r["status"], "message": r.get("message", "")[:300]})
            if "tests" in rubric:
                det["criterion_scores"][rubric["tests"]] = round(passed_w / total_w, 4)
                det["criterion_notes"][rubric["tests"]] = f"{sum(x['status'] == 'passed' for x in det['tests'])}/" \
                                                          f"{len(det['tests'])} hidden tests passed"
        if "static" in rubric:
            ok = static["ok"] and not static.get("syntax_error")
            det["criterion_scores"][rubric["static"]] = 1.0 if ok and det.get("criterion_scores", {}).get(
                rubric.get("tests"), 0) > 0 else 0.0
            det["criterion_notes"][rubric["static"]] = "No unsafe constructs" if ok else "; ".join(
                static.get("violations", []) or [static.get("syntax_error") or ""])
    elif t == "sql":
        query = sub.get("code") or sub.get("text") or ""
        run = sandbox.run_sql(query, ch.hidden.get("sql_setup") or "")
        if run.get("error"):
            det["sql"] = {"error": run["error"], "match": False}
            score = 0.0
        else:
            cmp = compare_sql(ch.hidden.get("expected_rows") or [], run.get("rows", []),
                              bool(ch.hidden.get("order_matters")))
            det["sql"] = {**cmp, "columns": run.get("columns"), "row_count": len(run.get("rows", [])),
                          "preview": run.get("rows", [])[:10]}
            score = cmp["score"]
        if "tests" in rubric:
            det["criterion_scores"][rubric["tests"]] = score
            det["criterion_notes"][rubric["tests"]] = det["sql"].get("diff_summary") or det["sql"].get("error", "")
    det["passed_deterministic"] = None
    return det


def submit(db: Session, user_id: uuid.UUID, attempt_id: uuid.UUID, payload: dict, language: str) -> AssessmentResult:
    att = db.get(AssessmentAttempt, attempt_id)
    if att is None or att.user_id != user_id:
        raise NotFoundError("Attempt not found")
    if att.status != "in_progress":
        raise ForbiddenError("This attempt was already submitted. Start a new attempt to try again.",
                             code="attempt_closed")
    ch = att.challenge
    text = (payload.get("answer_text") or "").strip()
    code = payload.get("code")
    if ch.challenge_type == "mcq" and not payload.get("selected_option"):
        raise ValidationFailed("Select an option")
    answers = payload.get("answers") or {}
    if ch.challenge_type == "quiz":
        if any(not answers.get(question["id"]) for question in ch.options):
            raise ValidationFailed("Answer every question before submitting")
        # Kept in readable form, so results, exports and AI feedback can show what was chosen.
        text = "\n".join(f"{i}. {question['text']}\n" + next(
            (f"→ {o['text']}" for o in question["options"] if o["id"] == answers[question["id"]]), "→ (unknown option)")
            for i, question in enumerate(ch.options, 1))
    if ch.challenge_type in ("code", "debugging", "sql") and not (code or text):
        raise ValidationFailed("Submit your code or query")
    if ch.challenge_type in ("short_answer", "explanation", "scenario", "dataset_analysis", "project") and len(text) < 10:
        raise ValidationFailed("Write your answer before submitting")
    doc_text = ""
    if payload.get("document_id"):
        from app.services import document_service

        doc = document_service.get_user_document(db, user_id, uuid.UUID(str(payload["document_id"])))
        try:
            doc_text = document_service.extract_text(doc)
        except ValidationFailed:
            doc_text = ""
    sub = AssessmentSubmission(attempt_id=att.id, user_id=user_id, answer_text=text or None, code=code,
                               selected_option=payload.get("selected_option"), document_id=payload.get("document_id"),
                               answer_language=payload.get("answer_language"))
    db.add(sub)
    det = grade_deterministic(ch, {"code": code, "text": text, "selected_option": payload.get("selected_option"),
                                   "answers": answers})
    challenge_payload = {
        "title": ch.title, "instructions": ch.instructions, "skill_slug": ch.skill.slug,
        "challenge_type": ch.challenge_type, "learning_objective": ch.learning_objective, "files": ch.files,
        "rubric": [{"criterion": r.criterion, "description": r.description, "weight": r.weight, "method": r.method}
                   for r in ch.rubric],
        "key_points": ch.hidden.get("key_points", []),
    }
    answer_for_ai = "\n\n".join(x for x in (text, code or "", doc_text[:8000]) if x)
    _, values = run_graph(
        assessment_evaluation_graph(), "assessment_evaluation", user_id,
        {"challenge": challenge_payload, "submission": {"text": answer_for_ai}, "deterministic": det,
         "language": language},
        {"challenge_id": str(ch.id), "type": ch.challenge_type}, "feedback",
    )
    det = values["deterministic"]
    fb = values["feedback"]
    score = float(det["score"])
    outcome = outcome_for(score, DEFAULT_CONFIG.mastery_pass_score, DEFAULT_CONFIG.partial_pass_score)
    has_ai = any(c["method"] == "ai" for c in det["criteria"])
    evaluator = det.get("evaluator", "deterministic") if has_ai else "deterministic"
    result = AssessmentResult(
        attempt_id=att.id, user_id=user_id, score=score, passed=score >= DEFAULT_CONFIG.mastery_pass_score,
        outcome=outcome, criteria=det["criteria"], test_results=det.get("tests", []),
        execution={k: det.get(k) for k in ("execution", "sql", "static", "execution_error", "mcq")},
        confidence=float(det.get("confidence", 1.0)) if has_ai else 1.0, evaluator=evaluator,
    )
    db.add(result)
    db.flush()
    expected = None
    if ch.challenge_type == "mcq":
        expected = ch.hidden.get("reference_answer") or None  # shown after submission
    elif ch.challenge_type == "quiz":
        # Showing the answers after a failed try would let anyone pass by simply repeating the quiz.
        if score >= DEFAULT_CONFIG.mastery_pass_score:
            why = ch.hidden.get("explanations", {})
            expected = "\n".join(f"{i}. {why[question['id']]}" for i, question in enumerate(ch.options, 1))
    elif ch.challenge_type in ("short_answer", "explanation", "scenario", "dataset_analysis"):
        expected = "Key points a complete answer covers:\n- " + "\n- ".join(ch.hidden.get("key_points", []))
    db.add(AssessmentFeedback(
        result_id=result.id, language=language, summary=fb["summary"], strengths=fb.get("strengths", []),
        mistakes=fb.get("mistakes", []), weak_areas=fb.get("weak_areas", []), next_steps=fb.get("next_steps", []),
        expected_outcome=expected, language_quality_note=det.get("language_quality_note"),
        generated_by=fb.get("generated_by", "rules"),
    ))
    att.status = "evaluated"
    att.submitted_at = utcnow()
    evidence_service.add_evidence(
        db, user_id, ch.skill_id, source_type="assessment", title=f"Assessment: {ch.title}",
        description=f"{outcome.replace('_', ' ').title()} — {score:.0%} (level {ch.difficulty}, {evaluator})",
        source_id=str(att.id), score=score,
        details={"difficulty": ch.difficulty, "challenge_id": str(ch.id), "attempt_id": str(att.id),
                 "evaluator": evaluator, "challenge_type": ch.challenge_type},
    )
    record_activity(db, user_id, "assessment_submitted", att.id, score=score, skill=ch.skill.slug)
    db.flush()
    from app.services.learning_service import on_skill_evidence

    on_skill_evidence(db, user_id, ch.skill.slug)
    from app.services.notification_service import notify

    notify(db, user_id, "assessment_result", f"Result: {ch.title}", f"You scored {score:.0%}.",
           f"/app/assessments/attempts/{att.id}")
    db.commit()
    db.refresh(result)
    return result


def result_view(db: Session, att: AssessmentAttempt) -> dict:
    r = att.result
    if r is None:
        return {"attempt_id": str(att.id), "status": att.status, "challenge_id": str(att.challenge_id),
                "hints_used": att.hints_used}
    fb = r.feedback
    skill = att.challenge.skill
    nxt = recommend_difficulty(db, att.user_id, skill)
    return {
        "attempt_id": str(att.id), "status": att.status, "challenge": learner_view(att.challenge),
        "score": r.score, "passed": r.passed, "outcome": r.outcome, "criteria": r.criteria,
        "test_results": [{**t, "passed": t.get("status") == "passed"} for t in r.test_results or []],
        "execution": r.execution, "confidence": r.confidence,
        "evaluator": r.evaluator, "evaluated_at": r.created_at.isoformat(),
        "hints_used": att.hints_used, "hints": att.challenge.hints,
        "feedback": {"summary": fb.summary, "strengths": fb.strengths, "mistakes": fb.mistakes,
                     "weak_areas": fb.weak_areas, "next_steps": fb.next_steps,
                     "expected_outcome": fb.expected_outcome, "language": fb.language,
                     "language_quality_note": fb.language_quality_note, "generated_by": fb.generated_by} if fb else None,
        "submission": next(({"answer_text": s.answer_text, "code": s.code, "selected_option": s.selected_option}
                            for s in att.submissions), None),
        "next": nxt,
        "evidence_note": "This result was added to your skill evidence. AI-assisted evaluations are labelled; this "
                         "is a platform assessment, not an accredited certification.",
    }
