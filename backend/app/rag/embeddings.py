"""Embedding providers. `hashing` is a local, deterministic baseline (no network, no key) used in development and
whenever no embedding provider is configured; OpenAI and Gemini adapters are used when configured.

The vector size is fixed by EMBEDDING_DIM for every provider so the column type never changes.
Changing provider means re-embedding (see `reindex`); vectors from different models are never mixed in one search:
each chunk stores its `embedding_model` and searches filter on it.
"""

from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError

_TOKEN = re.compile(r"[\w]+", re.UNICODE)


class Embedder(Protocol):
    model: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def _normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class HashingEmbedder:
    """Signed feature hashing of word unigrams/bigrams and character trigrams. Lexical, not semantic."""

    def __init__(self, dim: int):
        self.dim = dim
        self.model = f"hashing-v1-{dim}"

    def _features(self, text: str) -> list[str]:
        words = [w.lower() for w in _TOKEN.findall(text)]
        feats = words + [f"{a}_{b}" for a, b in zip(words, words[1:], strict=False)]
        for w in words:
            padded = f"#{w}#"
            feats.extend(padded[i:i + 3] for i in range(max(1, len(padded) - 2)))
        return feats

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for f in self._features(t):
                h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little")
                v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
            out.append(_normalize(v))
        return out


class OpenAIEmbedder:
    def __init__(self, api_key: str, model: str, dim: int):
        from openai import OpenAI

        self.client = OpenAI(api_key=api_key, timeout=30)
        self.model, self.dim = model, dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            r = self.client.embeddings.create(model=self.model, input=texts[i:i + 64], dimensions=self.dim)
            out.extend(_normalize(list(d.embedding)) for d in r.data)
        return out


class GeminiEmbedder:
    def __init__(self, api_key: str, model: str, dim: int):
        from google import genai

        self.client = genai.Client(api_key=api_key)
        self.model, self.dim = model, dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        from google.genai import types

        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            r = self.client.models.embed_content(
                model=self.model, contents=texts[i:i + 64],
                config=types.EmbedContentConfig(output_dimensionality=self.dim),
            )
            out.extend(_normalize(list(e.values)) for e in r.embeddings)
        return out


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    if s.embedding_provider == "openai":
        if not s.openai_api_key:
            raise ServiceUnavailableError("EMBEDDING_PROVIDER=openai but OPENAI_API_KEY is not set")
        return OpenAIEmbedder(s.openai_api_key, s.openai_embedding_model, s.embedding_dim)
    if s.embedding_provider == "gemini":
        if not s.google_api_key:
            raise ServiceUnavailableError("EMBEDDING_PROVIDER=gemini but GOOGLE_API_KEY is not set")
        return GeminiEmbedder(s.google_api_key, s.gemini_embedding_model, s.embedding_dim)
    return HashingEmbedder(s.embedding_dim)
