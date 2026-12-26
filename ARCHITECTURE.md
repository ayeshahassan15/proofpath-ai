# ProofPath AI — Architecture

> Learn it. Build it. Prove it.

This document describes how ProofPath AI is put together. It is kept in sync with the code; when the two
disagree, the code wins and this file should be fixed.

## 1. Guiding principles

1. **Evidence over claims.** A skill on a CV is *self-reported*. Status only moves up when the platform has
   evidence for it, and every status change is traceable to a stored evidence record.
2. **Deterministic core, AI at the edges.** Readiness scores, skill status transitions, grading of code and SQL
   and ownership checks are plain Python. LLMs extract, explain, generate and give feedback; their output is
   validated with Pydantic and never written to critical tables without application-level checks.
3. **Modular monolith.** One FastAPI application with clear module boundaries, one background worker and one
   isolated code-execution sandbox. No microservice sprawl.
4. **Provider independence.** OpenAI, Anthropic and Gemini sit behind one interface with task-based routing,
   fallbacks and usage tracking. A clearly labelled mock provider exists only for development and tests.
5. **Honesty in the UI.** Every metric is either derived from stored user activity or from a documented formula.
   AI-generated assessments are labelled as such and are never presented as accreditation.

## 2. System overview

```mermaid
flowchart LR
  subgraph Browser
    UI[Next.js app<br/>React + TypeScript]
  end
  subgraph Vercel
    NX[Next.js server<br/>/api proxy rewrite]
  end
  subgraph Backend["Backend (Render / Docker)"]
    API[FastAPI modular monolith]
    WK[Background worker<br/>Postgres job queue]
    LG[LangGraph workflows]
    LLM[LLM provider layer]
    RAG[RAG retrieval]
    ML[Deterministic scoring + ML]
  end
  SB[Code sandbox service<br/>no network, CPU/mem/time limits]
  PG[(PostgreSQL + pgvector)]
  RD[(Redis<br/>rate limits)]
  EXT[OpenAI / Anthropic / Gemini<br/>GitHub API / ESCO / O*NET]

  UI --> NX --> API
  API --> LG --> LLM --> EXT
  LG --> RAG --> PG
  API --> ML
  API --> PG
  API --> RD
  WK --> PG
  API -->|grading requests| SB
  API --> EXT
```

* The browser only ever talks to the Next.js origin. Next.js rewrites `/api/*` to the backend, so the session
  cookie is first-party, `httpOnly`, `Secure` and `SameSite=Lax`. No API key ever reaches the browser.
* The sandbox has no route to the internet or to the database. The API sends it code, tests and data; it returns
  stdout, stderr, exit status and per-test results.

## 3. Repository layout

```
proofpath-ai/
├── backend/                 FastAPI application (Python 3.12+)
│   ├── app/
│   │   ├── main.py          app factory, middleware, routers
│   │   ├── core/            config, security, logging, exceptions, rate limiting
│   │   ├── database/        engine/session, declarative base, vector type
│   │   ├── models/          SQLAlchemy 2.x models (one module per domain)
│   │   ├── schemas/         Pydantic request/response models
│   │   ├── repositories/    data access with ownership filters
│   │   ├── services/        business logic (auth, profiles, evidence, gap, assessments …)
│   │   ├── api/v1/          routers (thin: validate → service → response)
│   │   ├── agents/          LangGraph state, nodes, graph, 9 agents
│   │   ├── llm/             provider abstraction, routing, usage/cost tracking
│   │   ├── rag/             ingestion, chunking, embeddings, retrieval
│   │   ├── ml/              skill matching, scoring, recommendations, analytics
│   │   ├── integrations/    GitHub, ESCO, O*NET clients
│   │   ├── sandbox/         client for the isolated execution service
│   │   ├── workers/         background job runner
│   │   ├── seed/            career tracks, skills, challenges, resources, demo data
│   │   └── i18n/            backend message catalogues for feedback/emails
│   ├── alembic/             migrations
│   ├── tests/               pytest suite (unit, API, AI with mock providers)
│   └── evaluation/          evaluation datasets, scripts and saved results
├── sandbox/                 isolated code-execution service (own container)
├── frontend/                Next.js App Router application
│   ├── src/app/[locale]/    localized routes (landing, auth, app, admin, public passport)
│   ├── src/components/      design-system components + feature components
│   ├── src/lib/             API client, query hooks, zod schemas, utils
│   ├── messages/            UI translations (en, ur, ar, es, fr, hi, de)
│   └── e2e/                 Playwright tests
├── docker-compose.yml       postgres(pgvector), redis, backend, worker, sandbox, frontend
├── .github/workflows/       CI (lint, type-check, tests, docker build), deploy
└── docs/                    database schema, evaluation, deployment, security notes
```

