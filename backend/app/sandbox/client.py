"""Client for isolated code execution.

The API server never executes learner code itself. Two backends:
- "service": the /sandbox HTTP service (Docker, Render, local development);
- "vercel": Vercel Sandbox microVMs (when the API runs on Vercel), see vercel_runner.py.
If the sandbox is unavailable, grading fails clearly.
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


MAX_TIMEOUT = 30.0


def sandbox_health() -> str:
    if get_settings().resolved_sandbox_backend == "vercel":
        return "configured: Vercel Sandbox (checked on first run)"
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


def _vercel(kind: str, payload: dict[str, Any], timeout: float, files: list[dict] | None = None) -> dict[str, Any]:
    from app.sandbox.vercel_runner import SandboxBackendError, execute

    # Same input limits as the sandbox service's request models.
    text = payload.get("code") or payload.get("query") or ""
    if len(text) > 50_000 or len(payload.get("tests") or []) > 50 or len(payload.get("setup_sql") or "") > 500_000:
        raise SandboxUnavailable("Submission is too large to run.")
    try:
        return execute(kind, payload, min(timeout, MAX_TIMEOUT), files)
    except SandboxBackendError as exc:
        raise SandboxUnavailable("The code execution sandbox is unavailable. Please try again later.") from exc


def run_python(code: str, tests: list[dict[str, Any]], *, entrypoint: str | None = None,
               files: list[dict[str, str]] | None = None, timeout: float | None = None) -> dict[str, Any]:
    t = timeout or get_settings().sandbox_timeout_seconds
    if get_settings().resolved_sandbox_backend == "vercel":
        return _vercel("python", {"code": code, "tests": tests}, t, files)
    return _post("/run/python", {
        "code": code, "tests": tests, "entrypoint": entrypoint, "files": files or [],
        "timeout": timeout or get_settings().sandbox_timeout_seconds,
    })


def run_sql(query: str, setup_sql: str, *, timeout: float | None = None, max_rows: int = 500) -> dict[str, Any]:
    t = timeout or get_settings().sandbox_timeout_seconds
    if get_settings().resolved_sandbox_backend == "vercel":
        return _vercel("sql", {"query": query, "setup_sql": setup_sql, "max_rows": max_rows}, t)
    return _post("/run/sql", {
        "query": query, "setup_sql": setup_sql, "max_rows": max_rows,
        "timeout": timeout or get_settings().sandbox_timeout_seconds,
    })
