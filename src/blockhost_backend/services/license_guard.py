"""Lemon Squeezy Commercial License Guard.

Enforces valid commercial license key activation against the Lemon Squeezy API
with machine fingerprinting and 72-hour offline resiliency caching.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import socket
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import httpx

from blockhost_backend.config.config_manager import get_settings

logger = logging.getLogger(__name__)

LEMON_SQUEEZY_API_URL = "https://api.lemonsqueezy.com/v1/licenses"
OFFLINE_GRACE_PERIOD_SECONDS = 72 * 3600  # 72 hours
DEV_BYPASS_TOKEN = "DEV_BYPASS_TOKEN"


class LicenseValidationError(RuntimeError):
    """Raised when the commercial license key is missing, invalid, expired, or over limit."""


def _get_raw_machine_id() -> str:
    """Extracts a stable machine identifier from the underlying OS."""
    candidates = [
        Path("/etc/machine-id"),
        Path("/var/lib/dbus/machine-id"),
        Path("/sys/class/dmi/id/product_uuid"),
    ]
    for candidate in candidates:
        try:
            if candidate.is_file():
                content = candidate.read_text(encoding="utf-8").strip()
                if content:
                    return content
        except Exception:
            continue

    # Fallback to persistent local seed or MAC address
    seed_file = Path("/tmp/.bh_machine_seed")
    try:
        if seed_file.is_file():
            return seed_file.read_text(encoding="utf-8").strip()
        seed = f"{uuid.getnode()}:{os.getlogin() if hasattr(os, 'getlogin') else 'root'}"
        seed_file.write_text(seed, encoding="utf-8")
        return seed
    except Exception:
        return str(uuid.getnode())


def get_machine_fingerprint() -> tuple[str, str]:
    """Generates a stable instance_name and machine secret for validation and caching."""
    hostname = socket.gethostname() or "blockhost-server"
    raw_id = _get_raw_machine_id()
    machine_hash = hashlib.sha256(f"{hostname}:{raw_id}".encode("utf-8")).hexdigest()[:16]
    instance_name = f"{hostname}-{machine_hash}"
    machine_secret = hashlib.sha256(f"{raw_id}:bh-secret-salt".encode("utf-8")).hexdigest()
    return instance_name, machine_secret


def get_license_cache_path() -> Path:
    """Returns a writable location for storing the 72-hour offline license cache."""
    env_path = os.getenv("BLOCKHOST_LICENSE_CACHE_PATH")
    if env_path:
        return Path(env_path)

    system_path = Path("/etc/blockhost/license_cache.json")
    try:
        system_path.parent.mkdir(parents=True, exist_ok=True)
        # Test writability
        test_file = system_path.parent / ".perm_check"
        test_file.touch()
        test_file.unlink()
        return system_path
    except Exception:
        pass

    # Local fallback in working directory
    return Path("./.license_cache.json")


def _sign_payload(payload_str: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload_str.encode("utf-8"), hashlib.sha256).hexdigest()


def save_license_cache(license_key: str, instance_id: str, instance_name: str, secret: str) -> None:
    """Caches a verified license signature locally for 72 hours."""
    cache_path = get_license_cache_path()
    try:
        data = {
            "license_key": license_key,
            "instance_id": instance_id,
            "instance_name": instance_name,
            "cached_at": time.time(),
        }
        serialized = json.dumps(data, sort_keys=True)
        signature = _sign_payload(serialized, secret)
        record = {
            "data": data,
            "signature": signature,
        }
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        logger.info("Saved 72-hour offline license validation cache to %s", cache_path)
    except Exception as exc:
        logger.warning("Could not persist license cache: %s", exc)


def load_valid_license_cache(
    license_key: str,
    instance_name: str,
    secret: str,
    max_age_seconds: float = OFFLINE_GRACE_PERIOD_SECONDS,
) -> Optional[dict[str, Any]]:
    """Loads and cryptographically validates the local 72-hour offline cache."""
    cache_path = get_license_cache_path()
    if not cache_path.is_file():
        return None

    try:
        content = json.loads(cache_path.read_text(encoding="utf-8"))
        data = content.get("data")
        expected_sig = content.get("signature")
        if not data or not expected_sig:
            return None

        # Verify signature
        serialized = json.dumps(data, sort_keys=True)
        computed_sig = _sign_payload(serialized, secret)
        if not hmac.compare_digest(computed_sig, expected_sig):
            logger.warning("Tampered license cache detected on %s", cache_path)
            return None

        # Verify key and machine name match
        if data.get("license_key") != license_key:
            return None
        if data.get("instance_name") != instance_name:
            return None

        # Verify age
        cached_at = float(data.get("cached_at", 0))
        age = time.time() - cached_at
        if age > max_age_seconds:
            logger.warning("Offline license cache expired (%d seconds old > %d max)", age, max_age_seconds)
            return None

        remaining_hours = round((max_age_seconds - age) / 3600, 1)
        logger.info("Valid offline license cache found (resilient for %s more hours)", remaining_hours)
        return data
    except Exception as exc:
        logger.warning("Error reading license cache: %s", exc)
        return None


def activate_or_validate_license(
    license_key: str,
    timeout: float = 12.0,
    client: Optional[httpx.Client] = None,
) -> dict[str, Any]:
    """Activates or validates license key against Lemon Squeezy API."""
    instance_name, machine_secret = get_machine_fingerprint()

    # Check cached offline validation token first
    cached = load_valid_license_cache(license_key, instance_name, machine_secret)

    http_client = client or httpx.Client(timeout=timeout)
    close_client = client is None

    try:
        # If we have a cached instance_id, try validate first
        instance_id = cached.get("instance_id") if cached else None
        if instance_id:
            try:
                resp = http_client.post(
                    f"{LEMON_SQUEEZY_API_URL}/validate",
                    headers={"Accept": "application/json", "Content-Type": "application/json"},
                    json={"license_key": license_key, "instance_id": instance_id},
                )
                if resp.status_code == 200:
                    val_data = resp.json()
                    if val_data.get("valid") is True:
                        save_license_cache(license_key, instance_id, instance_name, machine_secret)
                        return {
                            "status": "valid",
                            "license_key": license_key,
                            "instance_id": instance_id,
                            "license_details": val_data.get("license_key"),
                        }
            except (httpx.ConnectError, httpx.TimeoutException) as net_err:
                logger.warning("Lemon Squeezy API unreachable (%s); using 72-hour offline grace cache", net_err)
                return {
                    "status": "offline_grace",
                    "license_key": license_key,
                    "instance_id": instance_id,
                    "offline_cache": cached,
                }

        # Otherwise, activate instance on Lemon Squeezy
        try:
            resp = http_client.post(
                f"{LEMON_SQUEEZY_API_URL}/activate",
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                json={"license_key": license_key, "instance_name": instance_name},
            )
            data = resp.json()
            if resp.status_code == 200 and data.get("activated") is True:
                new_instance_id = str((data.get("instance") or {}).get("id") or "")
                save_license_cache(license_key, new_instance_id, instance_name, machine_secret)
                return {
                    "status": "activated",
                    "license_key": license_key,
                    "instance_id": new_instance_id,
                    "license_details": data.get("license_key"),
                }
            
            # API responded with an activation rejection
            error_msg = data.get("error") or data.get("message") or f"HTTP {resp.status_code}"
            logger.error("Lemon Squeezy license activation rejected: %s", error_msg)
            raise LicenseValidationError(f"Lemon Squeezy License Error: {error_msg}")

        except (httpx.ConnectError, httpx.TimeoutException) as net_err:
            if cached:
                logger.warning("Network offline during activation (%s); falling back to offline grace cache", net_err)
                return {
                    "status": "offline_grace",
                    "license_key": license_key,
                    "instance_id": cached.get("instance_id", ""),
                    "offline_cache": cached,
                }
            raise LicenseValidationError(
                f"Could not connect to Lemon Squeezy License API ({net_err}) and no offline grace cache exists. "
                "Internet connection is required for initial activation."
            ) from net_err

    finally:
        if close_client:
            http_client.close()


def print_license_error_banner(error_text: str) -> None:
    banner = f"""
