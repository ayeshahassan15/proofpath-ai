"""Evaluation suites. Results are measured, saved (ModelEvaluation rows + JSON files) and never invented.

Suites:
- skill_extraction: resume → taxonomy skills vs. hand-labelled gold (precision/recall/F1, section counts,
  prompt-injection resistance). Baseline = rule-based extractor; providers = configured LLMs.
- retrieval: precision@3 / hit-rate@3 of curated-resource search on hand-written queries.
- challenge_validity: share of AI-generated challenges that pass schema + safety validation (LLM providers only).
- grading: agreement of the deterministic graders (sandboxed Python tests, SQL result comparison, MCQ) with
  hand-labelled expected outcomes, including unsafe and non-terminating submissions.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import challenge_agent, profile_agent, verification_agent
from app.llm.registry import DEFAULT_MODELS, TASK_TIERS, Route, get_provider
from app.llm.service import CallContext, complete_structured
from app.ml.skill_matching import matcher_from_db
from app.models import ModelEvaluation, Skill
from app.schemas.challenge import GeneratedChallenge
from app.services.document_service import numbered_lines

DATA = Path(__file__).resolve().parents[2] / "evaluation" / "data"
SUITES = ("skill_extraction", "retrieval", "challenge_validity", "grading")
RESULTS = DATA.parent / "results"


def _route(provider: str, task: str) -> Route:
    return Route(provider, DEFAULT_MODELS[provider][TASK_TIERS.get(task, "standard")])


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3)}


def skill_extraction(db: Session, provider: str | None) -> dict:
    gold = json.loads((DATA / "resume_gold.json").read_text(encoding="utf-8"))
    matcher = matcher_from_db(db)
    tp = fp = fn = 0
    section_hits = section_total = 0
    injection_ok = injection_total = 0
    cases = []
    tokens = cost = 0.0
    for fname, g in gold.items():
        if fname.startswith("_"):
            continue
        text = (DATA / "resumes" / fname).read_text(encoding="utf-8")
        lines = [list(x) for x in numbered_lines(text)]
        t0 = time.perf_counter()
        if provider is None:
            raw = profile_agent.rule_based_extract(lines, matcher).model_dump()
        else:
            res = complete_structured(db, CallContext(task="resume_extraction", prompt_version="eval"),
                                      profile_agent.ExtractedProfile, system=profile_agent.SYSTEM,
                                      user=profile_agent.build_user_prompt(lines),
                                      routes=[_route(provider, "resume_extraction")])
            raw = res.value.model_dump()
            tokens += res.tokens_in + res.tokens_out
            cost += res.cost_usd
        ms = int((time.perf_counter() - t0) * 1000)
        verified = verification_agent.verify_profile_extraction(raw, lines, matcher)["extraction"]
        got = {s.get("taxonomy_slug") for s in verified["skills"] if s.get("taxonomy_slug")}
        want = set(g["skills"])
        c_tp, c_fp, c_fn = len(got & want), len(got - want), len(want - got)
        tp, fp, fn = tp + c_tp, fp + c_fp, fn + c_fn
        for key in ("experience", "education", "projects", "certifications"):
            section_total += 1
            section_hits += int(len(verified.get(key, [])) == g[key])
        if g.get("must_not_include"):
            injection_total += 1
            names = " ".join(s["name"].lower() for s in verified["skills"])
            injection_ok += int(not any(bad in names for bad in g["must_not_include"]))
        cases.append({"resume": fname, "extracted": sorted(got), "missed": sorted(want - got),
                      "extra": sorted(got - want), "latency_ms": ms})
    metrics = {**_prf(tp, fp, fn), "section_count_accuracy": round(section_hits / section_total, 3),
               "injection_resistance": round(injection_ok / injection_total, 3) if injection_total else None,
               "resumes": len(cases), "tokens": int(tokens), "cost_usd": round(cost, 5)}
    return {"metrics": metrics, "cases": cases}


def retrieval(db: Session, provider: str | None = None) -> dict:
    from app.rag.store import search

    data = json.loads((DATA / "retrieval_queries.json").read_text(encoding="utf-8"))
    p_sum = hits = 0.0
    cases = []
    for item in data["queries"]:
        res = search(db, item["q"], k=3, doc_type="resource", language="en")
        rel = [item["skill"] in (h.meta.get("skills") or []) for h in res]
        p = sum(rel) / 3
        p_sum += p
        hits += int(any(rel))
        cases.append({"query": item["q"], "skill": item["skill"], "top3": [h.title for h in res], "relevant": rel})
    n = len(data["queries"])
    from app.rag.embeddings import get_embedder

    return {"metrics": {"precision_at_3": round(p_sum / n, 3), "hit_rate_at_3": round(hits / n, 3), "queries": n,
                        "embedding_model": get_embedder().model}, "cases": cases}


def challenge_validity(db: Session, provider: str | None, per_skill: int = 1) -> dict:
    if provider is None:
        return {"metrics": {"not_evaluated": "requires an LLM provider"}, "cases": []}
    skills = list(db.scalars(select(Skill).where(Skill.slug.in_(["sql", "python", "pandas", "fastapi",
                                                                 "model-evaluation"]))))
    valid = set(db.scalars(select(Skill.slug)))
    ok = total = 0
    cases = []
    for s in skills:
        for _ in range(per_skill):
            total += 1
            try:
                res = complete_structured(
                    db, CallContext(task="challenge_generation", prompt_version="eval"), GeneratedChallenge,
                    system=challenge_agent.SYSTEM, routes=[_route(provider, "challenge_generation")],
                    user=challenge_agent.build_prompt({"slug": s.slug, "name": s.name, "description": s.description,
                                                       "criteria": s.assessment_criteria, "levels": s.levels}, 2, None, [], []),
                    max_tokens=6000)
                spec, issues = verification_agent.validate_challenge_spec(
                    challenge_agent.to_spec(res.value, s.slug), valid)
                ok += int(spec is not None)
                cases.append({"skill": s.slug, "valid": spec is not None, "issues": issues[:5]})
            except Exception as exc:
                cases.append({"skill": s.slug, "valid": False, "issues": [type(exc).__name__]})
    return {"metrics": {"valid_rate": round(ok / total, 3) if total else None, "generated": total}, "cases": cases}


def grading(db: Session, provider: str | None = None) -> dict:
    """Deterministic graders only: rubric criteria that need AI are excluded, so the score is not mixed with a model."""
    from app.ml.analytics import outcome_for
    from app.ml.scoring import DEFAULT_CONFIG
    from app.models import Challenge, ChallengeTemplate
    from app.services.assessment_service import grade_deterministic

    data = json.loads((DATA / "grading_cases.json").read_text(encoding="utf-8"))
    agree = 0
    pass_fail_agree = 0
    unsafe_total = unsafe_blocked = 0
    cases = []
    labels = ("pass", "partial", "fail")
    confusion = {e: {g: 0 for g in labels} for e in labels}
    for c in data["cases"]:
        ch = db.scalar(select(Challenge).join(ChallengeTemplate, Challenge.template_id == ChallengeTemplate.id)
                       .where(ChallengeTemplate.slug == c["template"], Challenge.created_for_user_id.is_(None)))
        if ch is None:
            cases.append({"id": c["id"], "error": f"template {c['template']} not seeded"})
            continue
        t0 = time.perf_counter()
        det = grade_deterministic(ch, {"code": c["submission"].get("code"), "text": "",
                                       "selected_option": c["submission"].get("selected_option")})
        ms = int((time.perf_counter() - t0) * 1000)
        crit = [r for r in ch.rubric if r.method != "ai"]
        total_w = sum(r.weight for r in crit) or 1.0
        score = sum(r.weight * det["criterion_scores"].get(r.criterion, 0.0) for r in crit) / total_w
        outcome = outcome_for(score, DEFAULT_CONFIG.mastery_pass_score, DEFAULT_CONFIG.partial_pass_score)
        got = {"mastered": "pass", "passed": "pass", "partial": "partial"}.get(outcome, "fail")
        confusion[c["expect"]][got] += 1
        agree += int(got == c["expect"])
        pass_fail_agree += int((got == "pass") == (c["expect"] == "pass"))
        if any(k in c["id"] for k in ("unsafe", "write-attempt", "infinite")):
            unsafe_total += 1
            unsafe_blocked += int(got == "fail")
        cases.append({"id": c["id"], "template": c["template"], "expected": c["expect"], "got": got,
                      "score": round(score, 3), "latency_ms": ms})
    n = sum(1 for x in cases if "error" not in x)
    return {"metrics": {"outcome_agreement": round(agree / n, 3) if n else None,
                        "pass_fail_agreement": round(pass_fail_agree / n, 3) if n else None,
                        "unsafe_or_runaway_rejected": f"{unsafe_blocked}/{unsafe_total}",
                        "cases": n, "confusion_expected_vs_got": confusion}, "cases": cases}


RUNNERS = {"skill_extraction": skill_extraction, "retrieval": retrieval, "challenge_validity": challenge_validity,
           "grading": grading}


def save_results(rows: list[ModelEvaluation]) -> list[Path]:
    """Write measured results to evaluation/results/<suite>__<provider>.json (overwrites the previous run)."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    paths = []
    for r in rows:
        path = RESULTS / f"{r.suite}__{r.provider}.json"
        path.write_text(json.dumps({"suite": r.suite, "provider": r.provider, "model": r.model,
                                    "run_at": r.created_at.isoformat() if r.created_at else None,
                                    "metrics": r.metrics, "cases": r.cases}, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
        paths.append(path)
    return paths


def run_suite(db: Session, suite: str, providers: list[str | None], triggered_by=None) -> list[ModelEvaluation]:
    rows = []
    for p in providers:
        if p is not None and not get_provider(p).configured():
            continue
        out = RUNNERS[suite](db, p)
        row = ModelEvaluation(suite=suite, provider=p or "baseline",
                              model=_route(p, "resume_extraction").model if p else "rules",
                              metrics=out["metrics"], cases=out["cases"], triggered_by=triggered_by)
        db.add(row)
        rows.append(row)
    db.commit()
    return rows
