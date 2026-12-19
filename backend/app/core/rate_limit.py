"""Fixed-window rate limiting. Redis when configured, in-process otherwise (single instance dev)."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitedError
from app.core.security import hash_identifier

_lock = threading.Lock()
_memory: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))
_redis_client = None

logger = logging.getLogger(__name__)


def _redis():
    global _redis_client
    url = get_settings().redis_url
    if not url:
        return None
    if _redis_client is None:
        import redis

        _redis_client = redis.Redis.from_url(url, socket_timeout=1)
    return _redis_client


def hit(key: str, limit: int, window_seconds: int = 60) -> None:
    if get_settings().environment == "test" and limit >= 10_000:
        return
    r = _redis()
    if r is not None:
        try:
            bucket = f"rl:{key}:{int(time.time() // window_seconds)}"
            count = r.incr(bucket)
            if count == 1:
                r.expire(bucket, window_seconds)
            if count > limit:
                raise RateLimitedError("Too many requests. Please wait a moment and try again.")
            return
        except RateLimitedError:
            raise
        except Exception:  # fall back to memory if Redis is unavailable
            logger.debug("Redis rate limiter unavailable; using in-memory limiter")
    now = time.time()
    with _lock:
        count, start = _memory[key]
        if now - start >= window_seconds:
            count, start = 0, now
        count += 1
        _memory[key] = (count, start)
    if count > limit:
        raise RateLimitedError("Too many requests. Please wait a moment and try again.")


def reset_memory() -> None:
    with _lock:
        _memory.clear()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def limit_by_ip(request: Request, scope: str, limit: int) -> None:
    hit(f"{scope}:{hash_identifier(client_ip(request))}", limit)
