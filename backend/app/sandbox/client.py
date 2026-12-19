"""Client for the isolated code-execution sandbox service (see /sandbox).

The API server never executes learner code itself. If the sandbox is unreachable, grading fails clearly.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError


class SandboxUnavailable(ServiceUnavailableError):
    code = "sandbox_unavailable"


def _headers() -> dict[str, str]:
    token = get_settings().sandbox_token
    return {"Authorization": f"Bearer {token}"} if token else {}


def sandbox_health() -> str:
    url = get_settings().sandbox_url
    if not url:
        return "not_configured"
    try:
        r = httpx.get(f"{url}/health", timeout=2, headers=_headers())
        if r.status_code == 200:
            data = r.json()
            return "ok" + (" (dev, not isolated)" if not data.get("isolated", False) else "")
        return f"error: HTTP {r.status_code}"
    except Exception as exc:
        return f"unreachable: {type(exc).__name__}"


def _post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    s = get_settings()
    if not s.sandbox_url:
        raise SandboxUnavailable("Code execution sandbox is not configured (SANDBOX_URL).")
    try:
        r = httpx.post(f"{s.sandbox_url}{path}", json=payload, timeout=s.sandbox_timeout_seconds + 5, headers=_headers())
    except httpx.HTTPError as exc:
        raise SandboxUnavailable("The code execution sandbox is unavailable. Please try again later.") from exc
    if r.status_code != 200:
        raise SandboxUnavailable(f"Sandbox returned HTTP {r.status_code}")
    return r.json()


def run_python(code: str, tests: list[dict[str, Any]], *, entrypoint: str | None = None,
               files: list[dict[str, str]] | None = None, timeout: float | None = None) -> dict[str, Any]:
    return _post("/run/python", {
        "code": code, "tests": tests, "entrypoint": entrypoint, "files": files or [],
        "timeout": timeout or get_settings().sandbox_timeout_seconds,
    })


def run_sql(query: str, setup_sql: str, *, timeout: float | None = None, max_rows: int = 500) -> dict[str, Any]:
    return _post("/run/sql", {
        "query": query, "setup_sql": setup_sql, "max_rows": max_rows,
        "timeout": timeout or get_settings().sandbox_timeout_seconds,
    })
