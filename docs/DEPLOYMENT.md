# Deployment

**Status: deployed with Option C (all on Vercel, Hobby plan) on 21 December 2026.** Website
https://proofpath-web.vercel.app, API https://proofpath-ai-lemon.vercel.app. Checked live that day: demo sign-in,
private Blob upload/download/delete, a SQL and a Python challenge graded in Vercel Sandbox (create, run, stop and
delete visible in the function logs), and `/api/health/ready` (database ok, pgvector). No AI provider key is set,
so AI features use the labelled rule-based fallbacks. Options A and B are not deployed. Deploying needs accounts that belong to the project owner.

## Option A: everything with Docker Compose (one server)

```bash
cp .env.example .env        # fill in POSTGRES_PASSWORD, SECRET_KEY, SANDBOX_TOKEN, TOKEN_ENCRYPTION_KEY
docker compose up --build -d
docker compose exec backend python -m app.cli seed         # tracks, skills, challenges, resources
docker compose exec backend python -m app.cli seed-demo    # optional, only with DEMO_MODE=true
docker compose exec -e ADMIN_PASSWORD='<strong password>' backend python -m app.cli create-admin you@example.com
```

The web app is on http://localhost:3000. Ports are bound to 127.0.0.1; put a TLS reverse proxy (Caddy, nginx,
Traefik) in front for a public server and set `ENVIRONMENT=production` and `FRONTEND_URL=https://…` in `.env`.

The sandbox runs on an `internal` Docker network with no internet access, a read-only filesystem, no Linux
capabilities, and pid, memory and CPU limits. This is the only setup in this repository where learner code is
properly isolated.

## Option B: Vercel (frontend) + Render (backend)

### Backend on Render

1. In Render, choose **New → Blueprint** and point it at this repository. `render.yaml` creates Postgres, Key Value
   (Redis), the API, the worker and the sandbox (private service).
2. Fill in the `sync: false` variables in the dashboard:
   - `SANDBOX_TOKEN`: the same random value on the API, the worker and the sandbox.
   - `SANDBOX_URL`: `http://<sandbox internal hostname>:8100` (shown on the sandbox service page).
   - `TOKEN_ENCRYPTION_KEY`: a Fernet key (see `.env.example`), the same value on API and worker.
   - `FRONTEND_URL`: your Vercel URL.
   - Optional: AI provider keys, GitHub OAuth app, SMTP.
3. After the first deploy, open a shell on the API service and run `python -m app.cli seed` and `create-admin`.
4. Enable pgvector: Render Postgres supports `CREATE EXTENSION vector;`. The migration uses it when available and falls
   back to JSON embeddings otherwise.

**Sandbox caveat on Render.** Render private services cannot be given the read-only filesystem, dropped capabilities or
blocked internet access that `docker-compose.yml` applies. The image still runs as non-root without pip, with static
checks and per-run resource limits, but learner code could reach the internet. Before real users submit code, either
run the sandbox on a host where you control those restrictions (a small VM with Docker, or a microVM/gVisor service),
or keep code challenges disabled.

### Frontend on Vercel

1. Import the repository in Vercel and set **Root Directory** to `frontend` (framework is detected as Next.js).
2. Add the environment variable `BACKEND_URL=https://<your Render API URL>`. It is server-side only and is used by the
   `/api/*` rewrite, so browser requests stay same-origin and session cookies work. Redeploy after changing it
   (rewrites are fixed at build time).
3. Do not add any API keys to Vercel; the frontend needs none.

## Option C: everything on Vercel (Hobby plan, free)

Two Vercel projects from the same repository, plus two Vercel Marketplace / Storage resources. No Render, no Docker.

| Part | Where it runs on Vercel |
| --- | --- |
| API (FastAPI) | Python Function, project Root Directory `backend` (`backend/pyproject.toml` sets `entrypoint = "app.main:app"`) |
| Learner code (Python, SQL) | Vercel Sandbox microVMs, image `vercel/sandbox/python:3.14`, network `deny-all`, destroyed after each run (`app/sandbox/vercel_runner.py`) |
| Background jobs | A daily Vercel Cron Job calls `GET /api/internal/jobs/run` with `Authorization: Bearer $CRON_SECRET` (Hobby allows one run per day; user actions never wait on jobs) |
| Database | Neon Postgres (free) from the Vercel Marketplace; pgvector is enabled by the first migration |
| Uploads | A **private** Vercel Blob store; files are streamed to their owner by the API after its ownership check |
| Migrations and reference data | `backend/vercel_build.py` runs on every production deployment (previews skip it, so they cannot change the live database): `alembic upgrade head`, `seed`, `reindex`, optional demo account and admin |
| Frontend | Next.js project, Root Directory `frontend`; `/api/*` is rewritten to the API project |

