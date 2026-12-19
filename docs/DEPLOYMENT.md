# Deployment

**Status: not deployed yet.** The configuration below is written and validated as YAML, and the CI workflow builds
the Docker images, but no live environment exists. Deploying needs accounts that belong to the project owner.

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

## Checklist before going public

- `ENVIRONMENT=production` (the API then refuses to start without a strong `SECRET_KEY` and a `TOKEN_ENCRYPTION_KEY`).
- SMTP configured, so verification and reset e-mails are sent.
- `DEMO_MODE=false`, unless you want the labelled demo account.
- Hardened sandbox verified (see above).
- Backups enabled on the database.
- Run the evaluation suites with the AI provider you configured: `python -m app.cli evaluate all <provider> --save`.
- Read [SECURITY.md](SECURITY.md) "Known gaps".
