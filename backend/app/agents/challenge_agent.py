"""Agent 4 — Challenge Designer: generates practical challenges with rubrics and hidden test specifications.

Inputs: skill definition, target difficulty, preferred type, minimal attempt history, curated examples.
Outputs: GeneratedChallenge → ChallengeSpec (validated by the Verification Agent before use).
Tools: curated template library (read-only).
"""

from __future__ import annotations

import json

from app.schemas.challenge import GeneratedChallenge

PROMPT_VERSION = "challenge_designer.v1"

SYSTEM = """You are the Challenge Designer Agent of ProofPath AI. Design ONE practical, realistic assessment task.
Requirements:
- Test practical ability in the named skill at the requested proficiency level (1 foundational … 4 advanced).
- Prefer realistic business or engineering scenarios with original data. Do not copy known exercises.
- Rubric weights must sum to 1.0. Use method "tests" for automated checks, "exact" for MCQ, "ai" for judgement.
- For Python code/debugging tasks: provide starter_code, at least 4 hidden_tests as Python assert statements that
  call the learner's function, and 1 visible example. Use only the standard library.
- For SQL tasks: provide sql_setup (SQLite CREATE TABLE + INSERT statements with 5-20 rows) and reference_sql.
- For MCQ: 4 options with ids a-d and correct_option.
- For written tasks (short_answer, explanation, scenario, dataset_analysis): 4-6 key_points a complete answer
  must cover.
- Never reveal the reference answer, hidden tests or correct option in the description, instructions or hints.
- Use empty strings or empty lists for fields that do not apply."""


def build_prompt(skill: dict, difficulty: int, preferred_type: str | None, history: list[dict],
                 examples: list[dict]) -> str:
    return json.dumps({
        "skill": {"slug": skill["slug"], "name": skill["name"], "description": skill["description"],
                  "level_descriptor": skill["levels"].get(str(difficulty), ""),
                  "assessment_criteria": skill["assessment_criteria"]},
        "difficulty": difficulty,
        "preferred_type": preferred_type or "choose the most suitable practical type",
        "recent_attempts": history[:5],
        "avoid_repeating_titles": [h.get("title") for h in history[:10] if h.get("title")],
        "style_examples": [{"title": e["title"], "challenge_type": e["challenge_type"],
                            "instructions": e["instructions"][:400]} for e in examples[:2]],
    }, ensure_ascii=False)


def to_spec(gen: GeneratedChallenge, skill_slug: str) -> dict:
    lang = None
    if gen.challenge_type in ("code", "debugging"):
        lang = "python"
    elif gen.challenge_type == "sql":
        lang = "sql"
    return {
        "title": gen.title, "description": gen.description, "learning_objective": gen.learning_objective,
        "challenge_type": gen.challenge_type, "skill_slug": skill_slug, "difficulty": max(1, min(4, gen.difficulty)),
        "instructions": gen.instructions, "starter_code": gen.starter_code or None, "language": lang,
        "options": [o.model_dump() for o in gen.options], "files": [f.model_dump() for f in gen.files],
        "deliverables": gen.deliverables, "time_estimate_minutes": max(2, min(240, gen.time_estimate_minutes)),
        "hints": gen.hints, "reference_concepts": gen.reference_concepts,
        "visible_tests": [v.model_dump() for v in gen.visible_tests], "rubric": [r.model_dump() for r in gen.rubric],
        "hidden": {"reference_answer": gen.reference_answer, "correct_option": gen.correct_option or None,
                   "tests": [t.model_dump() for t in gen.hidden_tests], "sql_setup": gen.sql_setup or None,
                   "reference_sql": gen.reference_sql or None, "key_points": gen.key_points},
    }
