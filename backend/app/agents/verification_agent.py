"""Agent 9 — Verification: deterministic validators for agent outputs.

Checks evidence references, removes unsupported claims, validates challenge specs, verifies that feedback does
not contradict deterministic scores, and that recommended resources/URLs exist in the curated catalogue.
These checks are plain code — the most important verification must not depend on another LLM.
"""

from __future__ import annotations

import ast
import re
from difflib import SequenceMatcher
from typing import Any

from app.schemas.challenge import ChallengeSpec


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def quote_supported(quote: str, lines: dict[str, str], refs: list[str]) -> bool:
    if not quote:
        return False
    q = _norm(quote)
    texts = [_norm(lines[r]) for r in refs if r in lines] or [_norm(t) for t in lines.values()]
    for t in texts:
        if q in t:
            return True
        if SequenceMatcher(None, q, t).find_longest_match(0, len(q), 0, len(t)).size >= max(8, int(len(q) * 0.7)):
            return True
    return False


def verify_profile_extraction(extraction: dict, lines: list[list[str]], matcher) -> dict:
    """Drop items whose references do not exist or whose text is not present in the resume."""
    by_ref = {ref: text for ref, text in lines}
    issues: list[str] = []
    kept: dict[str, Any] = {**extraction}

    def refs_ok(item: dict) -> bool:
        refs = [r for r in item.get("source_refs", []) if r in by_ref]
        item["source_refs"] = refs
        return bool(refs)

    skills = []
    for s in extraction.get("skills", []):
        if not refs_ok(s):
            issues.append(f"Removed skill '{s.get('name')}': no valid source reference")
            continue
        if not quote_supported(s.get("evidence_quote", ""), by_ref, s["source_refs"]) and not \
                quote_supported(s.get("name", ""), by_ref, s["source_refs"]):
            issues.append(f"Removed skill '{s.get('name')}': not found in the referenced text")
            continue
        m = matcher.match(s["name"])
        s["taxonomy_slug"] = m.slug if m else None
        s["match_confidence"] = m.confidence if m else 0.0
        skills.append(s)
    kept["skills"] = skills

    for key, label_field in (("experience", "title"), ("education", "qualification"), ("projects", "name"),
                             ("certifications", "name")):
        valid = []
        for item in extraction.get(key, []):
            if not refs_ok(item):
                issues.append(f"Removed {key[:-1] if key.endswith('s') else key} '{item.get(label_field)}': "
                              "no valid source reference")
                continue
            label = item.get(label_field, "")
            if label and not quote_supported(label, by_ref, item["source_refs"]):
                issues.append(f"Removed {key} item '{label}': text not found in the resume")
                continue
            valid.append(item)
        kept[key] = valid
    return {"extraction": kept, "issues": issues, "passed": True}


BANNED_CALLS = {"eval", "exec", "compile", "__import__", "open", "input", "breakpoint", "globals", "locals"}


def static_python_check(code: str, banned_imports: list[str]) -> dict:
    """AST checks before sandbox execution. Defence in depth — the sandbox is the real isolation boundary."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {"ok": False, "syntax_error": f"Line {exc.lineno}: {exc.msg}", "violations": []}
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for n in names:
                if n.split(".")[0] in banned_imports:
                    violations.append(f"Import of '{n}' is not allowed in this challenge")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in BANNED_CALLS:
            violations.append(f"Use of '{node.func.id}()' is not allowed")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr not in ("__init__", "__name__"):
            violations.append(f"Access to dunder attribute '{node.attr}' is not allowed")
    funcs = sum(isinstance(n, ast.FunctionDef) for n in ast.walk(tree))
    lines = len([ln for ln in code.splitlines() if ln.strip()])
    return {"ok": not violations, "syntax_error": None, "violations": violations, "functions": funcs, "lines": lines}


def validate_challenge_spec(raw: dict, skill_slugs: set[str]) -> tuple[ChallengeSpec | None, list[str]]:
    issues: list[str] = []
    try:
        spec = ChallengeSpec.model_validate(raw)
    except Exception as exc:
        return None, [f"Schema validation failed: {str(exc)[:500]}"]
    if spec.skill_slug not in skill_slugs:
        issues.append(f"Unknown skill '{spec.skill_slug}'")
    hidden_blob = " ".join([spec.hidden.reference_answer, *(t.code for t in spec.hidden.tests),
                            spec.hidden.reference_sql or ""]).strip()
    visible_blob = " ".join([spec.description, spec.instructions, *spec.hints, *(v.code for v in spec.visible_tests)])
    if spec.hidden.reference_answer and len(spec.hidden.reference_answer) > 30 and \
            _norm(spec.hidden.reference_answer) in _norm(visible_blob):
        issues.append("Reference answer leaks into learner-visible text")
    if spec.hidden.reference_sql and _norm(spec.hidden.reference_sql) in _norm(visible_blob):
        issues.append("Reference SQL leaks into learner-visible text")
    if spec.language == "python":
        for t in spec.hidden.tests:
            try:
                ast.parse(t.code)
            except SyntaxError:
                issues.append(f"Hidden test '{t.name}' is not valid Python")
        if spec.starter_code:
            try:
                ast.parse(spec.starter_code)
            except SyntaxError:
                issues.append("Starter code is not valid Python")
    if spec.challenge_type == "sql":
        import sqlite3

        try:
            conn = sqlite3.connect(":memory:")
            conn.executescript(spec.hidden.sql_setup or "")
            if spec.hidden.reference_sql:
                conn.execute(spec.hidden.reference_sql).fetchall()
            conn.close()
        except sqlite3.Error as exc:
            issues.append(f"SQL setup/reference failed: {exc}")
    _ = hidden_blob
    return (spec if not issues else None), issues


def verify_feedback(feedback: dict, deterministic: dict) -> list[str]:
    """Feedback must not claim a pass when deterministic checks failed, or contradict criterion scores."""
    issues = []
    passed = deterministic.get("passed")
    summary = _norm(feedback.get("summary", ""))
    if passed is False and re.search(r"\b(perfect|all tests pass(ed)?|fully correct|100%)\b", summary):
        issues.append("Feedback claims full success but deterministic checks did not pass")
    if passed is True and re.search(r"\b(failed every|nothing (is )?correct|0%)\b", summary):
        issues.append("Feedback claims failure but deterministic checks passed")
    return issues


def verify_resource_refs(ids: list[str], catalogue: dict[str, Any]) -> tuple[list[str], list[str]]:
    valid = [i for i in ids if i in catalogue]
    return valid, [f"Unknown resource id '{i}' removed" for i in ids if i not in catalogue]


def contradictions(claims: dict[str, str], skill_status: dict[str, str]) -> list[str]:
    """Detect agent statements that a skill is 'demonstrated' when the evidence engine says otherwise."""
    out = []
    for slug, claimed in claims.items():
        actual = skill_status.get(slug, "not_assessed")
        if claimed in ("demonstrated", "independently_reviewed") and actual not in ("demonstrated",
                                                                                    "independently_reviewed"):
            out.append(f"Claimed {slug} is {claimed} but evidence status is {actual}")
    return out
