# ProofPath AI — web app

Next.js (App Router) frontend for ProofPath AI. It talks to the FastAPI backend through a same-origin proxy
(`/api/*` → `BACKEND_URL`), so session cookies stay first-party and no API keys ever reach the browser.

## Run locally

```bash
cp .env.example .env.local   # BACKEND_URL=http://localhost:8000
npm install
npm run dev                  # http://localhost:3000
```

Start the backend first (see the repository README). With `DEMO_MODE=true` on the backend, the landing page offers
"Try the demo".

## Checks

```bash
npm run lint
npm run typecheck
npm test            # vitest unit tests (i18n coverage, API client, UI components)
npm run build
```

### End-to-end test

`e2e/learner-journey.spec.ts` runs the 12-step learner journey (sign-up → onboarding → RTL switch → resume review →
gap analysis → assessment → evidence → learning plan → project → passport share/revoke) against a running stack:

```bash
npx playwright install chromium   # once
npm run test:e2e                  # E2E_BASE_URL defaults to http://localhost:3000
```

The backend must run with a seeded database (`python -m app.cli seed`). Set `E2E_CHROMIUM_PATH` to reuse an existing
Chromium binary.

## Structure

- `src/app/(public)` — landing, auth pages, public passport pages
- `src/app/app` — signed-in app (dashboard, profile, skills, gap analysis, assessments, learning, projects, GitHub,
  strategist, passport, settings, admin, reviews)
- `src/components` — UI kit, layout shell, charts
- `src/i18n` — dictionaries for en, ur, ar, es, fr, hi, de (see `../docs/I18N.md`)
- `src/lib` — API client, session, theme, i18n, speech helpers
