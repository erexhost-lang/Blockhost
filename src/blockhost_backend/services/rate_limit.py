"""Sliding-window rate limiting with Redis + in-process fallback."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque

from fastapi import HTTPException

logger = logging.getLogger(__name__)

_LOCAL_BUCKETS: dict[str, deque[float]] = {}
_LOCAL_COOLDOWNS: dict[str, float] = {}
_LOCAL_LOCK = threading.Lock()


def get_client_ip(request) -> str:
    """Client IP for rate-limit keys.

    X-Forwarded-For is honored ONLY when the direct peer is a trusted proxy
    (the Caddy edge) and only via its rightmost entry — the address our own
    proxy saw. A caller connecting directly can send arbitrary XFF values, so
    trusting them would let an attacker rotate fake IPs past every per-IP
    limit.
    """
    if request is None:
        return "unknown"
    from blockhost_backend.config.config_manager import get_settings

    client = getattr(request, "client", None)
    peer = client.host if client else "unknown"
    xff = request.headers.get("x-forwarded-for")
    if xff:
        trusted = {p.strip() for p in get_settings().trusted_proxy_ips.split(",") if p.strip()}
        if peer in trusted:
            entries = [e.strip() for e in xff.split(",") if e.strip()]
            if entries:
                return entries[-1]
    return peer


def _local_check(key: str, *, limit: int, window_seconds: int) -> bool:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _LOCAL_LOCK:
        bucket = _LOCAL_BUCKETS.setdefault(key, deque())
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def _redis_check(key: str, *, limit: int, window_seconds: int) -> bool | None:
    try:
        from blockhost_backend.services.api_cache import _get_redis_client

        client = _get_redis_client()
        if client is None:
            return None
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds)
        count, _ = pipe.execute()
        return int(count) <= limit
    except Exception as exc:
        logger.debug("Redis rate limit unavailable: %s", exc)
        return None


def check_rate_limit(key: str, *, limit: int, window_seconds: int) -> None:
    """Raise HTTP 429 if the key exceeded its limit within the window."""
    allowed = _redis_check(key, limit=limit, window_seconds=window_seconds)
    if allowed is None:
        from blockhost_backend.config.config_manager import get_settings

        if get_settings().production_mode:
            # Per-process fallback multiplies effective limits across Uvicorn
            # workers and resets counters on restart. Production must use the
            # shared Redis counter or reject the request.
            raise HTTPException(
                status_code=503,
                detail="Shared rate limiting is temporarily unavailable",
                headers={"Retry-After": str(window_seconds)},
            )
        allowed = _local_check(key, limit=limit, window_seconds=window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(window_seconds)},
        )


def check_cooldown(key: str, *, cooldown_seconds: int = 120) -> None:
    """Enforce a strict cooldown between operations.

    If the key is still cooling down, raises HTTP 429 with remaining seconds in
    detail and the Retry-After header. Otherwise, marks the key active for cooldown_seconds.
    """
    from blockhost_backend.services.api_cache import _get_redis_client

    client = _get_redis_client()
    if client is not None:
        try:
            ttl = client.ttl(key)
            if ttl > 0:
                raise HTTPException(
                    status_code=429,
                    detail=f"Deployment cooldown active. Please wait {ttl}s before deploying again.",
                    headers={"Retry-After": str(ttl)},
                )
            client.set(key, "1", ex=cooldown_seconds)
            return
        except HTTPException:
            raise
        except Exception as exc:
            logger.debug("Redis cooldown check failed, falling back to local: %s", exc)

    # In-process fallback
    now = time.monotonic()
    with _LOCAL_LOCK:
        last = _LOCAL_COOLDOWNS.get(key)
        if last is not None:
            elapsed = now - last
            if elapsed < cooldown_seconds:
                remaining = int(cooldown_seconds - elapsed) + 1
                raise HTTPException(
                    status_code=429,
                    detail=f"Deployment cooldown active. Please wait {remaining}s before deploying again.",
                    headers={"Retry-After": str(remaining)},
                )
        _LOCAL_COOLDOWNS[key] = now


def get_cooldown_remaining(key: str, cooldown_seconds: int = 120) -> int:
    """Get remaining seconds for a cooldown key, or 0 if inactive."""
    from blockhost_backend.services.api_cache import _get_redis_client

    client = _get_redis_client()
    if client is not None:
        try:
            ttl = client.ttl(key)
            return max(0, int(ttl)) if ttl > 0 else 0
        except Exception:
            pass

    now = time.monotonic()
    with _LOCAL_LOCK:
        last = _LOCAL_COOLDOWNS.get(key)
        if last is not None:
            remaining = int(cooldown_seconds - (now - last))
            return max(0, remaining)
    return 0
