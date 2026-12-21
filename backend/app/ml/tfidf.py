"""Character n-gram TF-IDF, a dependency-free equivalent of
`sklearn.feature_extraction.text.TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))` with its defaults
(lowercase, raw term counts, smooth idf, L2 normalisation). Replaces scikit-learn + SciPy (~160 MB), which
kept the API over the serverless bundle limit. `tests/test_tfidf.py` checks parity with scikit-learn when it
is installed.
"""

from __future__ import annotations

import math
from collections import Counter

import numpy as np


def char_wb_ngrams(text: str, min_n: int = 2, max_n: int = 4) -> list[str]:
    out: list[str] = []
    for word in text.lower().split():
        w = f" {word} "
        w_len = len(w)
        for n in range(min_n, max_n + 1):
            offset = 0
            out.append(w[offset:offset + n])
            while offset + n < w_len:
                offset += 1
                out.append(w[offset:offset + n])
            if offset == 0:  # word shorter than n: counted once, as in scikit-learn
                break
    return out


class CharTfidf:
    def __init__(self, min_n: int = 2, max_n: int = 4):
        self.min_n, self.max_n = min_n, max_n
        self.vocab: dict[str, int] = {}
        self.idf = np.zeros(0, dtype=np.float64)

    def fit_transform(self, docs: list[str]) -> np.ndarray:
        counts = [Counter(char_wb_ngrams(d, self.min_n, self.max_n)) for d in docs]
        df: Counter[str] = Counter()
        for c in counts:
            df.update(c.keys())
        self.vocab = {g: i for i, g in enumerate(sorted(df))}
        n_docs = len(docs)
        self.idf = np.array([math.log((1 + n_docs) / (1 + df[g])) + 1.0 for g in sorted(df)], dtype=np.float64)
        return self._vectors(counts)

    def transform(self, docs: list[str]) -> np.ndarray:
        return self._vectors([Counter(char_wb_ngrams(d, self.min_n, self.max_n)) for d in docs])

    def _vectors(self, counts: list[Counter[str]]) -> np.ndarray:
        m = np.zeros((len(counts), len(self.vocab)), dtype=np.float64)
        for row, c in enumerate(counts):
            for g, k in c.items():
                j = self.vocab.get(g)
                if j is not None:
                    m[row, j] = k
        m *= self.idf
        norms = np.linalg.norm(m, axis=1, keepdims=True)
        np.divide(m, norms, out=m, where=norms > 0)
        return m
