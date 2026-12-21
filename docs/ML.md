# Scoring, ML and retrieval

ProofPath keeps decisions that affect a learner's record **deterministic and explainable**. There are no trained
black-box models deciding readiness or skill status. This page documents every formula; the code is the source of
truth (`backend/app/ml/`, `backend/app/rag/`).

## Skill score and readiness (`app/ml/scoring.py`)

```
skill_score = evidence_weight(status) × performance × recency × level × prerequisites
readiness   = Σ(importance × skill_score) / Σ(importance)      over the skills the target role requires
```

| Factor | Definition |
|---|---|
| evidence weight | not assessed 0 · self-reported 0.10 · evidence submitted 0.30 · partially demonstrated 0.55 · demonstrated 0.90 · independently reviewed 1.00 |
| performance | for partially demonstrated / demonstrated: `0.75 + 0.25 × best assessment score`; otherwise 1 |
| recency | `max(0.5, 0.5 ^ (age_days / 365))`, from the most recent evidence |
| level | for assessment-backed statuses: `min(1, 0.6 + 0.4 × demonstrated_level / target_level)`; otherwise 1 |
| prerequisites | prerequisites whose mean score is below 0.5 cap the dependent skill proportionally |

A skill counts as **met** at a score of 0.55 or more. Gap severity is `(0.55 − score) / 0.55 × importance`, bucketed
into critical (≥ 0.75), high (≥ 0.5), medium (≥ 0.25) and low. The learning sequence orders gaps by severity while
keeping prerequisites first.

## Status ladder (`app/services/evidence_service.py`)

Status is recomputed from stored evidence, never set by a model:
self-reported (onboarding, resume) → evidence submitted (link, file, certificate, repository) → partially demonstrated
(assessment ≥ 0.5) → demonstrated (assessment ≥ 0.8) → independently reviewed (human reviewer). Removing evidence
recomputes the status. Written answers scored only by the keyword heuristic (no AI provider configured) count as
supporting evidence, not as a demonstration.

## Assessment outcome and adaptive difficulty (`app/ml/analytics.py`)

- Final score = Σ rubric weight × criterion score. Code and SQL criteria come from hidden tests or result-set
  comparison; AI-rated criteria are clamped to 0–1 and lower the reported confidence.
- Outcome: mastered ≥ 0.95, passed ≥ 0.80, partial ≥ 0.50, otherwise not yet.
- Next difficulty (1–4): start one level below the self-reported level; move up after a score ≥ 0.85 with a recent
  average ≥ 0.75; step down after two scores below 0.5 in a row; after three, recommend prerequisites first.

## Skill matching (`app/ml/skill_matching.py`)

Free-text skills (from resumes, onboarding, repositories) are mapped to the taxonomy by exact alias match, then
TF-IDF character n-gram cosine similarity (a small NumPy implementation in `app/ml/tfidf.py` that matches scikit-learn's `TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))` exactly; scikit-learn was dropped to fit the serverless bundle) with a conservative threshold. When nothing is close enough,
no match is returned; unmapped skills are shown to the learner but are not added to their record.

## Retrieval (`app/rag/`)

- Curated resources are chunked and embedded. Search is hybrid: `0.7 × cosine similarity + 0.3 × keyword overlap`,
  filtered by document type and language.
- Embedders: a local deterministic hashing embedder (`hashing-v1-384`, no network) by default; OpenAI or Gemini when
  configured. Each chunk records its embedding model and searches never mix models. Run `python -m app.cli reindex`
  after changing provider.
- With pgvector the search runs in SQL; without it, vectors are stored as JSON and scored in Python (fine for the small
  curated catalogue, not for large corpora).

## Measured quality

See [EVALUATION.md](EVALUATION.md). The formulas' weights are design choices, not fitted parameters; they have not
been validated against real hiring outcomes and should not be presented as predictive.