Limits to know (checked against Vercel's docs in December 2026):
- Hobby is for personal, non-commercial use only.
- Functions run up to 300 seconds. The Python bundle must stay under 500 MB; scikit-learn and SciPy were removed
  from the runtime dependencies for this reason (`app/ml/tfidf.py` replaces the one feature used).
- Vercel Sandbox on Hobby: 5 active CPU hours, 420 GB-hours of memory and 5,000 sandbox creations a month, no
  overage; when the quota is used up, code challenges return "sandbox unavailable" until the next month.
- Vercel Functions accept request bodies up to 4.5 MB, so uploads are capped at 4 MB there (10 MB elsewhere).
- Without `REDIS_URL`, rate limits are counted per function instance, so they are looser than on one server.
- The Vercel Sandbox and Blob paths are covered by unit tests with the SDK mocked, and were checked once on the live
  deployment (see Status above).

### 1. API project

1. In Vercel: **Add New → Project**, import the repository, set **Root Directory** to `backend`. Leave the build
   settings empty (the Python preset and `vercel_build.py` are picked up from `pyproject.toml`).
2. Before the first deploy, open the project's **Storage** tab:
   - **Create Database → Neon** (free plan). Connect it to this project with no variable prefix, so it adds
     `DATABASE_URL` and `DATABASE_URL_UNPOOLED`.
   - **Create → Blob**, access **Private**, and connect it to this project. It adds `BLOB_READ_WRITE_TOKEN`.
3. **Settings → Environment Variables** (Production):

   | Name | Value |
   | --- | --- |
   | `ENVIRONMENT` | `production` |
   | `SECRET_KEY` | a random string of 48+ characters |
   | `TOKEN_ENCRYPTION_KEY` | a Fernet key (32 random bytes, URL-safe base64, 44 characters) |
   | `CRON_SECRET` | a random string of 16+ characters |
   | `FRONTEND_URL` | `https://<frontend project>.vercel.app` (fill in after step 2 if not known yet) |
   | `BACKEND_URL` | `https://<this project>.vercel.app` |
   | `DEMO_MODE` | `true` to offer the labelled demo account, otherwise `false` |
   | `ADMIN_EMAIL`, `ADMIN_PASSWORD` | optional: makes that account an admin on the next deploy; delete `ADMIN_PASSWORD` afterwards |
   | `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GOOGLE_API_KEY` | optional; without them, labelled rule-based fallbacks are used |
   | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | optional, for GitHub evidence |
   | `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | turns on e-mail verification at sign-up and password-reset e-mails (see below); also `SMTP_PORT` if it is not 587 |

   Random values in Windows PowerShell (uses the system's cryptographic random generator):
   ```powershell
   $b = New-Object byte[] 36; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b).Replace('+','-').Replace('/','_')
   ```
   gives a 48-character value for `SECRET_KEY` or `CRON_SECRET` (run it once for each), and
   ```powershell
   $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b).Replace('+','-').Replace('/','_')
   ```
   gives the 44-character `TOKEN_ENCRYPTION_KEY`.
   **E-mail with a Gmail account:** turn on 2-Step Verification for that Google account, create an app password at
   https://myaccount.google.com/apppasswords, then set `SMTP_HOST=smtp.gmail.com`, `SMTP_USERNAME=<address>`,
   `SMTP_PASSWORD=<app password>` and `SMTP_FROM=ProofPath AI <address>`. Never use the normal Google password. Gmail
   limits how many e-mails can be sent per day, so use a dedicated e-mail service for many users. As soon as
   `SMTP_HOST` is set, everyone whose address is not verified yet must enter an e-mailed code, including existing users.
4. Deploy. The build log should end with `vercel_build: database is up to date.` Then open
   `https://<api>.vercel.app/api/health/ready`: `database` should be `ok` and `vector_backend` `pgvector`.

### 2. Frontend project

1. **Add New → Project**, import the same repository, set **Root Directory** to `frontend`.
2. Environment variable `BACKEND_URL=https://<api>.vercel.app` (no trailing slash). No API keys here.
3. Deploy. If the API's `FRONTEND_URL` was a guess, correct it and redeploy the API.

### 3. Turn on AI (optional)

AI feedback, AI practice tests and practice interviews need one provider key on the **API** project. For Gemini:

1. Create a key at `https://aistudio.google.com/apikey`. `GEMINI_PLAN` says which Google plan the key's project is on:
   - `free` (default): Google's terms say not to send personal information and not to serve people in the EEA, UK and
     Switzerland. The app then never sends uploaded files (CVs are read by the built-in rules) and turns Gemini off for
     anyone whose profile country is missing or not on the list in `app/llm/free_plan.py`.
   - `paid`: set it only once the project's plan in AI Studio is **Paid**. It lifts those limits.
2. Add `GOOGLE_API_KEY` to the API project's Production environment variables and redeploy. Never put it in the
   frontend project or in the repository.
3. `/api/health/ready` then shows `"gemini": "configured"`. That only means a key is present; an admin can check that
   it works under **Admin → Providers → Test**.
4. Google's models are often overloaded one at a time. After 30 seconds without an answer (`LLM_SWITCH_SECONDS`) the
   next Gemini model takes over; the order is in `app/llm/registry.py`. One answer never takes longer than
   `LLM_TOTAL_SECONDS` (100), because Vercel's proxy gives up after 120.
5. On the paid plan, set a monthly spend cap in AI Studio. Each learner can start 5 practice interviews a day.

## Checklist before going public

- `ENVIRONMENT=production` (the API then refuses to start without a strong `SECRET_KEY` and a `TOKEN_ENCRYPTION_KEY`).
- SMTP configured, so verification and reset e-mails are sent.
- `DEMO_MODE=false`, unless you want the labelled demo account.
- Hardened sandbox verified (see above).
- Backups enabled on the database.
- Run the evaluation suites with the AI provider you configured: `python -m app.cli evaluate all <provider> --save`.
- Read [SECURITY.md](SECURITY.md) "Known gaps".
