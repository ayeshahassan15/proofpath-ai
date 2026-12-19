"""Ingestion and hybrid retrieval over `retrieval_documents` / `document_chunks`.

- Vector search uses pgvector when the extension is installed, otherwise cosine similarity in numpy over the
  metadata-filtered candidates (fine for the curated catalogue size; documented as a scaling limit).
- Hybrid ranking = 0.7 × vector similarity + 0.3 × keyword overlap.
- Owner isolation: a search only sees global documents (owner NULL) and the caller's own documents.
- Retrieved text is untrusted: callers must wrap it with `wrap_untrusted` before putting it in a prompt.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import asdict, dataclass

import numpy as np
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.base import VECTOR_STATE
from app.models import DocumentChunk, LearningResource, RetrievalDocument
from app.rag.chunking import approx_tokens, chunk_text
from app.rag.embeddings import get_embedder

_WORD = re.compile(r"\w+", re.UNICODE)
MAX_CANDIDATES = 5000


@dataclass
class Hit:
    document_id: str
    chunk_id: str
    title: str
    url: str | None
    source: str
    source_key: str
    skill: str | None
    track: str | None
    language: str
    difficulty: int | None
    text: str
    score: float
    vector_score: float
    keyword_score: float
    meta: dict

    def as_dict(self) -> dict:
        return asdict(self)


def ingest(db: Session, *, source: str, source_key: str, title: str, text: str, url: str | None = None,
           owner_user_id: uuid.UUID | None = None, language: str = "en", skill: str | None = None,
           track: str | None = None, difficulty: int | None = None, doc_type: str = "resource",
           license: str | None = None, meta: dict | None = None) -> RetrievalDocument:
    """Insert or update a document; re-chunks and re-embeds only when the content changed."""
    embedder = get_embedder()
    digest = hashlib.sha256(f"{embedder.model}\n{title}\n{text}".encode()).hexdigest()
    owner_clause = (RetrievalDocument.owner_user_id.is_(None) if owner_user_id is None
                    else RetrievalDocument.owner_user_id == owner_user_id)
    doc = db.scalar(select(RetrievalDocument).where(RetrievalDocument.source_key == source_key, owner_clause))
    if doc is None:
        doc = RetrievalDocument(source=source, source_key=source_key, owner_user_id=owner_user_id, title=title,
                                content_hash="")
        db.add(doc)
    doc.title, doc.url, doc.language, doc.skill, doc.track = title, url, language, skill, track
    doc.difficulty, doc.doc_type, doc.license, doc.meta = difficulty, doc_type, license, meta or {}
    if doc.content_hash == digest:
        return doc
    doc.content_hash = digest
    doc.chunks.clear()
    db.flush()
    pieces = chunk_text(f"{title}\n\n{text}")
    vectors = embedder.embed(pieces) if pieces else []
    for i, (piece, vec) in enumerate(zip(pieces, vectors, strict=True)):
        doc.chunks.append(DocumentChunk(owner_user_id=owner_user_id, chunk_index=i, text=piece,
                                        token_count=approx_tokens(piece), embedding=vec,
                                        embedding_model=embedder.model))
    db.flush()
    return doc


def resource_text(r: LearningResource) -> str:
    return (f"{r.description}\nSource: {r.source}. Type: {r.resource_type}. Skills: {', '.join(r.skills)}. "
            f"Level {r.level}.")


def index_resources(db: Session) -> int:
    """Index every active curated learning resource into the global knowledge base."""
    n = 0
    for r in db.scalars(select(LearningResource).where(LearningResource.is_active.is_(True))):
        ingest(db, source="learning_resource", source_key=f"resource:{r.id}", title=r.title, text=resource_text(r),
               url=r.url, language=r.language, skill=r.skills[0] if r.skills else None,
               track=",".join(r.tracks), difficulty=r.level, doc_type="resource", license=r.license,
               meta={"resource_id": str(r.id), "source": r.source, "skills": r.skills, "tracks": r.tracks, "type": r.resource_type,
                     "trust": r.trust, "free": r.is_free, "minutes": r.estimated_minutes})
        n += 1
    return n


def _keyword_score(q: set[str], text: str) -> float:
    if not q:
        return 0.0
    words = {w.lower() for w in _WORD.findall(text)}
    return len(q & words) / len(q)


def search(db: Session, query: str, *, user_id: uuid.UUID | None = None, k: int = 5,
           skill: str | None = None, skills: list[str] | None = None, track: str | None = None,
           language: str | None = None, max_difficulty: int | None = None, doc_type: str | None = None,
           min_score: float = 0.0) -> list[Hit]:
    embedder = get_embedder()
    qvec = np.asarray(embedder.embed([query])[0], dtype=np.float32)
    stmt = (select(DocumentChunk, RetrievalDocument).join(RetrievalDocument)
            .where(DocumentChunk.embedding_model == embedder.model))
    if user_id is None:
        stmt = stmt.where(DocumentChunk.owner_user_id.is_(None))
    else:
        stmt = stmt.where(or_(DocumentChunk.owner_user_id.is_(None), DocumentChunk.owner_user_id == user_id))
    if skill:
        skills = [*(skills or []), skill]
    if skills:
        stmt = stmt.where(RetrievalDocument.skill.in_(skills) | or_(
            *[RetrievalDocument.meta["skills"].as_string().contains(f'"{s}"') for s in skills]))
    if track:
        stmt = stmt.where(or_(RetrievalDocument.track.is_(None), RetrievalDocument.track.contains(track)))
    if language:
        stmt = stmt.where(RetrievalDocument.language == language)
    if max_difficulty:
        stmt = stmt.where(or_(RetrievalDocument.difficulty.is_(None), RetrievalDocument.difficulty <= max_difficulty))
    if doc_type:
        stmt = stmt.where(RetrievalDocument.doc_type == doc_type)

    if VECTOR_STATE["backend"] == "pgvector" and db.bind is not None and db.bind.dialect.name == "postgresql":
        # The column is a TypeDecorator (JSON fallback), so pgvector's comparator methods are not attached to it;
        # use the cosine-distance operator directly.
        from pgvector.sqlalchemy import Vector
        from sqlalchemy import Float, cast

        distance = DocumentChunk.embedding.op("<=>", return_type=Float)(
            cast(qvec.tolist(), Vector(VECTOR_STATE["dim"])))
        stmt = stmt.order_by(distance).limit(k * 4)
    else:
        stmt = stmt.limit(MAX_CANDIDATES)
    rows = db.execute(stmt).all()
    if not rows:
        return []
    mat = np.asarray([c.embedding for c, _ in rows], dtype=np.float32)
    sims = mat @ qvec
    qwords = {w.lower() for w in _WORD.findall(query)}
    best: dict[str, Hit] = {}
    for (chunk, doc), sim in zip(rows, sims, strict=True):
        kw = _keyword_score(qwords, chunk.text)
        score = round(0.7 * float(sim) + 0.3 * kw, 4)
        if score < min_score:
            continue
        key = str(doc.id)
        if key in best and best[key].score >= score:
            continue  # one hit per document (its best chunk)
        best[key] = Hit(str(doc.id), str(chunk.id), doc.title, doc.url, doc.source, doc.source_key, doc.skill,
                        doc.track, doc.language, doc.difficulty, chunk.text, score, round(float(sim), 4),
                        round(kw, 4), doc.meta or {})
    return sorted(best.values(), key=lambda h: -h.score)[:k]


def resources_for_skill(db: Session, skill_slug: str, skill_name: str, *, language: str = "en",
                        level: int | None = None, k: int = 3, user_id: uuid.UUID | None = None) -> list[dict]:
    """Retrieve curated resources for a skill: preferred language first, then English. Returns catalogue entries
    (id, title, url, source...) taken from the database — never from model output."""
    query = f"{skill_name} {skill_slug.replace('-', ' ')}"
    hits = search(db, query, user_id=user_id, skill=skill_slug, language=language, k=k, doc_type="resource",
                  max_difficulty=(level + 1) if level else None)
    if len(hits) < k and language != "en":
        hits += [h for h in search(db, query, user_id=user_id, skill=skill_slug, language="en", k=k,
                                   doc_type="resource", max_difficulty=(level + 1) if level else None)
                 if h.document_id not in {x.document_id for x in hits}]
    out = []
    for h in hits[:k]:
        rid = h.meta.get("resource_id")
        if not rid:
            continue
        out.append({"id": rid, "title": h.title, "url": h.url, "source": h.meta.get("source"), "type": h.meta.get("type"),
                    "language": h.language, "level": h.difficulty, "minutes": h.meta.get("minutes"),
                    "free": h.meta.get("free", True), "score": h.score})
    return out
