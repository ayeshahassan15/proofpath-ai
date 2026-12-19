"""Assessment performance analysis and adaptive difficulty (transparent rules, no trained model).

There is not enough real data to train a predictive model responsibly, so adaptation uses explicit thresholds.
"""

from __future__ import annotations

from dataclasses import dataclass

PREFERENCE_START = {"easy": 1, "medium": 2, "hard": 3}


@dataclass
class Attempt:
    score: float
    difficulty: int
    challenge_type: str
    template_slug: str | None = None


@dataclass
class Adaptation:
    difficulty: int
    action: str  # start|advance|hold|step_back|prerequisite
    reason: str
    recommend_prerequisites: bool = False
    simpler_explanations: bool = False


def next_difficulty(history: list[Attempt], *, preference: str = "adaptive", self_level: int | None = None,
                    demonstrated_level: int | None = None) -> Adaptation:
    """history: most recent first, for one skill."""
    if not history:
        if preference in PREFERENCE_START:
            d = PREFERENCE_START[preference]
            return Adaptation(d, "start", f"Starting at your preferred difficulty ({preference}).")
        start = demonstrated_level or (max(1, (self_level or 1) - 1) if self_level else 1)
        return Adaptation(min(start, 4), "start", "Starting one level below your self-reported level so we can "
                                                  "calibrate." if self_level else "Starting with a foundational "
                                                                                  "challenge.")
    last = history[0]
    recent = history[:3]
    avg = sum(a.score for a in recent) / len(recent)
    fails = 0
    for a in history:
        if a.score < 0.5:
            fails += 1
        else:
            break
    if fails >= 3:
        return Adaptation(max(1, last.difficulty - 1), "prerequisite",
                          "Three attempts in a row below 50%: practise the prerequisite skills first, then retry an "
                          "easier variant.", recommend_prerequisites=True, simpler_explanations=True)
    if fails == 2:
        return Adaptation(max(1, last.difficulty - 1), "step_back",
                          "Two attempts below 50%: stepping down a level with simpler explanations.",
                          simpler_explanations=True)
    if last.score >= 0.85 and avg >= 0.75:
        if last.difficulty >= 4:
            return Adaptation(4, "hold", "You are performing strongly at the highest level — try a portfolio project.")
        return Adaptation(last.difficulty + 1, "advance", f"Scored {last.score:.0%}: moving up to a harder challenge.")
    return Adaptation(last.difficulty, "hold", "Keep practising at this level with a different example.")


def pick_unseen(candidates: list[dict], seen_slugs: set[str]) -> list[dict]:
    """Prefer challenges the learner has not attempted, to avoid endless repetition."""
    unseen = [c for c in candidates if c.get("slug") not in seen_slugs]
    return unseen or candidates


def outcome_for(score: float, mastery: float = 0.8, partial: float = 0.5) -> str:
    if score >= 0.95:
        return "mastered"
    if score >= mastery:
        return "passed"
    if score >= partial:
        return "partial"
    return "not_yet"