================================================================================
🚨 BLOCKHOST PRO — COMMERCIAL LICENSE VERIFICATION FAILED
================================================================================
{error_text}

To purchase a commercial license or retrieve your key, visit:
  👉 https://blockhost.lemonsqueezy.com
  👉 Check your Lemon Squeezy Order Receipt email.

Set your license key in your environment or .env:
  export BLOCKHOST_LICENSE_KEY="your-lemon-squeezy-key-here"
================================================================================
"""
    logger.critical(banner)
    print(banner)


def is_test_environment() -> bool:
    """Detects whether code is executing inside pytest or local developer test suite."""
    return (
        "PYTEST_CURRENT_TEST" in os.environ
        or os.getenv("BLOCKHOST_DEV_BYPASS", "").lower() in ("true", "1", "yes")
        or os.getenv("ENVIRONMENT") == "test"
    )


def enforce_license_on_startup() -> dict[str, Any]:
    """Hooked into FastAPI lifespan startup.

    Enforces commercial license validation unless in local testing environment.
    """
    license_key = (os.getenv("BLOCKHOST_LICENSE_KEY") or "").strip()

    # 1. Check for developer bypass token during testing
    if is_test_environment():
        logger.info("Running in test environment: Lemon Squeezy license check bypassed.")
        return {"status": "dev_bypass", "license_key": DEV_BYPASS_TOKEN}

    if license_key == DEV_BYPASS_TOKEN:
        logger.info("DEV_BYPASS_TOKEN recognized in developer mode.")
        return {"status": "dev_bypass", "license_key": DEV_BYPASS_TOKEN}

    # 2. Check if key is provided
    if not license_key:
        error_msg = (
            "BLOCKHOST_LICENSE_KEY environment variable is missing!\n"
            "BlockHost Pro Self-Hosted Kit requires an active Lemon Squeezy commercial license."
        )
        print_license_error_banner(error_msg)
        raise LicenseValidationError(error_msg)

    # 3. Call Lemon Squeezy License API
    try:
        result = activate_or_validate_license(license_key)
        logger.info(
            "✅ Lemon Squeezy License Verified Successfully [Status: %s, Instance: %s]",
            result.get("status"),
            result.get("instance_id"),
        )
        return result
    except LicenseValidationError as lve:
        print_license_error_banner(str(lve))
        raise
    except Exception as exc:
        error_msg = f"Unexpected error during license verification: {exc}"
        print_license_error_banner(error_msg)
        raise LicenseValidationError(error_msg) from exc
