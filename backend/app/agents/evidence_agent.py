"""Agent 2 — Evidence Analyzer: inspects repository signals and maps them to possible skill evidence.

Deterministic analysis of metadata, languages, manifests, file structure and authorship. Repository content is
untrusted: it is parsed, never executed, and never allowed to change instructions. Output is "possible evidence"
(status at most `evidence_submitted`), with an explicit list of limitations.
"""

from __future__ import annotations

import re
from typing import Any

DEPENDENCY_SKILLS = {
    "pandas": ["pandas", "data-cleaning"], "numpy": ["numpy"], "scikit-learn": ["scikit-learn", "supervised-learning"],
    "sklearn": ["scikit-learn"], "xgboost": ["xgboost"], "lightgbm": ["xgboost"], "fastapi": ["fastapi", "rest-apis"],
    "flask": ["flask", "rest-apis"], "django": ["rest-apis"], "sqlalchemy": ["sql", "postgresql"],
    "psycopg": ["postgresql"], "psycopg2": ["postgresql"], "psycopg2-binary": ["postgresql"], "pytest": ["testing"],
    "matplotlib": ["data-visualization"], "seaborn": ["data-visualization"], "plotly": ["data-visualization"],
    "shap": ["model-explainability"], "pydantic": ["fastapi"], "passlib": ["authentication"],
    "argon2-cffi": ["authentication"], "pyjwt": ["authentication"], "python-jose": ["authentication"],
    "mlflow": ["ml-pipelines"], "evidently": ["model-monitoring"], "statsmodels": ["statistics"],
    "scipy": ["statistics"], "jupyter": ["eda"],
}
MANIFESTS = {"requirements.txt", "pyproject.toml", "Pipfile", "environment.yml", "setup.py"}
LANGUAGE_SKILLS = {"Python": ["python"], "Jupyter Notebook": ["python", "eda"], "PLpgSQL": ["sql", "postgresql"],
                   "TSQL": ["sql"], "Dockerfile": ["docker"]}


def parse_dependencies(manifests: dict[str, str]) -> set[str]:
    deps: set[str] = set()
    for name, text in manifests.items():
        if name.endswith("requirements.txt") or name == "Pipfile":
            for line in text.splitlines():
                m = re.match(r"\s*([A-Za-z0-9_.\-]+)", line)
                if m and not line.strip().startswith(("#", "-")):
                    deps.add(m.group(1).lower())
        elif name.endswith("pyproject.toml") or name.endswith("environment.yml") or name.endswith("setup.py"):
            for m in re.finditer(r"[\"'\s-]([A-Za-z0-9_.\-]{2,})\s*(?:[<>=~!]=?|[\"'])", text):
                deps.add(m.group(1).lower())
    return deps


def analyze_repository(meta: dict, languages: dict[str, int], readme: str, paths: list[str],
                       manifests: dict[str, str], user_commits: int, contributors: list[dict], login: str) -> dict:
    signals: list[dict[str, Any]] = []
    skill_reasons: dict[str, list[str]] = {}

    def add(skill: str, reason: str) -> None:
        skill_reasons.setdefault(skill, [])
        if reason not in skill_reasons[skill]:
            skill_reasons[skill].append(reason)

    total_bytes = sum(languages.values()) or 1
    for lang, b in languages.items():
        share = b / total_bytes
        if share >= 0.1:
            for s in LANGUAGE_SKILLS.get(lang, []):
                add(s, f"{lang} makes up {share:.0%} of the code")
    deps = parse_dependencies(manifests)
    for d in sorted(deps):
        for s in DEPENDENCY_SKILLS.get(d, []):
            add(s, f"Declares dependency '{d}'")
    lower = [p.lower() for p in paths]
    has_tests = any(re.search(r"(^|/)(tests?/|test_[^/]+\.py$|[^/]+_test\.py$)", p) for p in lower)
    has_ci = any(p.startswith(".github/workflows/") for p in lower)
    has_docker = any(p.endswith("dockerfile") or p.endswith("docker-compose.yml") for p in lower)
    has_sql = any(p.endswith(".sql") for p in lower)
    has_migrations = any("alembic/" in p or "/migrations/" in p for p in lower)
    has_notebooks = any(p.endswith(".ipynb") for p in lower)
    if has_tests:
        add("testing", "Contains a test suite")
    if has_ci:
        add("deployment", "Has CI workflows (.github/workflows)")
        add("git", "Uses GitHub Actions")
    if has_docker:
        add("docker", "Contains a Dockerfile/compose file")
    if has_sql:
        add("sql", "Contains .sql files")
    if has_migrations:
        add("postgresql", "Contains database migrations")
    if has_notebooks:
        add("eda", "Contains Jupyter notebooks")
    if user_commits >= 5:
        add("git", f"{user_commits} commits authored by @{login} (sampled)")

    total_contrib = sum(c.get("contributions", 0) for c in contributors) or 0
    mine = next((c.get("contributions", 0) for c in contributors if c.get("login", "").lower() == login.lower()), 0)
    share = (mine / total_contrib) if total_contrib else None
    readme_words = len(readme.split())
    quality = {
        "has_readme": readme_words > 0, "readme_words": readme_words, "has_tests": has_tests, "has_ci": has_ci,
        "has_docker": has_docker, "has_license": any(p.startswith("license") for p in lower),
        "file_count": len(paths), "user_commit_sample": user_commits,
        "user_contribution_share": round(share, 2) if share is not None else None, "is_fork": meta.get("fork", False),
    }
    limitations = [
        "Language statistics and dependencies show what a repository uses, not how well you used it.",
        "Authorship is estimated from commit metadata and may not reflect who wrote each line.",
        "No repository code was executed.",
    ]
    if meta.get("fork"):
        limitations.append("This repository is a fork; original work may belong to others.")
    if share is not None and share < 0.3:
        limitations.append(f"You authored about {share:.0%} of recorded contributions.")
    for s, reasons in skill_reasons.items():
        signals.append({"skill": s, "reasons": reasons})
    strength = "weak"
    if (has_tests or has_ci) and readme_words > 80 and (share is None or share >= 0.5) and not meta.get("fork"):
        strength = "moderate"
    return {"skills": signals, "quality": quality, "evidence_strength": strength, "limitations": limitations,
            "dependencies": sorted(deps)[:100]}
