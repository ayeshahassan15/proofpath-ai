# ProofPath AI

> **Learn it. Build it. Prove it.**

ProofPath AI is a career-development platform for three entry-level tracks: **Data Analyst**, **Python Backend
Developer** and **Junior Machine Learning Engineer**. It maps a learner's skills against a target role, gives them
practical challenges that are graded transparently, builds an adaptive learning plan from curated free resources, and
turns verified results into a shareable **Career Passport**.

The core idea is *evidence over claims*: a skill listed on a CV is only "self-reported". Its status moves up the
ladder (evidence submitted → partially demonstrated → demonstrated → independently reviewed) only when the platform
holds evidence for it, and every number on screen comes from a documented formula.

[![CI](https://github.com/ayeshahassan15/proofpath-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/ayeshahassan15/proofpath-ai/actions/workflows/ci.yml)

## Screenshots

All screenshots are of this code running locally with the labelled demo account.

| Dashboard | Gap analysis with the scoring formula |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.jpg) | ![Gap analysis](docs/screenshots/gap-analysis.jpg) |
| **Assessment result (deterministic grading)** | **Urdu, right-to-left** |
| ![Assessment result](docs/screenshots/assessment-result.jpg) | ![Skill page in Urdu](docs/screenshots/skill-urdu-rtl.jpg) |

![Landing page](docs/screenshots/landing.jpg)

## Features

- **Onboarding and profile**: target role, current skills, preferences; resume upload (PDF, DOCX, TXT) with extraction
  that cites source lines and is applied only after the learner reviews it.
- **Skill Evidence Engine**: six-level status ladder; evidence from assessments, projects, GitHub and reviewers.
- **Gap analysis**: readiness score with its formula and weights shown, per-skill factors, and a learning sequence that
  respects prerequisites.
- **Assessments**: Python and SQL challenges run in an isolated sandbox with hidden tests; every skill has at least one test; quizzes, MCQ, short answers and
  scenarios use published rubrics. Hints are revealed one at a time and recorded. AI-assisted grading is labelled.
- **Adaptive learning plan**: milestones that re-order as the learner passes or struggles, using only resources from
  the curated catalogue (no invented links).
- **Portfolio projects**: briefs with milestones, submissions, AI feedback with capped scores, and a reviewer queue.
- **GitHub analysis**: reads repositories through the API (OAuth or token) and never runs their code.
- **Career Strategist**: answers grounded in the learner's own data, with claims checked before they are shown.
- **Career Passport**: private by default, public page or revocable share links, print / save as PDF.
- **Seven languages**: English, Urdu, Arabic, Spanish, French, Hindi, German, with RTL for Urdu and Arabic; code is never
  translated. Browser voice input and read-aloud in the strategist.
- **Admin**: users and roles, AI providers and usage/cost, workflow runs, audit log, evaluation runs.
- **Privacy**: data export, account deletion, session management.

## Architecture

```mermaid
flowchart LR
  B[Browser] --> N[Next.js app<br/>/api proxy]
  N --> A[FastAPI modular monolith]
  A --> G[LangGraph workflows<br/>9 agents, checkpoints, approvals]
  G --> L[LLM layer<br/>OpenAI / Anthropic / Gemini]
  G --> R[RAG over curated resources]
  A --> S[Deterministic scoring]
  A -->|code + tests| X[Sandbox service<br/>no network, limits]
  A --> P[(PostgreSQL + pgvector)]
  W[Worker<br/>Postgres job queue] --> P
  A --> D[(Redis<br/>rate limits)]
```

Scores, status changes, grading of code and SQL, and authorisation are plain Python; language models extract, explain,
generate and give feedback, and their output is schema-validated and checked before use. Details in
[ARCHITECTURE.md](ARCHITECTURE.md).

**Stack:** Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, TanStack Query · FastAPI, SQLAlchemy 2,
Alembic, PostgreSQL (+ pgvector), LangGraph, NumPy · Vitest, Playwright, pytest · Docker, GitHub Actions.

## Run it locally

You need Python 3.12+, Node 24+ and PostgreSQL 16+ (pgvector optional). Or use Docker Compose (below).

```bash
# 1. Backend
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
cp .env.example .env              # edit DATABASE_URL; set DEMO_MODE=true to enable the demo account
createdb proofpath                # or create it in pgAdmin
alembic upgrade head
python -m app.cli seed            # tracks, skills, challenges, curated resources
python -m app.cli seed-demo       # optional demo account
uvicorn app.main:app --port 8000

# 2. Sandbox (separate terminal; required for code and SQL challenges)
cd sandbox
python -m uvicorn sandbox_service.main:app --port 8100   # uses the backend venv

# 3. Frontend (separate terminal)
cd frontend
cp .env.example .env.local        # BACKEND_URL=http://localhost:8000
npm install
npm run dev                       # http://localhost:3000
```

Create an admin with `ADMIN_PASSWORD='<strong password>' python -m app.cli create-admin you@example.com`.

Without AI provider keys, everything still works: extraction, feedback and explanations fall back to rule-based logic
and are labelled "Rule-based". Add `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `GOOGLE_API_KEY` to `backend/.env` to
enable AI features.

> On Windows the local sandbox only has process-level limits and is **not** a security boundary. Use the Docker setup
> before letting other people submit code.

### Docker Compose

```bash
cp .env.example .env              # fill in the secrets it lists
docker compose up --build
docker compose exec backend python -m app.cli seed
```

## Tests and checks

```bash
cd backend && pytest -q && ruff check app tests            # 104 tests
cd sandbox && python -m pytest -q
cd frontend && npm run lint && npm run typecheck && npm test && npm run build   # 30 unit tests
cd frontend && npm run test:e2e   # 12-step learner journey + axe accessibility checks (stack must be running)
```

CI runs all of these on every push, plus dependency audits and Docker image builds.

## Evaluation

Measured results (not estimates) are in [docs/EVALUATION.md](docs/EVALUATION.md). Baseline highlights: resume skill
extraction F1 0.971 on 5 fictional resumes; resource retrieval hit-rate@3 0.733; graders agree with hand labels on
18 of 20 submissions and rejected all 3 unsafe or runaway submissions. No LLM provider has been evaluated yet.

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) · [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) · [TASKS.md](TASKS.md)
- [docs/SECURITY.md](docs/SECURITY.md) · [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) · [docs/EVALUATION.md](docs/EVALUATION.md)
  · [docs/I18N.md](docs/I18N.md) · [docs/DATABASE.md](docs/DATABASE.md) · [docs/ML.md](docs/ML.md)

## Important limits

- ProofPath scores are platform estimates based on evidence the learner provided. They are not hiring decisions,
  accredited certifications or predictions of job outcomes.
- The non-English translations have not been reviewed by native speakers.
- No legal or compliance assessment (for example GDPR) has been done.
- Live demo: https://proofpath-web.vercel.app (Vercel Hobby plan, personal and non-commercial; no AI key is set, so AI features use labelled rule-based fallbacks). [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) covers Docker Compose, Vercel + Render, and an all-Vercel setup on the free Hobby plan (Vercel Sandbox, Blob, Neon, Cron).
