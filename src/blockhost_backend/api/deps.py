from __future__ import annotations

import uuid
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request
from starlette.requests import HTTPConnection
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.core.security import TokenError, decode_token
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import User
from blockhost_backend.services.pat_service import PAT_PREFIX, authenticate_pat
from blockhost_backend.services.rate_limit import check_rate_limit, get_client_ip


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    token: str | None = None,
    db: Session = Depends(get_db),
) -> User:
    raw_token = creds.credentials if creds else token
    if not raw_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = decode_token(raw_token, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
    except (TokenError, ValueError):
        # Not a valid JWT — personal access tokens (bh_pat_...) share the
        # Bearer slot for CLI/CI usage; anything else is rejected.
        if raw_token.startswith(PAT_PREFIX):
            pat_user = authenticate_pat(db, raw_token)
            if pat_user is not None:
                db.commit()
                return pat_user
        raise HTTPException(status_code=401, detail="Invalid access token")
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def authenticate_ws_user(*, token: str | None, db: Session) -> User | None:
    if not token:
        return None
    try:
        payload = decode_token(token, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
    except (TokenError, ValueError):
        return None
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        return None
    return user


async def get_current_user_or_none(
    conn: HTTPConnection,
    db: Session = Depends(get_db),
) -> User | None:
    """Soft auth for router-level rate limiting: None instead of 401.

    Lets an anonymous caller be throttled by IP while an authenticated one is
    throttled by user id — the route itself still enforces authentication.
    """
    raw_token = None
    auth_header = conn.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()
    if not raw_token:
        raw_token = conn.query_params.get("token")
    if not raw_token:
        return None
    try:
        payload = decode_token(raw_token, expected_type="access")
        user_id = uuid.UUID(payload["sub"])
    except (TokenError, ValueError, KeyError):
        if raw_token.startswith(PAT_PREFIX):
            return authenticate_pat(db, raw_token)
        return None
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        return None
    return user


def get_ws_user(
    token: str | None = None,
    db: Session = Depends(get_db),
) -> User:
    user = authenticate_ws_user(token=token, db=db)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


async def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def auth_rate_limit() -> Callable:
    async def _dep(request: Request) -> None:
        settings = get_settings()
        client_ip = get_client_ip(request)
        check_rate_limit(
            f"rl:auth:{client_ip}",
            limit=settings.rate_limit_auth_per_minute,
            window_seconds=60,
        )

    return _dep


def _identity_key(conn: HTTPConnection, user: User | None) -> str:
    ip = get_client_ip(conn)
    return f"u:{user.id}" if user is not None else f"ip:{ip}"


def api_rate_limit(user: User | None = Depends(get_current_user_or_none)) -> Callable:
    """Per-user (or per-IP when anonymous) throttle for expensive endpoints."""
    limit = get_settings().rate_limit_api_per_minute

    def _dep(conn: HTTPConnection) -> None:
        check_rate_limit(
            f"rl:api:{_identity_key(conn, user)}",
            limit=limit,
            window_seconds=60,
        )

    return _dep


def admin_rate_limit() -> Callable:
    async def _dep(request: Request) -> None:
        client_ip = get_client_ip(request)
        check_rate_limit(
            f"rl:admin:{client_ip}",
            limit=get_settings().rate_limit_admin_per_minute,
            window_seconds=60,
        )

    return _dep


def upload_rate_limit() -> Callable:
    async def _dep(request: Request) -> None:
        settings = get_settings()
        client_ip = get_client_ip(request)
        check_rate_limit(
            f"rl:upload:{client_ip}",
            limit=settings.rate_limit_upload_per_minute,
            window_seconds=60,
        )

    return _dep
