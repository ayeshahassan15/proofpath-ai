# ProofPath AI — Tasks

Legend: `[x]` done and verified · `[~]` partly done (see note) · `[ ]` not started

## Phase 0 — Planning
- [x] Inspect repository and environment
- [x] ARCHITECTURE.md
- [x] IMPLEMENTATION_PLAN.md
- [x] TASKS.md

## Phase 1 — Foundation
- [x] Backend skeleton (config, logging, exceptions, DB session)
- [x] Core models + Alembic migration
- [x] Authentication (register, login, logout, sessions, verify email, reset password, roles)
- [x] Health endpoints
- [ ] Frontend skeleton (design tokens, theme, i18n, layout, auth pages)
- [ ] Dockerfiles + docker-compose
- [ ] CI workflow
- [x] Basic tests (backend: 56 passing; sandbox: 6 passing, 1 Linux-only skipped)

## Phase 2 — Career intelligence
- [x] Career track taxonomy seed (3 tracks)
- [~] Onboarding API + UI (API done, UI pending)
- [x] Profile management
- [x] Resume upload + parsing + extraction with review
- [x] Gap analysis + readiness score + explanation

## Phase 3 — AI layer
- [x] Provider abstraction + OpenAI / Anthropic / Gemini / mock adapters
- [x] Task routing, retries, fallbacks, usage + cost tracking
- [x] LangGraph workflows with checkpointing and approval interrupt
- [x] Verification agent

## Phase 4 — Evidence & assessment
- [x] Evidence engine and status ladder
- [~] GitHub integration + repository evidence report (API + tests with mocked GitHub; not yet tried against real GitHub OAuth, needs GITHUB_CLIENT_ID/SECRET)
- [x] Challenge templates + generator
- [~] Sandbox service (works locally in dev mode; hardened container isolation needs Docker, not installed here)
- [x] Python + SQL grading, rubric evaluation
- [ ] Assessment workspace + results UI

## Phase 5 — Learning & projects
- [~] Learning resources + RAG (hybrid search with local hashing embeddings; pgvector path written but not run here because the extension is not installed; OpenAI/Gemini embeddings not tested without keys)
- [~] Adaptive learning plans + roadmap UI (API, planner graph and adaptation rules done; UI pending)
- [~] Portfolio projects, milestones, submissions, evaluation (API, templates, AI evaluation with caps, human review done; UI pending)

## Phase 6 — Multilingual
- [ ] 7 UI languages, RTL
- [ ] Language-aware AI output
- [ ] Voice input/output (browser speech provider)

## Phase 7 — Dashboard & passport
- [~] Dashboard (API done, UI pending)
- [~] Career passport, public page, share links, PDF/print (API done; print/PDF via the frontend print view, pending)
- [x] Privacy: export data, delete account, delete files (API + tests)

## Phase 6b — Strategist & admin (backend)
- [x] Career Strategist agent with claim verification + rule-based fallback
- [x] Career Gap explanation
- [x] Admin API (users, roles, skills, templates, resources, providers + test, usage, workflows, audit logs, prompt registry, model evaluations)
- [x] Notifications
- [ ] Demo mode seed
- [ ] Background worker

## Phase 8 — Quality
- [ ] Backend + AI test suites
- [ ] Frontend tests + Playwright e2e
- [ ] Evaluation datasets, scripts, results
- [ ] Security + accessibility review

## Phase 9 — Deployment
- [ ] Production configuration + deploy workflows + docs
- [ ] Live deployment (needs hosting accounts)

## Phase 10 — Polish & final report
- [ ] Final sweep and report
