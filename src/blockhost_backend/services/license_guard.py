"""Lemon Squeezy Commercial License Guard for BlockHost Pro.

Enforces:
1. One-time commercial license key validation against Lemon Squeezy.
2. Strict store_id and product_id binding (baked into release_config.json).
3. Active status check (rejects refunded, expired, disabled).
4. Activation limits (up to 3 servers, with friendly deactivation advice).
5. 72-hour offline resiliency (re-validates at most once every 24 hours).
6. License deactivation CLI command to migrate servers.
7. Key masking: Never logs or prints full license keys.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import logging
import os
import socket
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

LEMON_SQUEEZY_API_URL = "https://api.lemonsqueezy.com/v1/licenses"
OFFLINE_GRACE_PERIOD_SECONDS = 72 * 3600  # 72 hours max offline grace
ONLINE_REVALIDATE_INTERVAL_SECONDS = 24 * 3600  # re-validate at most once every 24h
DEV_BYPASS_TOKEN = "DEV_BYPASS_TOKEN"
DEFAULT_CHECKOUT_URL = "https://blockhost.lemonsqueezy.com/checkout/buy/blockhost-pro"


class LicenseValidationError(RuntimeError):
    """Raised when the commercial license key is missing, invalid, expired, refunded, or over limit."""


def mask_license_key(key: Optional[str]) -> str:
    """Masks license key to show only first 4 and last 4 characters for secure logging."""
    if not key:
        return "<none>"
    cleaned = str(key).strip()
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def load_release_config() -> dict[str, Any]:
    """Loads baked-in release configuration (store_id, product_id, checkout_url)."""
    search_paths = [
        Path(__file__).resolve().parent.parent / "release_config.json",
        Path(__file__).resolve().parent / "release_config.json",
        Path("/app/src/blockhost_backend/release_config.json"),
        Path("./release_config.json"),
        Path("./src/blockhost_backend/release_config.json"),
    ]
    for p in search_paths:
        try:
            if p.is_file():
                return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
    return {}


def get_checkout_url() -> str:
    """Returns the commercial checkout URL."""
    cfg = load_release_config()
    return os.getenv("BLOCKHOST_CHECKOUT_URL") or cfg.get("checkout_url") or DEFAULT_CHECKOUT_URL


def get_expected_store_and_product() -> Tuple[Optional[int], Optional[int], Optional[int]]:
    """Returns (store_id, product_id, variant_id) expected for this release build."""
    cfg = load_release_config()
    store_val = os.getenv("LEMON_STORE_ID") if os.getenv("LEMON_STORE_ID") is not None else cfg.get("store_id")
    prod_val = os.getenv("LEMON_PRODUCT_ID") if os.getenv("LEMON_PRODUCT_ID") is not None else cfg.get("product_id")
    var_val = os.getenv("LEMON_VARIANT_ID") if os.getenv("LEMON_VARIANT_ID") is not None else cfg.get("variant_id")

    def _to_int(val: Any) -> Optional[int]:
        if val is None or val == "" or str(val).lower() in ("0", "none", "null"):
            return None
        try:
            return int(val)
        except (ValueError, TypeError):
            return None

    return _to_int(store_val), _to_int(prod_val), _to_int(var_val)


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
    machine_secret = hashlib.sha256(f"{raw_id}:bh-secret-salt-v1".encode("utf-8")).hexdigest()
    return instance_name, machine_secret


def get_license_cache_path() -> Path:
    """Returns a writable location for storing the offline license cache."""
    env_path = os.getenv("BLOCKHOST_LICENSE_CACHE_PATH")
    if env_path:
        return Path(env_path)

    system_path = Path("/etc/blockhost/license_cache.json")
    try:
        system_path.parent.mkdir(parents=True, exist_ok=True)
        test_file = system_path.parent / ".perm_check"
        test_file.touch()
        test_file.unlink()
        return system_path
    except Exception:
        pass

    return Path("./.license_cache.json")


def _sign_payload(payload_str: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload_str.encode("utf-8"), hashlib.sha256).hexdigest()


def save_license_cache(license_key: str, instance_id: str, instance_name: str, secret: str) -> None:
    """Caches a verified license signature locally."""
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
        logger.info("Saved offline license validation cache to %s", cache_path)
    except Exception as exc:
        logger.warning("Could not persist license cache: %s", exc)


def load_valid_license_cache(
    license_key: str,
    instance_name: str,
    secret: str,
    max_age_seconds: float = OFFLINE_GRACE_PERIOD_SECONDS,
) -> Optional[dict[str, Any]]:
    """Loads and cryptographically validates the local cache within max_age_seconds."""
    cache_path = get_license_cache_path()
    if not cache_path.is_file():
        return None

    try:
        content = json.loads(cache_path.read_text(encoding="utf-8"))
        data = content.get("data")
        expected_sig = content.get("signature")
        if not data or not expected_sig:
            return None

        serialized = json.dumps(data, sort_keys=True)
        computed_sig = _sign_payload(serialized, secret)
        if not hmac.compare_digest(computed_sig, expected_sig):
            logger.warning("Tampered license cache detected on %s", cache_path)
            return None

        if data.get("license_key") != license_key:
            return None
        if data.get("instance_name") != instance_name:
            return None

        cached_at = float(data.get("cached_at", 0))
        age = time.time() - cached_at
        if age > max_age_seconds:
            logger.warning("Offline license cache expired (%d seconds old > %d max)", age, max_age_seconds)
            return None

        return data
    except Exception as exc:
        logger.warning("Error reading license cache: %s", exc)
        return None


def clear_license_cache() -> None:
    """Removes the local license cache file upon deactivation."""
    cache_path = get_license_cache_path()
    try:
        if cache_path.is_file():
            cache_path.unlink()
            logger.info("Cleared local license cache from %s", cache_path)
    except Exception as exc:
        logger.warning("Could not delete license cache: %s", exc)


def _verify_license_metadata(data: dict[str, Any]) -> None:
    """Validates Lemon Squeezy response meta against expected store_id and product_id."""
    expected_store_id, expected_product_id, expected_variant_id = get_expected_store_and_product()

    meta = data.get("meta") or {}
    resp_store_id = meta.get("store_id")
    resp_product_id = meta.get("product_id")
    resp_variant_id = meta.get("variant_id")

    if expected_store_id is not None and resp_store_id is not None:
        if int(resp_store_id) != int(expected_store_id):
            raise LicenseValidationError(
                f"License key belongs to store ID {resp_store_id}, expected store ID {expected_store_id}. "
                "This license is for a different store and is not valid for BlockHost Pro."
            )

    if expected_product_id is not None and resp_product_id is not None:
        if int(resp_product_id) != int(expected_product_id):
            raise LicenseValidationError(
                f"License key belongs to product ID {resp_product_id}, expected product ID {expected_product_id}. "
                "This license key was purchased for a different product."
            )

    if expected_variant_id is not None and resp_variant_id is not None:
        if int(resp_variant_id) != int(expected_variant_id):
            raise LicenseValidationError(
                f"License key variant ID {resp_variant_id} does not match expected variant ID {expected_variant_id}."
            )

    lic_obj = data.get("license_key") or {}
    lic_status = str(lic_obj.get("status") or "").lower().strip()
    if lic_status and lic_status != "active":
        raise LicenseValidationError(
            f"License key status is '{lic_status}'. "
            "Keys that are expired, disabled, or refunded cannot be used to run BlockHost Pro."
        )


def activate_or_validate_license(
    license_key: str,
    timeout: float = 12.0,
    client: Optional[httpx.Client] = None,
) -> dict[str, Any]:
    """Activates or validates license key against Lemon Squeezy API."""
    instance_name, machine_secret = get_machine_fingerprint()
    masked_key = mask_license_key(license_key)

    # 1. Check local cache
    cached = load_valid_license_cache(license_key, instance_name, machine_secret)
    if cached:
        cached_at = float(cached.get("cached_at", 0))
        age = time.time() - cached_at
        # If cache is fresh (< 24 hours), avoid unnecessary API calls
        if age < ONLINE_REVALIDATE_INTERVAL_SECONDS:
            logger.info("Using cached license validation (last validated %d hours ago) for %s", int(age // 3600), masked_key)
            return {
                "status": "valid_cached",
                "license_key": license_key,
                "instance_id": cached.get("instance_id", ""),
                "offline_cache": cached,
            }

    http_client = client or httpx.Client(timeout=timeout)
    close_client = client is None

    try:
        # 2. If we have a cached instance_id, try online validate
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
                        _verify_license_metadata(val_data)
                        save_license_cache(license_key, instance_id, instance_name, machine_secret)
                        return {
                            "status": "valid",
                            "license_key": license_key,
                            "instance_id": instance_id,
                            "license_details": val_data.get("license_key"),
                        }
                    else:
                        error_msg = val_data.get("error") or "License key validation failed"
                        if "limit" in str(error_msg).lower():
                            raise LicenseValidationError(
                                "Activation limit reached (maximum 3 servers). "
                                "Please deactivate an old server using 'python -m blockhost_backend.services.license_guard deactivate' "
                                "or contact support at support@blockhost.io."
                            )
                        raise LicenseValidationError(f"Lemon Squeezy License Validation Failed: {error_msg}")
            except (httpx.ConnectError, httpx.TimeoutException) as net_err:
                if cached:
                    logger.warning("Lemon Squeezy API unreachable (%s); using 72-hour offline grace cache for %s", net_err, masked_key)
                    return {
                        "status": "offline_grace",
                        "license_key": license_key,
                        "instance_id": instance_id,
                        "offline_cache": cached,
                    }

        # 3. Otherwise, activate new server instance
        try:
            resp = http_client.post(
                f"{LEMON_SQUEEZY_API_URL}/activate",
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                json={"license_key": license_key, "instance_name": instance_name},
            )
            data = resp.json()
            if resp.status_code == 200 and data.get("activated") is True:
                _verify_license_metadata(data)
                new_instance_id = str((data.get("instance") or {}).get("id") or "")
                save_license_cache(license_key, new_instance_id, instance_name, machine_secret)
                return {
                    "status": "activated",
                    "license_key": license_key,
                    "instance_id": new_instance_id,
                    "license_details": data.get("license_key"),
                }

            # Activation was rejected
            error_msg = str(data.get("error") or data.get("message") or f"HTTP {resp.status_code}")
            logger.error("Lemon Squeezy activation rejected for %s: %s", masked_key, error_msg)

            if "limit" in error_msg.lower():
                raise LicenseValidationError(
                    "Activation limit reached (maximum 3 servers). "
                    "Please deactivate an old server using 'python -m blockhost_backend.services.license_guard deactivate' "
                    "or contact support at support@blockhost.io."
                )

            raise LicenseValidationError(f"Lemon Squeezy License Error: {error_msg}")

        except (httpx.ConnectError, httpx.TimeoutException) as net_err:
            if cached:
                logger.warning("Network offline during activation (%s); falling back to offline grace cache for %s", net_err, masked_key)
                return {
                    "status": "offline_grace",
                    "license_key": license_key,
                    "instance_id": cached.get("instance_id", ""),
                    "offline_cache": cached,
                }
            raise LicenseValidationError(
                f"Could not connect to Lemon Squeezy License API ({net_err}) and no offline grace cache exists. "
                "An internet connection is required for initial activation."
            ) from net_err

    finally:
        if close_client:
            http_client.close()


def deactivate_license(
    license_key: Optional[str] = None,
    instance_id: Optional[str] = None,
    timeout: float = 12.0,
    client: Optional[httpx.Client] = None,
) -> dict[str, Any]:
    """Deactivates the license instance on Lemon Squeezy to free up an activation slot."""
    key = (license_key or os.getenv("BLOCKHOST_LICENSE_KEY") or "").strip()
    inst_id = instance_id

    # If instance_id was not explicitly supplied, read from cache
    instance_name, machine_secret = get_machine_fingerprint()
    if not inst_id:
        cached = load_valid_license_cache(key, instance_name, machine_secret)
        if cached:
            inst_id = cached.get("instance_id")
            if not key:
                key = cached.get("license_key", "")

    if not key or not inst_id:
        raise LicenseValidationError("Cannot deactivate: No active license key or instance ID found in environment or local cache.")

    masked_key = mask_license_key(key)
    logger.info("Requesting Lemon Squeezy deactivation for instance %s (%s)...", inst_id, masked_key)

    http_client = client or httpx.Client(timeout=timeout)
    close_client = client is None

    try:
        resp = http_client.post(
            f"{LEMON_SQUEEZY_API_URL}/deactivate",
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            json={"license_key": key, "instance_id": inst_id},
        )
        data = resp.json()
        if resp.status_code == 200 and data.get("deactivated") is True:
            clear_license_cache()
            logger.info("Successfully deactivated license for instance %s", inst_id)
            return {
                "deactivated": True,
                "instance_id": inst_id,
                "license_key": masked_key,
                "message": "License deactivated successfully. This activation slot is now free for another server.",
            }

        error_msg = data.get("error") or data.get("message") or f"HTTP {resp.status_code}"
        raise LicenseValidationError(f"Deactivation failed: {error_msg}")
    except (httpx.ConnectError, httpx.TimeoutException) as net_err:
        raise LicenseValidationError(f"Could not connect to Lemon Squeezy License API to deactivate: {net_err}") from net_err
    finally:
        if close_client:
            http_client.close()


def print_license_error_banner(error_text: str, license_key: Optional[str] = None) -> None:
    masked = mask_license_key(license_key) if license_key else "<not set>"
    checkout_url = get_checkout_url()
    banner = f"""
