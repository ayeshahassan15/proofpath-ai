# ProofPath AI: final report

_Status as of 2026-12-20. Repository: https://github.com/ayeshahassan15/proofpath-ai_

## What is built

All ten product modules from the specification, as one FastAPI backend, a sandbox service and a Next.js web app:
onboarding and profiles, resume parsing with review, the Skill Evidence Engine, GitHub analysis, gap analysis,
challenge generation and assessments, the adaptive learning planner with retrieval, portfolio projects, seven
languages with RTL and voice, the Career Strategist, and the Career Passport. It also has the admin console,
reviewer queue, privacy tools, demo mode, background worker, LangGraph workflows with checkpoints and approvals, and
a multi-provider LLM layer.

## What was verified, and how

| Check | Result | Where |
|---|---|---|
| Backend tests | 59 passing, locally (JSON embeddings) and in CI (pgvector) | `backend/tests`, GitHub Actions |
| Sandbox tests | passing in CI on Linux, including resource limits | `sandbox/tests` |
| Frontend unit tests | 27 passing (translation coverage, API client, components) | `frontend/src/**/*.test.*` |
| End-to-end | 12-step learner journey passing, locally and in CI | `frontend/e2e/learner-journey.spec.ts` |
| Accessibility | axe WCAG 2.1 A/AA: no serious or critical issues on public and signed-in pages, light and dark, and RTL | `frontend/e2e/accessibility.spec.ts` (CI) |
| Lint, type check, production build | clean | CI |
| Dependency audits | npm audit: 0; pip-audit: no known vulnerabilities | CI |
| Docker images | backend, sandbox and frontend build in CI; sandbox runs as non-root with no pip | CI `docker` job |
| Evaluation | measured baselines saved | [EVALUATION.md](EVALUATION.md) |

## Not verified (needs accounts, keys or hardware)

- **Any AI provider.** No OpenAI, Anthropic or Gemini key was used. The provider adapters are written, but the tests only
  exercise the labelled mock provider; no real API call has been made. Without keys the app uses labelled rule-based fallbacks.
- **GitHub OAuth** against real GitHub (needs a GitHub OAuth app). Token-based connect uses the same API client.
- **E-mail delivery** (needs SMTP).
- **The full Docker Compose stack** with the locked-down sandbox (Docker is not installed on the development PC).
- **Deployment.** Nothing is deployed, and there are no live URLs.
- **Native-speaker review** of the six non-English translations.
- **Manual screen-reader and keyboard testing**, and an external security test.

## What you need to provide

| Item | Needed for | Where it goes |
|---|---|---|
| Anthropic, OpenAI and/or Google AI API key | AI extraction, feedback, plans, strategist, challenge generation, LLM evaluations | `backend/.env` locally; Render dashboard in production |
| GitHub OAuth app (client ID and secret) | "Connect with GitHub" | same |
| SMTP account (host, user, password, from address) | verification and password-reset e-mails | same |
| Vercel account | hosting the web app | import the repo, root `frontend`, set `BACKEND_URL` |
| Render account (or a VM with Docker) | API, worker, sandbox, Postgres, Redis | `render.yaml` blueprint, or `docker compose` |
| Strong secrets | production | `SECRET_KEY`, `TOKEN_ENCRYPTION_KEY`, `SANDBOX_TOKEN`, `POSTGRES_PASSWORD` (commands in `.env.example`) |
| Optional: O*NET Web Services account | importing O*NET occupation data | `ONET_USERNAME`, `ONET_PASSWORD` |

## Manual steps after you have them

1. Add the API key(s) and run `python -m app.cli evaluate all <provider> --save`. Then update
   `docs/EVALUATION.md` with the measured numbers.
2. Deploy using [DEPLOYMENT.md](DEPLOYMENT.md). Then run `seed`, and `create-admin` for your admin account.
3. Before real users submit code, run the sandbox where network access is blocked (see the "Sandbox caveat" in
   DEPLOYMENT.md).
4. Ask native speakers to review `frontend/src/i18n/{ur,ar,es,fr,hi,de}.ts`.
5. Recheck the two flagged resource links (`scripts/check_resource_links.py`).

## Known limitations

- Evaluation datasets are small and developer-written. Multilingual grading parity has not been measured yet.
- Rule-based fallback text (feedback, explanations) is English only.
- No Content-Security-Policy, no multi-factor authentication.
- In-process rate limiting needs Redis to work across several instances.
- Scores are transparent platform estimates, not hiring decisions or accredited certifications.

See [SECURITY.md](SECURITY.md) and [TASKS.md](../TASKS.md) for details.