## 4. Backend

### 4.1 Layers

`api/v1` routers → `services` → `repositories` → `models`. Routers handle HTTP concerns only. Services hold the
business rules and are the only layer that writes. Repositories always take the acting `user_id` and filter
by it, which is the main defence against cross-account access (tested in `tests/test_isolation.py`).

Responses use a consistent envelope for lists: `{ "items": [...], "total": n, "page": p, "page_size": s }`.
Errors use `{ "error": { "code": "...", "message": "...", "details": {...} } }` with the right HTTP status.

### 4.2 Authentication and authorization

* Email + password; passwords hashed with **Argon2id** (`argon2-cffi`).
* Sessions are opaque random tokens. Only a SHA-256 hash is stored in `user_sessions`, with expiry, IP hash and
  user agent. Logout and "log out everywhere" revoke rows.
* Cookie `pp_session` (`httpOnly`, `Secure` in production, `SameSite=Lax`) plus a double-submit CSRF token
  (`pp_csrf` cookie echoed in `X-CSRF-Token`) for every state-changing request.
* Email verification uses a 6-digit one-time code sent at sign-up (`services/email_verification.py`). The code is stored
  hashed, works for 10 minutes and 5 tries, and at most 5 codes are sent per hour; these limits live in the database.
  Until it is entered, `get_current_user()` answers every app endpoint with 403 `email_not_verified`; only the account
  endpoints that use `get_session_user()` work. Sign-up also rejects domains that cannot receive mail (DNS check).
  All of this is active only when SMTP is configured; without it, accounts work unverified. Known temporary-inbox
  services are always refused at sign-up (`disposable-email-domains` package).
* Password reset uses a single-use, hashed, expiring link. Opening it also counts as verifying the address. Without
  SMTP the reset email is written to the server log in development only.
* Roles: `learner`, `reviewer`, `admin` via `roles`/`user_roles`. `require_role()` dependency guards admin routes.
* Rate limiting on auth endpoints and AI endpoints (Redis when available, in-process fallback for dev).

### 4.3 Skill evidence model

Status ladder (stored as an enum on `user_skills.status`):

| Level | Status | How it is reached |
|---|---|---|
| 0 | `not_assessed` | default |
| 1 | `self_reported` | user lists the skill, or approves it from resume extraction |
| 2 | `evidence_submitted` | certificate, project, document or GitHub repo linked to the skill |
| 3 | `partially_demonstrated` | assessment passed below the mastery threshold, or a milestone accepted with partial credit |
| 4 | `demonstrated` | assessment passed at or above the mastery threshold for the skill's level |
| 5 | `independently_reviewed` | a human reviewer (role `reviewer`) confirmed the evidence |

Transitions are computed by `services/evidence_service.py` from the stored evidence and assessment results;
an LLM can never set a status directly. GitHub analysis creates `evidence_submitted` records at most.

### 4.4 Readiness score (deterministic)

`ml/scoring.py` computes career readiness per track:

```
skill_score   = evidence_weight(status) × recency_factor(last_verified_at) × performance_factor(best_score)
prereq_factor = min(1, mean(skill_score of prerequisites) / 0.5)   # weak foundations cap advanced skills
weighted      = Σ importance_i × skill_score_i × prereq_factor_i  /  Σ importance_i
```

The weights, decay half-life and thresholds live in one config object and are shown to the user on the
"How is this calculated?" panel together with each skill's contribution.

### 4.5 Assessments and grading

