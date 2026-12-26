"""Practice interviewer: writes the questions for a target role, then rates the answers.

As with assessments, the model rates each answer and Python computes the total. Nothing here touches skill evidence.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from app.agents.evaluator_agent import LANGUAGE_NAMES
from app.llm.service import wrap_untrusted

PROMPT_VERSION_QUESTIONS = "interview_questions.v1"
PROMPT_VERSION_FEEDBACK = "interview_feedback.v1"
QUESTION_COUNT = 5


class InterviewQuestion(BaseModel):
    question: str = Field(description="What the interviewer says, 1-3 sentences")
    kind: str = Field(description="One of: technical, scenario, behavioural")
    skill: str = Field(description="Skill slug from the list, or empty for behavioural questions")
    looks_for: list[str] = Field(description="2-4 short points a strong answer covers")


class InterviewPlan(BaseModel):
    questions: list[InterviewQuestion]


class AnswerReview(BaseModel):
    number: int = Field(description="Question number, starting at 1")
    score: float = Field(description="0.0 to 1.0")
    good: str = Field(description="What worked in the answer; empty if nothing did")
    improve: str = Field(description="The most useful thing to change")
    better_answer: str = Field(description="A short example of a strong answer, 2-5 sentences")


class InterviewReview(BaseModel):
    summary: str = Field(description="2-3 sentences for the learner")
    reviews: list[AnswerReview]
    next_steps: list[str] = Field(description="2-3 concrete things to practise")


def _language(language: str) -> str:
    return LANGUAGE_NAMES.get(language, "English")


def questions_system(language: str) -> str:
    return f"""You are a friendly, professional interviewer running a practice interview for an entry-level job.
Write exactly {QUESTION_COUNT} questions in {_language(language)}: three technical, one scenario from daily work and
one behavioural.
- Each question must be answerable by speaking for one to two minutes. Never ask for long code.
- Use only the skills listed, and prefer the ones marked as gaps. Go from easier to harder.
- Do not ask about age, religion, family, health, nationality or other private matters.
- Do not repeat any of the previous questions."""


def questions_prompt(track: str, skills: list[dict], previous: list[str]) -> str:
    return json.dumps({"role": track, "skills": skills, "previous_questions": previous}, ensure_ascii=False)


def review_system(language: str) -> str:
    return f"""You are an experienced interviewer giving feedback after a practice interview for an entry-level job.
Write all text in {_language(language)}; keep code and technical keywords as they are.
- Rate every answer from 0.0 to 1.0 on correctness, relevance and clarity. 0.8 means "would impress", 0.5 means
  "partly there". Rate 0 if the answer is empty, off-topic or only repeats the question.
- Answers may be spoken and transcribed: ignore spelling, grammar and accents.
- Be specific, kind and honest. Do not invent experience for the learner in the example answers.
- Never promise that they will get a job."""


def review_prompt(track: str, questions: list[dict], looks_for: list[list[str]], answers: list[str]) -> str:
    parts = [f"Role: {track}"]
    for i, (q, points, answer) in enumerate(zip(questions, looks_for, answers, strict=True), start=1):
        parts.append(json.dumps({"number": i, "question": q["question"], "strong_answer_covers": points},
                                ensure_ascii=False))
        parts.append(wrap_untrusted(f"answer_{i}", answer, 5000))
    return "\n".join(parts)
