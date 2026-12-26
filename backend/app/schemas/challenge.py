"""Challenge specification schema shared by curated templates and the Challenge Designer Agent."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

ChallengeType = Literal[
    "mcq", "short_answer", "code", "sql", "debugging", "dataset_analysis", "scenario", "project", "explanation", "file",
    "quiz",
]
Method = Literal["tests", "exact", "ai", "static"]


class Option(BaseModel):
    id: str
    text: str


class QuizQuestion(BaseModel):
    """One question of a quiz. The right option and its explanation are kept in HiddenSpec."""

    id: str
    topic: str
    text: str
    code: str | None = None
    options: list[Option]


class ChallengeFile(BaseModel):
    name: str
    content: str
    description: str = ""


class VisibleExample(BaseModel):
    name: str
    code: str  # e.g. "assert add(1, 2) == 3" — shown to the learner


class RubricCriterion(BaseModel):
    criterion: str
    description: str
    weight: float = Field(gt=0, le=1)
    method: Method = "ai"


class HiddenTest(BaseModel):
    name: str
    code: str  # python assertion(s) executed after the submission, in the sandbox
    weight: float = 1.0


class HiddenSpec(BaseModel):
    reference_answer: str = ""
    correct_option: str | None = None
    answers: dict[str, str] = {}  # quiz: question id -> right option id
    explanations: dict[str, str] = {}  # quiz: question id -> why, shown only after passing
    tests: list[HiddenTest] = []
    sql_setup: str | None = None
    reference_sql: str | None = None
    expected_rows: list[list] | None = None
    expected_columns: list[str] | None = None
    order_matters: bool = False
    key_points: list[str] = []  # what a complete written answer must cover
    banned_imports: list[str] = ["os", "subprocess", "socket", "shutil", "ctypes", "requests", "urllib", "http"]


class ChallengeSpec(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str
    learning_objective: str
    challenge_type: ChallengeType
    skill_slug: str
    difficulty: int = Field(ge=1, le=4)
    instructions: str
    starter_code: str | None = None
    language: Literal["python", "sql"] | None = None
    options: list[Option] = []
    questions: list[QuizQuestion] = []
    files: list[ChallengeFile] = []
    deliverables: list[str] = []
    time_estimate_minutes: int = Field(default=20, ge=2, le=600)
    hints: list[str] = []
    reference_concepts: list[str] = []
    visible_tests: list[VisibleExample] = []
    rubric: list[RubricCriterion]
    hidden: HiddenSpec = HiddenSpec()

    @model_validator(mode="after")
    def _check(self) -> ChallengeSpec:
        total = sum(c.weight for c in self.rubric)
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"rubric weights must sum to 1.0 (got {total:.2f})")
        t = self.challenge_type
        if t == "mcq":
            ids = {o.id for o in self.options}
            if len(self.options) < 2 or self.hidden.correct_option not in ids:
                raise ValueError("mcq needs >=2 options and a correct_option among them")
        if t == "quiz":
            qids = [x.id for x in self.questions]
            if len(qids) < 5 or len(set(qids)) != len(qids):
                raise ValueError("a quiz needs at least 5 questions with unique ids")
            if set(self.hidden.answers) != set(qids) or set(self.hidden.explanations) != set(qids):
                raise ValueError("a quiz needs one answer and one explanation per question")
            for x in self.questions:
                oids = [o.id for o in x.options]
                if len(oids) < 3 or len(set(oids)) != len(oids) or self.hidden.answers[x.id] not in oids:
                    raise ValueError(f"question {x.id} needs >=3 unique options and an answer among them")
        if t in ("code", "debugging") and self.language == "python" and not self.hidden.tests:
            raise ValueError("python code challenges need hidden tests")
        if t == "sql" and not (self.hidden.sql_setup and (self.hidden.reference_sql or self.hidden.expected_rows)):
            raise ValueError("sql challenges need sql_setup and a reference query or expected rows")
        if t in ("short_answer", "explanation", "scenario", "dataset_analysis") and not self.hidden.key_points:
            raise ValueError("written challenges need key_points for the rubric")
        return self


class GeneratedChallenge(BaseModel):
    """Shape requested from LLMs (kept flat for strict structured-output modes)."""

    title: str
    description: str
    learning_objective: str
    challenge_type: ChallengeType
    difficulty: int
    instructions: str
    starter_code: str
    options: list[Option]
    files: list[ChallengeFile]
    deliverables: list[str]
    time_estimate_minutes: int
    hints: list[str]
    reference_concepts: list[str]
    visible_tests: list[VisibleExample]
    rubric: list[RubricCriterion]
    reference_answer: str
    correct_option: str
    hidden_tests: list[HiddenTest]
    sql_setup: str
    reference_sql: str
    key_points: list[str]
