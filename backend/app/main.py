"""ProofPath AI backend application factory."""

from __future__ import annotations

import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger, log_event
from app.database.base import VECTOR_STATE
from app.database.session import SessionLocal, get_engine

logger = get_logger("app")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    problems = settings.validate_for_production()
    if problems:
        raise RuntimeError("Invalid production configuration: " + "; ".join(problems))

    app = FastAPI(
        title="ProofPath AI API",
        version="0.1.0",
        description="Learn it. Build it. Prove it. — evidence-based career development API.",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    register_exception_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Accept-Language"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = int((time.perf_counter() - start) * 1000)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), geolocation=()"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if not request.url.path.startswith("/api/health"):
            log_event(
                logger, "request", method=request.method, path=request.url.path,
                status=response.status_code, ms=elapsed, request_id=request_id,
            )
        return response

    app.include_router(api_router, prefix="/api/v1")
    if settings.on_vercel:
        from app.core.vercel_context import VercelHeadersMiddleware

        app.add_middleware(VercelHeadersMiddleware)
    from app.api.internal import router as internal_router

    app.include_router(internal_router)

    @app.get("/api/health", tags=["health"])
    def health():
        return {"status": "ok", "service": "proofpath-backend", "environment": settings.environment}

    @app.get("/api/health/ready", tags=["health"])
    def ready():
        checks: dict[str, object] = {}
        ok = True
        try:
            get_engine()
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
            checks["database"] = "ok"
            checks["vector_backend"] = VECTOR_STATE["backend"]
        except Exception as exc:  # pragma: no cover - depends on infra
            ok = False
            checks["database"] = f"error: {type(exc).__name__}"
        if settings.redis_url:
            try:
                import redis

                redis.Redis.from_url(settings.redis_url, socket_timeout=1).ping()
                checks["redis"] = "ok"
            except Exception as exc:  # pragma: no cover
                checks["redis"] = f"error: {type(exc).__name__}"
        else:
            checks["redis"] = "not_configured"
        checks["email"] = "configured" if settings.email_configured else "not_configured"
        from app.llm.registry import provider_status

        checks["llm_providers"] = provider_status()
        from app.sandbox.client import sandbox_health

        checks["sandbox"] = sandbox_health()
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=200 if ok else 503, content={"status": "ok" if ok else "degraded", "checks": checks})

    return app


app = create_app()