================================================================================
🚨 BLOCKHOST PRO — COMMERCIAL LICENSE VERIFICATION FAILED
================================================================================
License Key : {masked}
Error       : {error_text}

To purchase a commercial license or retrieve your key:
  👉 Buy a license: {checkout_url}
  👉 Manage license: Check your Lemon Squeezy Order Receipt email.

Set your license key in your environment or .env:
  export BLOCKHOST_LICENSE_KEY="your-lemon-squeezy-key-here"

To move a license from an old server, run:
  python -m blockhost_backend.services.license_guard deactivate
================================================================================
"""
    logger.critical(banner)
    print(banner, file=sys.stderr)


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

    if is_test_environment():
        logger.info("Running in test environment: Lemon Squeezy license check bypassed.")
        return {"status": "dev_bypass", "license_key": DEV_BYPASS_TOKEN}

    if license_key == DEV_BYPASS_TOKEN:
        logger.info("DEV_BYPASS_TOKEN recognized in developer mode.")
        return {"status": "dev_bypass", "license_key": DEV_BYPASS_TOKEN}

    if not license_key:
        error_msg = (
            "BLOCKHOST_LICENSE_KEY environment variable is missing!\n"
            "BlockHost Pro Self-Hosted Kit requires an active Lemon Squeezy commercial license."
        )
        print_license_error_banner(error_msg, license_key=None)
        raise LicenseValidationError(error_msg)

    try:
        result = activate_or_validate_license(license_key)
        logger.info(
            "✅ Lemon Squeezy License Verified [Status: %s, Instance: %s, Key: %s]",
            result.get("status"),
            result.get("instance_id"),
            mask_license_key(license_key),
        )
        return result
    except LicenseValidationError as lve:
        print_license_error_banner(str(lve), license_key=license_key)
        raise
    except Exception as exc:
        error_msg = f"Unexpected error during license verification: {exc}"
        print_license_error_banner(error_msg, license_key=license_key)
        raise LicenseValidationError(error_msg) from exc


def main() -> None:
    """CLI tool for managing BlockHost Pro license activations."""
    parser = argparse.ArgumentParser(description="BlockHost Pro License Manager")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    subparsers.add_parser("status", help="Check current license activation status")
    deact_parser = subparsers.add_parser("deactivate", help="Deactivate current server on Lemon Squeezy")
    deact_parser.add_argument("--key", help="License key to deactivate", default=None)
    deact_parser.add_argument("--instance-id", help="Instance ID to deactivate", default=None)

    args = parser.parse_args()

    if args.command == "deactivate":
        try:
            res = deactivate_license(license_key=args.key, instance_id=args.instance_id)
            print(f"✅ {res['message']}")
            print(f"   Instance ID : {res['instance_id']}")
            print(f"   License Key : {res['license_key']}")
        except Exception as e:
            print(f"❌ Deactivation failed: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        # Status command or default
        instance_name, machine_secret = get_machine_fingerprint()
        key = os.getenv("BLOCKHOST_LICENSE_KEY") or ""
        cached = load_valid_license_cache(key, instance_name, machine_secret) if key else None
        print("=================================================================")
        print(" 🔑 BlockHost Pro License Status")
        print("=================================================================")
        print(f" Instance Name  : {instance_name}")
        print(f" License Key    : {mask_license_key(key)}")
        if cached:
            cached_at = float(cached.get("cached_at", 0))
            age_hours = round((time.time() - cached_at) / 3600, 1)
            print(f" Cached Status  : Valid (activated {age_hours}h ago)")
            print(f" Instance ID    : {cached.get('instance_id')}")
        else:
            print(" Cached Status  : No valid local cache found.")
        print(f" Store ID Bound : {get_expected_store_and_product()[0] or 'Any (Dev)'}")
        print(f" Product ID     : {get_expected_store_and_product()[1] or 'Any (Dev)'}")
        print("=================================================================")


if __name__ == "__main__":
    main()
