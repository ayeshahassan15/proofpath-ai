"""Deterministic, explainable career-readiness scoring.

No LLM is involved. Every number shown to users can be reproduced from this module and the stored records.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import datetime

from app.database.base import utcnow
from app.models.evidence import SkillStatus


@dataclass(frozen=True)
class ScoringConfig:
    # How much each evidence status contributes (0..1) before performance and recency adjustments.
    evidence_weights: dict[str, float] = field(default_factory=lambda: {
        SkillStatus.not_assessed: 0.0,
        SkillStatus.self_reported: 0.10,
        SkillStatus.evidence_submitted: 0.30,
        SkillStatus.partially_demonstrated: 0.55,
        SkillStatus.demonstrated: 0.90,
        SkillStatus.independently_reviewed: 1.00,
    })
    # Evidence older than this loses value: factor = max(floor, 0.5 ** (age_days / half_life)).
    recency_half_life_days: int = 365
    recency_floor: float = 0.5
    # Prerequisites with mean score below this threshold cap the dependent skill proportionally.
    prerequisite_threshold: float = 0.5
    # Skill counted as "met" when its score reaches this value.
    met_threshold: float = 0.55
    mastery_pass_score: float = 0.8  # assessment score needed to count as demonstrated
    partial_pass_score: float = 0.5


DEFAULT_CONFIG = ScoringConfig()


@dataclass
class SkillInput:
    skill_id: str
    slug: str
    name: str
    importance: float
    target_level: int
    is_core: bool
    status: str = SkillStatus.not_assessed
    best_score: float | None = None
    demonstrated_level: int | None = None
    last_verified_at: datetime | None = None
    prerequisites: list[str] = field(default_factory=list)  # slugs
    evidence_count: int = 0


@dataclass
class SkillScore:
    slug: str
    name: str
    importance: float
    target_level: int
    is_core: bool
    status: str
    evidence_weight: float
    performance_factor: float
    recency_factor: float
    level_factor: float
    prerequisite_factor: float
    score: float
    contribution: float  # share of the overall readiness (0..1)
    gap_severity: str  # none|low|medium|high|critical
    next_action: str
    weak_prerequisites: list[str]
    evidence_count: int


@dataclass
class ReadinessReport:
    overall: float
    core_coverage: float
    met_count: int
    total: int
    skills: list[SkillScore]
    config: dict
    formula: str

    def as_dict(self) -> dict:
        return asdict(self)


FORMULA = (
    "skill_score = evidence_weight(status) × performance_factor × recency_factor × level_factor × "
    "prerequisite_factor; readiness = Σ(importance × skill_score) / Σ(importance)"
)


def _recency(last: datetime | None, cfg: ScoringConfig, now: datetime) -> float:
    if last is None:
        return 1.0
    if last.tzinfo is None:
        last = last.replace(tzinfo=now.tzinfo)
    age_days = max((now - last).days, 0)
    return max(cfg.recency_floor, math.pow(0.5, age_days / cfg.recency_half_life_days))


def _performance(status: str, best: float | None) -> float:
    # Only assessment-backed statuses are adjusted by performance.
    if status in (SkillStatus.partially_demonstrated, SkillStatus.demonstrated) and best is not None:
        return 0.75 + 0.25 * max(0.0, min(1.0, best))
    return 1.0


def _level_factor(status: str, demonstrated: int | None, target: int) -> float:
    if status not in (SkillStatus.partially_demonstrated, SkillStatus.demonstrated):
        return 1.0
    if demonstrated is None:
        return 1.0
    return min(1.0, 0.6 + 0.4 * (demonstrated / max(target, 1)))


def _severity(importance: float, score: float, cfg: ScoringConfig) -> str:
    gap = max(0.0, cfg.met_threshold - score) / cfg.met_threshold if score < cfg.met_threshold else 0.0
    if gap == 0:
        return "none"
    weighted = gap * importance
    if weighted >= 0.75:
        return "critical"
    if weighted >= 0.5:
        return "high"
    if weighted >= 0.25:
        return "medium"
    return "low"


def _next_action(s: SkillInput, weak_prereqs: list[str]) -> str:
    if weak_prereqs:
        return f"Strengthen prerequisites first: {', '.join(weak_prereqs)}"
    return {
        SkillStatus.not_assessed: "Take a short assessment or add evidence for this skill",
        SkillStatus.self_reported: "Prove it: complete a practical assessment",
        SkillStatus.evidence_submitted: "Complete an assessment to turn evidence into demonstration",
        SkillStatus.partially_demonstrated: "Retake at the target level or complete a project milestone",
        SkillStatus.demonstrated: "Maintain: build a portfolio project or request independent review",
        SkillStatus.independently_reviewed: "Strong evidence — keep it current",
    }.get(s.status, "Take an assessment")


def compute_readiness(inputs: list[SkillInput], cfg: ScoringConfig = DEFAULT_CONFIG,
                      now: datetime | None = None) -> ReadinessReport:
    now = now or utcnow()
    base: dict[str, float] = {}
    parts: dict[str, tuple[float, float, float, float]] = {}
    for s in inputs:
        ew = cfg.evidence_weights.get(SkillStatus(s.status), 0.0)
        pf = _performance(s.status, s.best_score)
        rf = _recency(s.last_verified_at, cfg, now) if ew > 0 else 1.0
        lf = _level_factor(s.status, s.demonstrated_level, s.target_level)
        parts[s.slug] = (ew, pf, rf, lf)
        base[s.slug] = ew * pf * rf * lf

    total_importance = sum(s.importance for s in inputs) or 1.0
    results: list[SkillScore] = []
    weighted_sum = 0.0
    for s in inputs:
        ew, pf, rf, lf = parts[s.slug]
        prereq_scores = [base[p] for p in s.prerequisites if p in base]
        weak = [p for p in s.prerequisites if p in base and base[p] < cfg.prerequisite_threshold]
        prereq_factor = 1.0
        if prereq_scores:
            prereq_factor = min(1.0, (sum(prereq_scores) / len(prereq_scores)) / cfg.prerequisite_threshold)
            # weak foundations cap advanced skills but never erase demonstrated work entirely
            prereq_factor = max(prereq_factor, 0.5) if base[s.slug] > 0 else prereq_factor
        score = round(base[s.slug] * prereq_factor, 4)
        contribution = s.importance * score / total_importance
        weighted_sum += s.importance * score
        results.append(SkillScore(
            slug=s.slug, name=s.name, importance=s.importance, target_level=s.target_level, is_core=s.is_core,
            status=str(s.status), evidence_weight=ew, performance_factor=round(pf, 4), recency_factor=round(rf, 4),
            level_factor=round(lf, 4), prerequisite_factor=round(prereq_factor, 4), score=score,
            contribution=round(contribution, 4), gap_severity=_severity(s.importance, score, cfg),
            next_action=_next_action(s, weak), weak_prerequisites=weak, evidence_count=s.evidence_count,
        ))
    core = [r for r in results if r.is_core]
    met = [r for r in results if r.score >= cfg.met_threshold]
    return ReadinessReport(
        overall=round(weighted_sum / total_importance, 4),
        core_coverage=round(sum(1 for r in core if r.score >= cfg.met_threshold) / len(core), 4) if core else 0.0,
        met_count=len(met), total=len(results), skills=results,
        config={"evidence_weights": {str(k): v for k, v in cfg.evidence_weights.items()},
                "recency_half_life_days": cfg.recency_half_life_days, "recency_floor": cfg.recency_floor,
                "prerequisite_threshold": cfg.prerequisite_threshold, "met_threshold": cfg.met_threshold},
        formula=FORMULA,
    )


SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "none": 4}


def learning_sequence(report: ReadinessReport, prereq_map: dict[str, list[str]]) -> list[str]:
    """Topologically ordered list of skills with gaps: prerequisites first, then by severity × importance."""
    gaps = {s.slug: s for s in report.skills if s.gap_severity != "none"}
    ordered: list[str] = []
    visiting: set[str] = set()

    def visit(slug: str) -> None:
        if slug in ordered or slug in visiting or slug not in gaps:
            return
        visiting.add(slug)
        for p in prereq_map.get(slug, []):
            visit(p)
        visiting.discard(slug)
        ordered.append(slug)

    for s in sorted(gaps.values(), key=lambda x: (SEVERITY_ORDER[x.gap_severity], -x.importance)):
        visit(s.slug)
    return ordered
