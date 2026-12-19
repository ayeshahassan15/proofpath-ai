"""Map free-text skill mentions to the curated taxonomy.

1. Exact alias / name / slug match after normalisation (high confidence).
2. TF-IDF character n-gram cosine similarity (scikit-learn) with a conservative threshold.
No match is returned rather than a wrong match.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

_NORM = re.compile(r"[^a-z0-9+#]+")


def normalize(text: str) -> str:
    return _NORM.sub(" ", text.lower()).strip()


@dataclass
class SkillEntry:
    slug: str
    name: str
    aliases: tuple[str, ...]


@dataclass
class Match:
    slug: str
    name: str
    confidence: float
    method: str  # exact|fuzzy


class SkillMatcher:
    def __init__(self, entries: list[SkillEntry], threshold: float = 0.62):
        self.entries = entries
        self.threshold = threshold
        self.exact: dict[str, SkillEntry] = {}
        labels: list[str] = []
        self.label_owner: list[SkillEntry] = []
        for e in entries:
            for label in (e.name, e.slug.replace("-", " "), *e.aliases):
                n = normalize(label)
                if n:
                    self.exact.setdefault(n, e)
                    labels.append(n)
                    self.label_owner.append(e)
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        self.matrix = self.vectorizer.fit_transform(labels) if labels else None

    def match(self, mention: str) -> Match | None:
        n = normalize(mention)
        if not n:
            return None
        if n in self.exact:
            e = self.exact[n]
            return Match(e.slug, e.name, 1.0, "exact")
        if self.matrix is None:
            return None
        sims = cosine_similarity(self.vectorizer.transform([n]), self.matrix)[0]
        idx = int(np.argmax(sims))
        if sims[idx] >= self.threshold:
            e = self.label_owner[idx]
            return Match(e.slug, e.name, round(float(sims[idx]), 3), "fuzzy")
        return None

    def find_in_text(self, text: str) -> dict[str, list[int]]:
        """Return {slug: [char offsets]} for exact label occurrences in text (word-boundary aware)."""
        found: dict[str, list[int]] = {}
        lower = text.lower()
        for label, e in self.exact.items():
            if len(label) < 2:
                continue
            # 'r', 'c' and similar would be noisy; require length>=3 unless symbol-bearing (c++, c#)
            if len(label) < 3 and not any(ch in label for ch in "+#"):
                continue
            pattern = r"(?<![a-z0-9])" + re.escape(label).replace(r"\ ", r"[\s\-_/]+") + r"(?![a-z0-9])"
            for m in re.finditer(pattern, lower):
                found.setdefault(e.slug, []).append(m.start())
        return found


@lru_cache(maxsize=1)
def _cached(entries_key: tuple) -> SkillMatcher:
    return SkillMatcher([SkillEntry(*e) for e in entries_key])


def matcher_from_db(db) -> SkillMatcher:
    from sqlalchemy import select

    from app.models import Skill

    entries = tuple(sorted((s.slug, s.name, tuple(s.aliases or [])) for s in db.scalars(select(Skill))))
    return _cached(entries)
