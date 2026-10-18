from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from pwdlib import PasswordHash
from blockhost_backend.config.config_manager import get_settings


_pwd_context = None


def _get_pwd_context() -> PasswordHash:
    global _pwd_context
    if _pwd_context is None:
        _pwd_context = PasswordHash.recommended()
    return _pwd_context


def hash_password(password: str) -> str:
    return _get_pwd_context().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return _get_pwd_context().verify(password, password_hash)
    except Exception:
        return False


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _create_token(*, subject: str, expires_seconds: int, token_type: str) -> str:
    settings = get_settings()
    now = _utcnow()
    payload = {
        "sub": subject,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_seconds)).timestamp()),
        "jti": str(uuid.uuid4()),
    }
    if settings.jwt_private_key:
        return jwt.encode(payload, settings.jwt_private_key, algorithm="RS256", headers={"kid": settings.jwt_key_id})
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(*, subject: str, expires_seconds: int) -> str:
    return _create_token(subject=subject, expires_seconds=expires_seconds, token_type="access")


def create_refresh_token(*, subject: str, expires_seconds: int) -> str:
    return _create_token(subject=subject, expires_seconds=expires_seconds, token_type="refresh")


class TokenError(Exception):
    pass


def decode_token(token: str, *, expected_type: str) -> dict:
    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg")
        pub_key = getattr(settings, "jwt_public_key", "") or ""
        priv_key = getattr(settings, "jwt_private_key", "") or ""
        has_rs256 = bool(pub_key or (isinstance(priv_key, str) and priv_key.strip()))
        if alg == "RS256":
            if not pub_key:
                raise JWTError("RS256 token but no public key configured")
            payload = jwt.decode(token, pub_key, algorithms=["RS256"])
        elif alg == "HS256" and settings.jwt_secret_key:
            # Reject default/insecure secret fallback when RS256 public key is present
            if settings.jwt_secret_key in ("change-me", "dev-secret", "change-me-in-dev") and has_rs256:
                raise JWTError("HS256 token rejected: insecure secret while RS256 is enabled")
            # Strictly prohibit HS256 downgrade in production mode when RS256 is configured
            if getattr(settings, "production_mode", None) is True and has_rs256:
                raise JWTError("HS256 downgrade prohibited in production when RS256 is enabled")
            payload = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
        else:
            raise JWTError(f"Unsupported algorithm: {alg}")
    except JWTError as e:
        raise TokenError("Invalid token") from e
    # Accept legacy Trivia tokens that omit `type` as access tokens so one JWT
    # secret can unify Blockhost + Trivia during the identity migration.
    token_type = payload.get("type")
    if token_type is None and expected_type == "access":
        token_type = "access"
    if token_type != expected_type:
        raise TokenError("Invalid token type")
    if not payload.get("sub"):
        raise TokenError("Missing subject")
    return payload
