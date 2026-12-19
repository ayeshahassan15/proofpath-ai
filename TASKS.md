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
- [x] Frontend skeleton (Next.js App Router, design tokens, light/dark theme, i18n, layout, auth pages)
- [x] Dockerfiles + docker-compose (images build in CI; compose stack not run here because Docker is not installed)
- [x] CI workflow (.github/workflows/ci.yml; all jobs passing)
- [x] Basic tests (backend: 59 passing; sandbox: 6 passing, 1 Linux-only skipped; frontend: 27 unit tests)

## Phase 2 — Career intelligence
- [x] Career track taxonomy seed (3 tracks)
- [x] Onboarding API + UI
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
- [~] Sandbox service (tested in CI on Linux with resource limits; image builds in CI and runs as non-root without pip; the full locked-down compose setup has not been run)
- [x] Python + SQL grading, rubric evaluation
- [x] Assessment workspace + results UI (hints revealed one at a time and counted)

## Phase 5 — Learning & projects
- [~] Learning resources + RAG (hybrid search with local hashing embeddings; pgvector path tested in CI; OpenAI/Gemini embeddings not tested without keys)
- [x] Adaptive learning plans + roadmap UI
- [x] Portfolio projects, milestones, submissions, evaluation, reviewer queue UI

## Phase 6 — Multilingual
- [x] 7 UI languages, RTL for Urdu/Arabic (translations not yet reviewed by native speakers; see docs/I18N.md)
- [~] Language-aware AI output (language passed to AI tasks; rule-based fallback text is English only)
- [x] Voice input/output (browser Web Speech API in the strategist)

## Phase 7 — Dashboard & passport
- [x] Dashboard
- [x] Career passport, public page, share links, print/save-as-PDF view
- [x] Privacy: export data, delete account, delete files (API + tests)

## Phase 6b — Strategist & admin (backend)
- [x] Career Strategist agent with claim verification + rule-based fallback
- [x] Career Gap explanation
- [x] Admin API (users, roles, skills, templates, resources, providers + test, usage, workflows, audit logs, prompt registry, model evaluations)
- [x] Notifications
- [x] Demo mode seed
- [x] Background worker

## Phase 8 — Quality
- [x] Backend + AI test suites (59 passing)
- [x] Frontend tests (27 vitest) + Playwright 12-step learner journey (passing locally against the real backend)
- [x] Evaluation datasets, scripts, results (docs/EVALUATION.md; LLM runs need provider keys)
- [x] Security + accessibility review (docs/SECURITY.md; dependency audits clean; axe WCAG 2.1 AA scan of public and signed-in pages, light/dark and RTL, passes in CI after fixes; manual screen-reader testing not done)

## Phase 9 — Deployment
- [x] Production configuration, render.yaml, Vercel setup, docs/DEPLOYMENT.md
- [ ] Live deployment (needs the owner's Vercel and Render accounts)

## Phase 10 — Polish & final report
- [x] README (real screenshots), docs/DATABASE.md, docs/ML.md
- [x] Final sweep and report (docs/FINAL_REPORT.md)
