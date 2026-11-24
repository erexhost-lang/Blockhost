"""OpenRouter Key Provisioning & Usage Sync Service.

Manages per-user OpenRouter API keys using OpenRouter's Management API (/api/v1/keys).
Each user can have their own scoped OpenRouter API key with a hard spending limit (in USD)
tied to their Blockhost credit balance (100 credits = $1.00 USD).
"""

from __future__ import annotations

import base64
import hashlib
import logging
import math
import os
from typing import Any, Optional

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.schema import BlockcoinReason, BlockcoinTransaction, User
from blockhost_backend.services.credit_ledger import append_credit_entry

logger = logging.getLogger(__name__)


def _get_fernet() -> Fernet:
    """Derive a stable 32-byte Fernet key from DB_ENCRYPTION_KEY or jwt_secret_key."""
    settings = get_settings()
    db_key = os.environ.get("DB_ENCRYPTION_KEY") or getattr(settings, "db_encryption_key", "")
    if not isinstance(db_key, str):
        db_key = ""
    jwt_key = getattr(settings, "jwt_secret_key", "")
    if not isinstance(jwt_key, str):
        jwt_key = ""
    seed = db_key.strip() or jwt_key or "blockhost-fallback-encryption-seed-32"
    key_bytes = hashlib.sha256(seed.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key_bytes))


def encrypt_api_key(plaintext_key: str) -> str:
    """Encrypt plaintext key string to store safely in DB."""
    f = _get_fernet()
    return f.encrypt(plaintext_key.encode()).decode()


def decrypt_api_key(encrypted_key: str) -> str:
    """Decrypt stored ciphertext back to plaintext key."""
    f = _get_fernet()
    return f.decrypt(encrypted_key.encode()).decode()


