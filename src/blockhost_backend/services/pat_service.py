"""Personal access tokens (PATs) for CLI/CI — long-lived `bh_pat_` bearers.

Unlike JWTs these are database-backed: revocation is immediate, the raw token
is shown exactly once at creation, and only its SHA-256 hash is stored
(mirroring the node-agent token pattern in services/node_auth.py).
"""

from __future__ import annotations

import hashlib
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.database.schema import PersonalAccessToken, User, utcnow

PAT_PREFIX = "bh_pat_"


def generate_pat() -> tuple[str, str, str]:
    """Return (raw_token, display_prefix, sha256_hash).

    The raw token is only ever available at creation time.
    """
    raw = PAT_PREFIX + secrets.token_urlsafe(32)
    return raw, raw[: len(PAT_PREFIX) + 6], hash_pat(raw)


def hash_pat(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def authenticate_pat_with_scopes(db: Session, raw_token: str) -> tuple[User, list[str]] | None:
    """Resolve a PAT and its granted scopes, or None if invalid."""
    if not raw_token.startswith(PAT_PREFIX):
        return None
    row = db.execute(
        select(PersonalAccessToken).where(
            PersonalAccessToken.token_hash == hash_pat(raw_token),
            PersonalAccessToken.revoked_at.is_(None),
        )
    ).scalars().first()
    if row is None:
        return None
    if row.expires_at is not None and row.expires_at <= utcnow():
        return None
    user = db.get(User, row.user_id)
    if user is None or user.deleted_at is not None:
        return None
    row.last_used_at = utcnow()
    db.add(row)
    return user, list(row.scopes or [])


def authenticate_pat(db: Session, raw_token: str) -> User | None:
    result = authenticate_pat_with_scopes(db, raw_token)
    return result[0] if result else None
