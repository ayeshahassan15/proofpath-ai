"""Quality checks for the curated test library: every skill has a test, and the graders accept right answers only."""

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.models import UserSkill
from app.schemas.challenge import ChallengeSpec
from app.seed.challenges import TEMPLATES
from app.seed.skill_quizzes import QUIZZES
from app.seed.skill_tasks import TASKS
from app.seed.taxonomy import SKILLS
from tests.test_assessments import let_time_pass

ALL = [*TEMPLATES, *TASKS, *QUIZZES]

SOLUTIONS = {
    "be-code-oop-cart": '''
class Cart:
    def __init__(self):
        self._items = {}

    def add(self, name, price, qty=1):
        if price < 0 or qty < 1:
            raise ValueError("invalid price or quantity")
        old_price, old_qty = self._items.get(name, (price, 0))
        if old_price != price:
            raise ValueError("different price")
        self._items[name] = (price, old_qty + qty)

    def remove(self, name):
        del self._items[name]

    @property
    def total(self):
        return round(sum(p * q for p, q in self._items.values()), 2)

    def __len__(self):
        return len(self._items)


class DiscountCart(Cart):
    def __init__(self, percent):
        super().__init__()
        if not 0 <= percent <= 100:
            raise ValueError("invalid percent")
        self.percent = percent

    @property
    def total(self):
        return round(super().total * (1 - self.percent / 100), 2)
''',
    "be-code-recent-cache": '''
class RecentCache:
    def __init__(self, capacity):
        if capacity < 1:
            raise ValueError("capacity")
        self.capacity, self.data = capacity, {}

    def get(self, key):
        if key not in self.data:
            return None
        self.data[key] = value = self.data.pop(key)
        return value

    def put(self, key, value):
        self.data.pop(key, None)
        self.data[key] = value
        if len(self.data) > self.capacity:
            del self.data[next(iter(self.data))]

    def keys(self):
        return list(self.data)
''',
    "be-code-binary-search": '''
def first_at_least(times, target):
    low, high = 0, len(times)
    while low < high:
        mid = (low + high) // 2
        if times[mid] < target:
            low = mid + 1
        else:
            high = mid
    return low
''',
    "be-code-write-tests": '''
def check_slugify(slugify):
    assert slugify("Hello") == "hello"
    assert slugify("a   b--c") == "a-b-c"
    assert slugify("  Hello, World! ") == "hello-world"
    assert slugify("Top 10") == "top-10"
    assert slugify("!!!") == ""
''',
    "ml-code-linear-algebra": '''
import math

def matmul(a, b):
    if len(a[0]) != len(b):
        raise ValueError("shape")
    return [[sum(x * y for x, y in zip(row, col)) for col in zip(*b)] for row in a]

def cosine(u, v):
    size = math.hypot(*u) * math.hypot(*v)
    return round(sum(x * y for x, y in zip(u, v)) / size, 4) if size else 0.0
''',
    "ml-code-point-in-time-features": '''
from datetime import date

def customer_features(orders, cutoff):
    groups = {}
    for o in orders:
        if o["date"] < cutoff:
            groups.setdefault(o["customer"], []).append(o)
    end = date.fromisoformat(cutoff)
    return {c: {"orders": len(g), "avg_amount": round(sum(o["amount"] for o in g) / len(g), 2),
                "days_since_last": (end - date.fromisoformat(max(o["date"] for o in g))).days}
            for c, g in groups.items()}
''',
    "ml-code-knn-baseline": '''
import math
from collections import Counter

def knn_predict(train_X, train_y, X, k):
    out = []
    for row in X:
        near = sorted(range(len(train_X)), key=lambda i: math.dist(train_X[i], row))[:k]
        labels = [train_y[i] for i in near]
        counts = Counter(labels)
        out.append(next(y for y in labels if counts[y] == max(counts.values())))
    return out

def compare(train_y, test_y, predictions):
    counts = Counter(train_y)
    guess = min(y for y in counts if counts[y] == max(counts.values()))
    model = sum(p == y for p, y in zip(predictions, test_y)) / len(test_y)
    base = sum(guess == y for y in test_y) / len(test_y)
    return {"model": round(model, 3), "baseline": round(base, 3), "better": model > base}
''',
    "ml-code-regression-line": '''
import math

def fit_line(x, y):
    mx, my = sum(x) / len(x), sum(y) / len(y)
    spread = sum((a - mx) ** 2 for a in x)
    if spread == 0:
        raise ValueError("equal x")
    slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / spread
    return round(slope, 4), round(my - slope * mx, 4)

def evaluate(y_true, y_pred):
    n, mean = len(y_true), sum(y_true) / len(y_true)
    errors = [t - p for t, p in zip(y_true, y_pred)]
    sse, sst = sum(e * e for e in errors), sum((t - mean) ** 2 for t in y_true)
    return {"mae": round(sum(map(abs, errors)) / n, 3), "rmse": round(math.sqrt(sse / n), 3),
            "r2": round(1 - sse / sst, 3) if sst else 0.0}
''',
    "ml-code-kmeans": '''
import math

def nearest(p, centers):
    return min(range(len(centers)), key=lambda i: math.dist(p, centers[i]))

def kmeans(points, centers, max_iter=100):
    centers = [list(c) for c in centers]
    for _ in range(max_iter):
        labels = [nearest(p, centers) for p in points]
        new = []
        for i, c in enumerate(centers):
            mine = [p for p, y in zip(points, labels) if y == i]
            new.append([sum(d) / len(mine) for d in zip(*mine)] if mine else c)
        if new == centers:
            break
        centers = new
    return [nearest(p, centers) for p in points], [[round(v, 3) for v in c] for c in centers]
''',
    "ml-code-permutation-importance": '''
def permutation_importance(predict, X, y, order):
    def accuracy(rows):
        return sum(p == t for p, t in zip(predict(rows), y)) / len(y)
    base, out = accuracy(X), []
    for j in range(len(X[0])):
        copy = [list(r) for r in X]
        for i, k in enumerate(order):
            copy[i][j] = X[k][j]
        out.append(round(base - accuracy(copy), 4))
    return out
''',
    "ml-code-drift-psi": '''
import math

def psi(expected, actual):
    if len(expected) != len(actual) or not sum(expected) or not sum(actual):
        raise ValueError("bins")
    e = [x / sum(expected) or 0.0001 for x in expected]
    a = [x / sum(actual) or 0.0001 for x in actual]
    return round(sum((q - p) * math.log(q / p) for p, q in zip(e, a)), 4)

def drift_level(value):
    return "stable" if value < 0.1 else "watch" if value < 0.25 else "alert"
''',
}