class OpenRouterService:
    @staticmethod
    def is_configured() -> bool:
        settings = get_settings()
        return bool(settings.openrouter_management_key or getattr(settings, "openrouter_api_key", ""))

    @classmethod
    def get_or_create_user_key(cls, user: User, db: Session) -> dict[str, Any]:
        """Returns the user's provisioned OpenRouter key details.

        If a key already exists, returns the decrypted key.
        If not and OpenRouter is configured, calls POST /api/v1/keys with user's
        current balance converted to USD.
        """
        settings = get_settings()

        try:
            db.execute(select(User).where(User.id == user.id).with_for_update())
        except Exception:
            pass

        # 1. Existing key already provisioned
        if user.openrouter_api_key_encrypted and user.openrouter_key_hash:
            try:
                plaintext_key = decrypt_api_key(user.openrouter_api_key_encrypted)
                return {
                    "api_key": plaintext_key,
                    "key_hash": user.openrouter_key_hash,
                    "limit_usd": user.openrouter_limit_usd,
                    "base_url": settings.openrouter_base_url,
                    "created": False,
                }
            except Exception as exc:
                logger.error("Failed to decrypt OpenRouter key for user %s: %s", user.id, exc)
                return {
                    "api_key": None,
                    "key_hash": user.openrouter_key_hash,
                    "limit_usd": user.openrouter_limit_usd,
                    "base_url": settings.openrouter_base_url,
                    "created": False,
                    "error": "Failed to decrypt existing OpenRouter key.",
                }

        # 2. Check if management key is configured
        if not settings.openrouter_management_key:
            fallback_key = getattr(settings, "openrouter_api_key", "")
            if fallback_key:
                limit_usd = round(float(user.blockcoin_balance or 0) / 100, 2)
                return {
                    "api_key": fallback_key,
                    "key_hash": "dev-shared-key",
                    "limit_usd": limit_usd,
                    "base_url": settings.openrouter_base_url,
                    "created": False,
                }
            return {
                "api_key": None,
                "key_hash": None,
                "limit_usd": 0.0,
                "base_url": settings.openrouter_base_url,
                "created": False,
                "error": "OpenRouter management key is not configured on this server.",
            }

        # 3. Compute initial limit in USD (100 credits = $1.00).
        initial_limit_usd = max(0.0, round(float(user.blockcoin_balance or 0) / 100, 2))
        if initial_limit_usd <= 0:
            return {
                "api_key": None,
                "key_hash": None,
                "limit_usd": 0.0,
                "base_url": settings.openrouter_base_url,
                "created": False,
                "error": "Insufficient credits to provision an OpenRouter key.",
            }

        headers = {
            "Authorization": f"Bearer {settings.openrouter_management_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "name": f"blockhost-usr-{user.id}",
            "limit": initial_limit_usd,
            "limit_reset": None,  # Fixed pool, never resets automatically
            "include_byok_in_limit": True,
            "external": {
                "user": str(user.id),
            },
        }

        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    f"{settings.openrouter_base_url.rstrip('/')}/keys",
                    headers=headers,
                    json=payload,
                )
                if resp.status_code >= 400:
                    logger.error("OpenRouter key creation failed: %d %s", resp.status_code, resp.text)
                    return {
                        "api_key": None,
                        "key_hash": None,
                        "limit_usd": 0.0,
                        "base_url": settings.openrouter_base_url,
                        "created": False,
                        "error": f"OpenRouter API error: {resp.text}",
                    }
                data = resp.json()
        except Exception as exc:
            logger.exception("Failed to connect to OpenRouter keys API: %s", exc)
            return {
                "api_key": None,
                "key_hash": None,
                "limit_usd": 0.0,
                "base_url": settings.openrouter_base_url,
                "created": False,
                "error": str(exc),
            }

        plaintext_key = data.get("key")
        key_hash = data.get("data", {}).get("hash")
        limit = data.get("data", {}).get("limit", initial_limit_usd)

        if not plaintext_key or not key_hash:
            logger.error("Invalid response from OpenRouter keys endpoint: %s", data)
            return {
                "api_key": None,
                "key_hash": None,
                "limit_usd": 0.0,
                "base_url": settings.openrouter_base_url,
                "created": False,
                "error": "Invalid OpenRouter response",
            }

        user.openrouter_key_hash = key_hash
        user.openrouter_api_key_encrypted = encrypt_api_key(plaintext_key)
        user.openrouter_limit_usd = float(limit or initial_limit_usd)
        user.openrouter_synced_usage_usd = 0.0
        db.commit()

        return {
            "api_key": plaintext_key,
            "key_hash": key_hash,
            "limit_usd": user.openrouter_limit_usd,
            "base_url": settings.openrouter_base_url,
            "created": True,
        }

    @classmethod
    def top_up_user_limit(cls, user: User, additional_usd: float, db: Session) -> bool:
        """Increases the USD limit on the user's OpenRouter key by additional_usd."""
        settings = get_settings()
        if not settings.openrouter_management_key:
            return False
        if not user.openrouter_key_hash:
            res = cls.get_or_create_user_key(user, db)
            return bool(res.get("api_key"))

        new_limit = round(user.openrouter_limit_usd + additional_usd, 2)
        headers = {
            "Authorization": f"Bearer {settings.openrouter_management_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "limit": new_limit,
            "disabled": False,
        }

        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.patch(
                    f"{settings.openrouter_base_url.rstrip('/')}/keys/{user.openrouter_key_hash}",
                    headers=headers,
                    json=payload,
                )
                if resp.status_code >= 400:
                    logger.error("OpenRouter key top-up failed: %d %s", resp.status_code, resp.text)
                    return False
        except Exception as exc:
            logger.exception("Failed to connect to OpenRouter key update API: %s", exc)
            return False

        user.openrouter_limit_usd = new_limit
        db.commit()
        return True

    @classmethod
    def sync_limit_with_balance(cls, user: User, db: Session) -> bool:
        """Reconciles the OpenRouter key USD limit with user's synced usage + current credit balance."""
        settings = get_settings()
        mgmt_key = getattr(settings, "openrouter_management_key", "")
        key_hash = getattr(user, "openrouter_key_hash", None)
        if not (isinstance(mgmt_key, str) and mgmt_key and isinstance(key_hash, str) and key_hash):
            return False

        raw_synced = getattr(user, "openrouter_synced_usage_usd", None)
        synced_usd = float(raw_synced) if isinstance(raw_synced, (int, float)) else 0.0
        new_limit = round(synced_usd + max(0.0, float(user.blockcoin_balance or 0) / 100), 2)
        headers = {
            "Authorization": f"Bearer {mgmt_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "limit": new_limit,
            "disabled": False,
        }

        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.patch(
                    f"{settings.openrouter_base_url.rstrip('/')}/keys/{key_hash}",
                    headers=headers,
                    json=payload,
                )
                if resp.status_code >= 400:
                    logger.error("OpenRouter key limit sync failed: %d %s", resp.status_code, resp.text)
                    return False
        except Exception as exc:
            logger.exception("Failed to connect to OpenRouter key update API: %s", exc)
            return False

        user.openrouter_limit_usd = new_limit
        db.commit()
        return True

    @classmethod
    def sync_user_usage(cls, user: User, db: Session) -> dict[str, Any]:
        """Fetches the latest usage/remaining limit from OpenRouter and syncs incremental delta into user balance."""
        settings = get_settings()
        if not settings.openrouter_management_key or not user.openrouter_key_hash:
            return {
                "synced": False,
                "balance": user.blockcoin_balance,
                "limit_usd": user.openrouter_limit_usd,
            }

        headers = {
            "Authorization": f"Bearer {settings.openrouter_management_key}",
        }

        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    f"{settings.openrouter_base_url.rstrip('/')}/keys/{user.openrouter_key_hash}",
                    headers=headers,
                )
                if resp.status_code >= 400:
                    logger.error("OpenRouter key query failed: %d %s", resp.status_code, resp.text)
                    return {
                        "synced": False,
                        "balance": user.blockcoin_balance,
                        "limit_usd": user.openrouter_limit_usd,
                    }
                data = resp.json().get("data", {})
        except Exception as exc:
            logger.exception("Failed to connect to OpenRouter key inspection API: %s", exc)
            return {
                "synced": False,
                "balance": user.blockcoin_balance,
                "limit_usd": user.openrouter_limit_usd,
            }

        limit = data.get("limit", user.openrouter_limit_usd)
        limit_remaining = data.get("limit_remaining")
        usage = float(data.get("usage", 0.0) or 0.0)

        db.execute(select(User).where(User.id == user.id).with_for_update())
        db.refresh(user)
        raw_prev = getattr(user, "openrouter_synced_usage_usd", None)
        prev_synced = float(raw_prev) if isinstance(raw_prev, (int, float)) else 0.0
        delta_usd = max(0.0, usage - prev_synced)

        if delta_usd > 0:
            charged_credits = math.ceil(delta_usd * 100)  # 100 credits = $1.00 USD
            charged_credits = min(charged_credits, max(0, user.blockcoin_balance or 0))
            if charged_credits:
                append_credit_entry(
                    db,
                    user=user,
                    amount_credits=-charged_credits,
                    entry_type="charge",
                    product="openrouter",
                    idempotency_key=f"openrouter:{user.id}:{usage:.4f}",
                    metadata={"delta_usd": round(delta_usd, 4), "usage_usd": usage},
                )
            user.openrouter_synced_usage_usd = usage
            db.add(
                BlockcoinTransaction(
                    user_id=user.id,
                    amount=-charged_credits,
                    reason=BlockcoinReason.inference,
                    meta={
                        "source": "openrouter_sync",
                        "delta_usd": round(delta_usd, 4),
                        "total_usage_usd": usage,
                    },
                )
            )

        user.openrouter_limit_usd = float(limit or 0.0)
        db.commit()

        return {
            "synced": True,
            "balance": user.blockcoin_balance,
            "limit_usd": user.openrouter_limit_usd,
            "usage_usd": usage,
            "limit_remaining_usd": float(limit_remaining or 0.0) if limit_remaining is not None else None,
        }