1. **Challenge Designer Agent** produces a `ChallengeSpec` (Pydantic). The Verification Agent and deterministic
   validators check it (rubric weights sum to 1, test cases parse, hidden tests not in learner-visible fields,
   difficulty within range). Curated templates are used when no provider is configured.
2. Learner-visible fields and hidden fields (`reference_solution`, hidden test cases) are stored separately and
   the learner API serialises only visible fields.
3. Submissions:
   * **Python** — sandbox runs the submission against hidden pytest-style test cases; plus `ast`-based static
     checks (banned imports, complexity) before execution.
   * **SQL** — sandbox loads the challenge dataset into an in-memory SQLite database and compares the result set
     with the expected one (order-insensitive unless the task requires ordering).
   * **MCQ** — exact match.
   * **Short answer / explanation / scenario / file** — rubric-based LLM evaluation; technical correctness and
     language quality are scored separately, and language quality never reduces the technical score.
4. **Assessment Evaluator Agent** turns deterministic results + rubric into feedback in the learner's language.
   The final score is computed in Python from criterion scores and weights, not taken from the LLM.

### 4.6 Code sandbox

`sandbox/` is a small FastAPI service that runs in its own container:

* `--network none` (compose: internal network with no egress), read-only root FS, `tmpfs` workspace,
  non-root user, `pids` limit, memory limit, CPU limit.
* Per-run: fresh temp directory, `resource.setrlimit` for CPU time, address space, file size and process count,
  wall-clock timeout, environment wiped, directory deleted afterwards.
* Only Python and SQL (SQLite) are supported in v1.

When the sandbox service is unreachable, grading of code submissions fails with a clear message; the API never
falls back to executing code in-process. A `SANDBOX_URL` pointing to a locally started sandbox process is
supported for development and is labelled as non-isolated in the logs.

### 4.7 LLM provider layer

```
llm/base.py        LLMProvider protocol: generate(), generate_structured(schema), stream(), embed()
llm/openai_provider.py / anthropic_provider.py / gemini_provider.py / mock_provider.py
llm/router.py      task → ordered list of (provider, model) from config; fallbacks on error
llm/usage.py       records llm_usage_logs: provider, model, task, prompt_version, workflow_id,
                   tokens in/out, latency, cost estimate, retries, error code
```

* Structured output: provider-native JSON schema mode where available, then Pydantic validation, one repair
  retry with the validation error, then fail.
* Retries with exponential backoff for timeouts / 429 / 5xx; per-call timeout.
* Mock provider is enabled only when `ENVIRONMENT in {development, test}` and is labelled `mock` in every
  response and usage log. In production with no keys configured, AI endpoints return
  `503 ai_provider_not_configured` and the UI shows a configuration message.

### 4.8 Multi-agent orchestration (LangGraph)

| Agent | Inputs | Outputs | Tools |
|---|---|---|---|
| Profile Intelligence | resume text chunks with ids | `ExtractedProfile` with source refs | none (pure extraction) |
| Evidence Analyzer | evidence records, repo reports | evidence→skill matches, unsupported claims | taxonomy lookup |
| Career Gap | user skill states, track requirements | gap matrix narrative, priorities | scoring service (read-only) |
| Challenge Designer | skill, level, history | `ChallengeSpec` | template library |
| Assessment Evaluator | deterministic results, rubric, submission | criterion feedback | none |
| Learning Planner | gaps, availability, history | `LearningPlan` | RAG retrieval |
| Portfolio Project | gaps, track | `ProjectSpec` with milestones | RAG retrieval |
| Career Strategist | question + minimal profile summary | grounded answer with citations | gap service, evidence service, RAG |
| Verification | any agent output + its inputs | pass/fail, issues | deterministic validators |

Workflows (`agents/graph.py`): `resume_intake`, `challenge_generation`, `assessment_evaluation`,
`learning_plan`, `portfolio_project`, `career_question`. Each has a typed `TypedDict` state, conditional routing
(e.g. verification fail → retry once → fall back to template), a Postgres-backed checkpointer
(`agent_checkpoints`), retry policy, and a human-approval interrupt in `resume_intake` (the user reviews the
extraction before it touches their profile). Every run is recorded in `agent_workflows` with status, timings,
token totals and cost.

