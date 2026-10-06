"""Sliding-window rate limiting with Redis + in-process fallback."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque

from fastapi import HTTPException

logger = logging.getLogger(__name__)

_LOCAL_BUCKETS: dict[str, deque[float]] = {}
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
        allowed = _local_check(key, limit=limit, window_seconds=window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(window_seconds)},
        )
