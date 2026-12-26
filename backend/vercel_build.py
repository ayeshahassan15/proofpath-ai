"""Build step for Vercel (runs once per deployment, after dependencies are installed).

Brings the database up to date so no terminal is needed:
1. alembic upgrade head (uses DATABASE_URL_UNPOOLED when present: migrations should not go through a pooler);
2. load or refresh the reference data (skills, tracks, challenge templates, curated resources); idempotent;
3. index curated resources for retrieval;
4. if DEMO_MODE=true, create or refresh the labelled demo account;
5. if ADMIN_EMAIL and ADMIN_PASSWORD are set, make that account an admin (remove ADMIN_PASSWORD afterwards).
Preview deployments skip all of this. Without DATABASE_URL it skips the database steps and says so; the deployment's /api/health/ready will show it.
"""

from __future__ import annotations

import os
import subprocess
import sys


def main() -> int:
    if not os.environ.get("DATABASE_URL"):
        print("vercel_build: DATABASE_URL is not set, skipping migrations and seeding.")
        return 0
    if os.environ.get("VERCEL_ENV") == "preview":
        # Previews of unmerged branches may share the live database, so they must not change it.
        print("vercel_build: preview deployment, skipping migrations and seeding.")
        return 0
    env = dict(os.environ)
    if env.get("DATABASE_URL_UNPOOLED"):
        env["DATABASE_URL"] = env["DATABASE_URL_UNPOOLED"]
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env)
    for args in (["seed"], ["reindex"]):
        subprocess.run([sys.executable, "-m", "app.cli", *args], check=True, env=env)
    if env.get("DEMO_MODE", "").lower() in ("1", "true", "yes"):
        subprocess.run([sys.executable, "-m", "app.cli", "seed-demo"], check=True, env=env)
    if env.get("ADMIN_EMAIL") and env.get("ADMIN_PASSWORD"):
        subprocess.run([sys.executable, "-m", "app.cli", "create-admin", env["ADMIN_EMAIL"]], check=True, env=env)
    print("vercel_build: database is up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
