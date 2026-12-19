# ProofPath AI — Implementation Plan

## Phase 0 findings (2026-12-19)

* Repository: `ayeshahassan15/proofpath-ai`, public, **empty** (no commits). Nothing to preserve.
* Development machine: Windows 10, Python 3.14, Node 26 / npm 11, git, gh (authenticated).
* PostgreSQL 18 is installed and running locally with `pgcrypto` and `pg_trgm`. **pgvector is not installed**
  and there is no C compiler to build it, so the backend supports a JSON-embedding fallback for local
  development. Docker Compose, CI and production use the `pgvector/pgvector` image.
* **Docker is not installed** on this machine. Docker files are written and validated in CI (GitHub Actions
  builds the images); the code sandbox is started as a separate local process for development.
* Redis is not installed. Redis is optional in development (in-process fallbacks for rate limiting and the job
  queue run synchronously); required in production compose.
* No LLM, GitHub OAuth, SMTP, O*NET or hosting credentials are available yet. Integrations are implemented
  against the official APIs with env placeholders; mock provider used in dev/test and clearly labelled.

## Technology decisions

| Concern | Choice | Why |
|---|---|---|
| API | FastAPI + Pydantic v2 | typed, OpenAPI for free |
| ORM | SQLAlchemy 2.x (sync, psycopg 3) + Alembic | simple, robust; sync is plenty for this workload and easier to test |
| Passwords | Argon2id | current OWASP recommendation |
| Agents | LangGraph | required; typed state, checkpointing, interrupts |
| LLM SDKs | `openai`, `anthropic`, `google-genai` | official SDKs |
| ML | scikit-learn, NumPy | lightweight, deterministic |
| Documents | `pypdf`, `python-docx` | pure Python parsing of resumes |
| Queue | Redis list + small worker loop | simple; no Celery needed for v1 |
| Frontend | Next.js App Router, TS, Tailwind, Radix, RHF + Zod, TanStack Query, Recharts, next-intl | per spec |
| E2E | Playwright | per spec |

## Phases

Each phase ends with: tests run and pass, `TASKS.md` updated, docs updated, commit + push.

0. **Plan** — this file, `ARCHITECTURE.md`, `TASKS.md`.
1. **Foundation** — backend skeleton, config, logging, errors, DB session, all core models + first Alembic
   migration, auth (register/login/logout/verify/reset/sessions/roles), health endpoints, frontend skeleton with
   design tokens, i18n wiring, theme, auth pages, Docker files, compose, CI skeleton.
2. **Career intelligence** — seed taxonomy for the three tracks (skills, categories, prerequisites, levels,
   evidence requirements, criteria), onboarding API + UI, profile CRUD, resume upload + parsing + extraction
   (agent with human review), deterministic gap analysis + readiness score + explanation UI.
3. **AI layer** — provider abstraction, three adapters, mock, router, retries, usage + cost logs, LangGraph
   graphs with Postgres checkpointer, verification agent, admin provider test endpoint.
4. **Evidence & assessment** — evidence CRUD, status engine, GitHub OAuth + repo analysis report, challenge
   templates (curated for each track), challenge generation, workspace UI, sandbox service, Python + SQL
   grading, rubric evaluation, results UI, history, skill status updates.
5. **Learning & projects** — curated learning resources with real URLs, RAG ingestion + retrieval, learning
   plan generation with adaptive rules, roadmap UI, portfolio project generation, milestones, submissions,
   evaluation.
6. **Multilingual** — 7 UI catalogues, RTL, language-aware AI prompts, technical-term preservation, browser
   Web Speech API for voice input/output behind a speech provider abstraction (labelled as browser-dependent).
7. **Dashboard & passport** — dashboard metrics from real activity, career passport, public page with
   revocable share links, printable view and PDF export, privacy controls, data export, account deletion.
8. **Quality** — full test suites, Playwright e2e scenario, evaluation datasets + scripts + saved results,
   security review, accessibility pass.
9. **Deployment** — production configs, GitHub Actions deploy workflows, deployment docs; actual deployment
   needs the user's hosting accounts (Vercel, Render or equivalents, managed Postgres, Redis).
10. **Polish** — sweep of routes and states, final report.

## Risks and mitigations

* *Python 3.14 wheel availability* — pin to versions with 3.14 wheels; Docker images use Python 3.12 slim.
* *No Docker locally* — images verified in CI; sandbox runs as separate local process in dev.
* *No pgvector locally* — fallback vector storage; tests cover both code paths where possible.
* *No LLM keys* — mock provider for dev/tests; deterministic features (grading, scoring, gap analysis, curated
  challenges) work without AI.
