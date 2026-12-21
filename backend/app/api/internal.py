"""Internal endpoints called by the hosting platform, not by users.

GET /api/internal/jobs/run runs due background jobs. On Vercel a Cron Job calls it daily with
"Authorization: Bearer <CRON_SECRET>"; elsewhere the always-on worker (python -m app.workers.run) does this work.
"""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Header

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, UnauthorizedError

router = APIRouter(prefix="/api/internal", include_in_schema=False)


@router.get("/jobs/run")
def run_jobs(authorization: str | None = Header(default=None)) -> dict:
    secret = get_settings().cron_secret
    if not secret:
        raise NotFoundError("Not found")
    if len(secret) < 16 or not (authorization and hmac.compare_digest(authorization, f"Bearer {secret}")):
        raise UnauthorizedError("Unauthorized")
    from app.workers.queue import run_due

    return run_due()