# (task, text in the solution, replacement, hidden test that must notice it)
MISTAKES = [
    ("be-code-oop-cart", "        self._items = {}\n", "        pass\n    _items = {}\n", "carts are independent"),
    ("be-code-oop-cart", "old_price != price", "False", "different price"),
    ("be-code-oop-cart", "old_qty + qty", "qty", "same product again"),
    ("be-code-recent-cache", "self.data[key] = value = self.data.pop(key)", "value = self.data[key]",
     "reading counts as use"),
    ("be-code-recent-cache", "        self.data.pop(key, None)\n", "", "updating counts as use"),
    ("be-code-binary-search", "times[mid] < target", "times[mid] <= target", "exact match"),
    ("be-code-binary-search", "low, high = 0, len(times)",
     "return next((i for i, t in enumerate(times) if t >= target), len(times))", "few reads"),
    ("be-code-write-tests", '    assert slugify("Top 10") == "top-10"\n', "", "catches removed digits"),
    ("be-code-write-tests", '    assert slugify("!!!") == ""\n', "", "catches a wrong empty result"),
    ("be-code-write-tests", '    assert slugify("!!!") == ""', '    assert slugify("!!!") == "-"',
     "accepts a correct version"),
    ("ml-code-linear-algebra", "zip(*b)", "b", "square matrices"),
    ("ml-code-linear-algebra", "if size else 0.0", "", "zero vector"),
    ("ml-code-point-in-time-features", '        if o["date"] < cutoff:', "        if True:", "ignores future orders"),
    ("ml-code-point-in-time-features", '["date"] < cutoff', '["date"] <= cutoff', "ignores the cutoff day"),
    ("ml-code-point-in-time-features", 'max(o["date"] for o in g)', 'g[-1]["date"]', "unsorted orders"),
    ("ml-code-knn-baseline", "math.dist(train_X[i], row)", "abs(train_X[i][0] - row[0])", "all dimensions count"),
    ("ml-code-knn-baseline", "counts = Counter(train_y)", "counts = Counter(test_y)", "baseline comes from training"),
    ("ml-code-knn-baseline", "model > base", "model >= base", "not better"),
    ("ml-code-regression-line", "round(math.sqrt(sse / n), 3)", "round(sse / n, 3)", "errors"),
    ("ml-code-regression-line", "if sst else 0.0", "", "constant target"),
    ("ml-code-kmeans", "if mine else c)", "if mine else [0] * len(c))", "empty cluster"),
    ("ml-code-kmeans", "return [nearest(p, centers) for p in points]", "return labels", "stops after max_iter"),
    ("ml-code-permutation-importance", "copy = [list(r) for r in X]", "copy = X", "input is unchanged"),
    ("ml-code-permutation-importance", "base - accuracy(copy)", "accuracy(copy) - base", "used and unused feature"),
    ("ml-code-drift-psi", "x / sum(actual) or 0.0001", "x / sum(actual) or 1", "empty bin"),
    ("ml-code-drift-psi", "value < 0.25", "value <= 0.25", "levels"),
]