Data minimisation: agents receive only the fields they need (e.g. the strategist gets skill states and
assessment summaries, never email, name or raw resume).

### 4.9 RAG

* `retrieval_documents` (metadata: source, title, url, language, skill, track, difficulty, license, published,
  ingested_at, `owner_user_id` NULL for global) and `document_chunks` (text, embedding, chunk index).
* Embeddings via a configurable provider (OpenAI / Gemini / local hashing embedder for dev and tests).
* Storage: `vector(dim)` column with HNSW index when the pgvector extension exists; otherwise a JSON array
  column and NumPy cosine similarity (used on Windows dev machines without pgvector). The choice is made at
  migration time and recorded in `application_settings`.
* Retrieval = vector similarity ∪ keyword (Postgres full-text) → metadata filter (track, language, skill,
  owner) → relevance threshold → rerank. User-private documents are filtered by `owner_user_id` in SQL.
* Retrieved text is wrapped as untrusted data in prompts; system instructions state that retrieved content
  cannot change instructions.

### 4.10 Machine learning components

Rule-based baselines first, documented in `docs/ML.md`:
* Skill matching: normalised alias dictionary + TF-IDF char-ngram cosine (scikit-learn) for free text → taxonomy.
* Resource ranking: relevance (embedding / TF-IDF) × level fit × language match × source trust.
* Difficulty adaptation: per-skill rolling performance (last N attempts) with explicit thresholds.
* No predictive model is trained on synthetic data and presented as real.

### 4.11 Integrations

* **GitHub**: OAuth App flow (`read:user`, `public_repo`; `repo` only when the user opts in to private repos).
  Tokens encrypted at rest with Fernet (`TOKEN_ENCRYPTION_KEY`). Analysis reads metadata, languages, README,
  tree, dependency manifests, recent commit stats by the user, and test/doc presence. No repository code is ever
  executed. Respects `X-RateLimit-Remaining`. Users choose which repos to analyse and can disconnect (token
  revoked and deleted).
* **ESCO**: REST API client (`https://ec.europa.eu/esco/api`) for occupation/skill lookup and multilingual labels;
  curated ESCO URIs stored on skills where mapped.
* **O*NET**: Web Services client (requires free registration; `ONET_USERNAME`/`ONET_PASSWORD`). Optional.

## 5. Frontend

* Next.js App Router, TypeScript strict, Tailwind CSS, Radix UI primitives wrapped as our own design-system
  components, React Hook Form + Zod, TanStack Query, Recharts, `next-intl`, `next-themes`.
* Routes live under `/[locale]/…`; `dir="rtl"` for `ur` and `ar`; logical CSS properties (`ms-`, `me-`,
  `ps-`, `pe-`) so layouts mirror correctly.
* `src/lib/api.ts` is the only place that calls the backend; it attaches the CSRF header and normalises errors.
* Auth guard in a server layout for `/app/*` and `/admin/*`; public passport at `/p/[slug]`.

## 6. Data model

See `docs/DATABASE.md` for the full table list and relations. All user-owned tables carry `user_id` with an
index and `ON DELETE CASCADE`; soft-deletable entities have `deleted_at`. Migrations are Alembic only.

## 7. Security summary

See `docs/SECURITY.md`. Key points: Argon2id, hashed session tokens, CSRF, strict CORS, rate limiting, upload
size/MIME/magic-byte validation, encrypted third-party tokens, secrets only via environment, structured logs
with redaction of tokens/passwords/resume text, audit log for admin actions, prompt-injection hardening,
sandboxed execution, per-user data isolation tests, data export and account deletion.

## 8. Deployment

* Docker images for backend (also used by worker), sandbox and frontend; `docker-compose.yml` for local full stack.
* Target: frontend on Vercel, backend + worker + sandbox on Render (private service for the sandbox),
  managed Postgres with pgvector, managed Redis. See `docs/DEPLOYMENT.md`.
* GitHub Actions: backend lint + tests against a pgvector Postgres service, frontend lint + type-check + unit
  tests + build, Playwright e2e against the compose stack, Docker build.