def run(sandbox, task, code):
    tests = task["spec"]["hidden"]["tests"]
    r = sandbox.post("/run/python", json={"code": code, "tests": tests}).json()
    assert not r.get("error"), r
    return {t["name"]: t for t in r["tests"]}


def test_every_skill_has_a_test():
    assert {s["slug"] for s in SKILLS} == {t["spec"]["skill_slug"] for t in ALL}


def test_slugs_and_titles_are_unique():
    assert len({t["slug"] for t in ALL}) == len(ALL)
    assert len({t["spec"]["title"] for t in ALL}) == len(ALL)


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["slug"])
def test_task_accepts_the_solution_and_rejects_the_starter(task, sandbox):
    from app.agents.verification_agent import static_python_check

    spec = ChallengeSpec.model_validate(task["spec"])
    solution = SOLUTIONS[task["slug"]]
    assert static_python_check(solution, spec.hidden.banned_imports)["ok"]
    results = run(sandbox, task, solution)
    assert all(t["status"] == "passed" for t in results.values()), results
    example = {**task, "spec": {**task["spec"], "hidden": {"tests": task["spec"]["visible_tests"]}}}
    assert run(sandbox, example, solution)["example"]["status"] == "passed"
    started = run(sandbox, task, spec.starter_code)
    assert sum(t["status"] == "passed" for t in started.values()) / len(started) < 0.5, started


@pytest.mark.parametrize(("slug", "old", "new", "noticed_by"), MISTAKES, ids=[f"{m[0]}:{m[3]}" for m in MISTAKES])
def test_hidden_tests_notice_typical_mistakes(slug, old, new, noticed_by, sandbox):
    task = next(t for t in TASKS if t["slug"] == slug)
    assert SOLUTIONS[slug].count(old) == 1
    assert run(sandbox, task, SOLUTIONS[slug].replace(old, new))[noticed_by]["status"] != "passed"


@pytest.mark.parametrize("quiz", QUIZZES, ids=lambda t: t["slug"])
def test_quiz_is_well_formed(quiz):
    spec = ChallengeSpec.model_validate(quiz["spec"])
    assert len(spec.questions) == 6
    for question in spec.questions:
        texts = [o.text for o in question.options]
        assert len(texts) == 4 and len({t.strip().lower() for t in texts}) == 4
    # Always choosing the same letter must not pass.
    answers = list(spec.hidden.answers.values())
    assert max(answers.count(x) for x in "abcd") / len(answers) < 0.8


def test_quiz_without_an_answer_for_each_question_is_rejected():
    spec = {**QUIZZES[0]["spec"], "hidden": {"answers": {"q1": "a"}, "explanations": {"q1": "x"}}}
    with pytest.raises(ValidationError):
        ChallengeSpec.model_validate(spec)


def start(client, quiz):
    items = client.get("/api/v1/challenges", params={"page_size": 100}).json()["items"]
    challenge = next(c for c in items if c["title"] == quiz["spec"]["title"])
    return client.post(f"/api/v1/challenges/{challenge['id']}/attempts").json()["attempt_id"]


def test_quiz_is_graded_and_answers_are_shown_only_after_passing(client, db):
    client.register()
    client.onboard()
    quiz = next(t for t in QUIZZES if t["slug"] == "da-quiz-excel")
    right, why = quiz["spec"]["hidden"]["answers"], quiz["spec"]["hidden"]["explanations"]
    wrong = {k: next(x for x in "abcd" if x != v) for k, v in right.items()}

    attempt = start(client, quiz)
    r = client.post(f"/api/v1/attempts/{attempt}/submit", json={"answers": {"q1": "a"}})
    assert r.status_code == 422
    res = client.post(f"/api/v1/attempts/{attempt}/submit", json={"answers": {**right, "q1": wrong["q1"],
                                                                              "q2": wrong["q2"]}}).json()
    assert res["score"] == pytest.approx(4 / 6, abs=0.001) and not res["passed"]
    assert sorted(t["passed"] for t in res["test_results"]) == [False, False, True, True, True, True]
    assert not any(text in str(res) for text in why.values()) and res["feedback"]["expected_outcome"] is None

    let_time_pass(db, hours=1)
    res = client.post(f"/api/v1/attempts/{start(client, quiz)}/submit",
                      json={"answers": {**right, "q1": wrong["q1"]}}).json()
    assert res["passed"] and res["evaluator"] == "deterministic" and why["q1"] in res["feedback"]["expected_outcome"]
    skill = db.scalar(select(UserSkill).where(UserSkill.skill.has(slug="excel")))
    assert skill.status == "demonstrated" and skill.demonstrated_level == 2
