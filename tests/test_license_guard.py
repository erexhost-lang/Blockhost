"""Unit tests for Lemon Squeezy commercial license guard and offline 72-hour grace cache."""

import json
import os
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest

from blockhost_backend.services.license_guard import (
    DEV_BYPASS_TOKEN,
    LicenseValidationError,
    activate_or_validate_license,
    enforce_license_on_startup,
    get_machine_fingerprint,
    load_valid_license_cache,
    save_license_cache,
)


def test_machine_fingerprint_stability():
    name1, secret1 = get_machine_fingerprint()
    name2, secret2 = get_machine_fingerprint()

    assert name1 == name2
    assert secret1 == secret2
    assert len(name1) > 0
    assert len(secret1) > 0


def test_license_cache_roundtrip_and_signature(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"
    instance_name, secret = get_machine_fingerprint()
    license_key = "LK-TEST-123456"
    instance_id = "inst-999"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file):
        # 1. Save cache
        save_license_cache(
            license_key=license_key,
            instance_id=instance_id,
            instance_name=instance_name,
            secret=secret,
        )
        assert cache_file.is_file()

        # 2. Load valid cache
        loaded = load_valid_license_cache(
            license_key=license_key,
            instance_name=instance_name,
            secret=secret,
            max_age_seconds=72 * 3600,
        )
        assert loaded is not None
        assert loaded["license_key"] == license_key
        assert loaded["instance_id"] == instance_id

        # 3. Detect tampering with payload
        raw_json = json.loads(cache_file.read_text(encoding="utf-8"))
        raw_json["data"]["instance_id"] = "hacked-instance"
        cache_file.write_text(json.dumps(raw_json), encoding="utf-8")

        tampered = load_valid_license_cache(
            license_key=license_key,
            instance_name=instance_name,
            secret=secret,
        )
        assert tampered is None

        # 4. Detect expiration (> 72 hours)
        save_license_cache(license_key, instance_id, instance_name, secret)
        raw_json = json.loads(cache_file.read_text(encoding="utf-8"))
        raw_json["data"]["cached_at"] = time.time() - (73 * 3600)  # 73 hours ago
        # re-sign with old timestamp so only age check fails
        from blockhost_backend.services.license_guard import _sign_payload
        raw_json["signature"] = _sign_payload(json.dumps(raw_json["data"], sort_keys=True), secret)
        cache_file.write_text(json.dumps(raw_json), encoding="utf-8")

        expired = load_valid_license_cache(
            license_key=license_key,
            instance_name=instance_name,
            secret=secret,
            max_age_seconds=72 * 3600,
        )
        assert expired is None


def test_lemon_squeezy_successful_activation(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file), \
         patch("httpx.Client.post") as mock_post:

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "activated": True,
            "error": None,
            "license_key": {
                "id": 42,
                "status": "active",
                "key": "LK-ACTIVATE-SUCCESS",
                "activation_limit": 3,
                "activation_usage": 1,
            },
            "instance": {
                "id": "inst-lemon-42",
                "name": "my-server-host",
            },
        }
        mock_post.return_value = mock_resp

        res = activate_or_validate_license("LK-ACTIVATE-SUCCESS")
        assert res["status"] == "activated"
        assert res["instance_id"] == "inst-lemon-42"
        assert cache_file.is_file()


def test_lemon_squeezy_validate_with_cached_instance(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"
    instance_name, secret = get_machine_fingerprint()
    key = "LK-VALIDATE-SUCCESS"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file):
        save_license_cache(
            license_key=key,
            instance_id="inst-cached-99",
            instance_name=instance_name,
            secret=secret,
        )

        with patch("httpx.Client.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "valid": True,
                "license_key": {"status": "active"},
            }
            mock_post.return_value = mock_resp

            res = activate_or_validate_license(key)
            assert res["status"] == "valid"
            assert res["instance_id"] == "inst-cached-99"


def test_lemon_squeezy_offline_grace_fallback(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"
    instance_name, secret = get_machine_fingerprint()
    key = "LK-OFFLINE-KEY"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file):
        save_license_cache(
            license_key=key,
            instance_id="inst-offline-01",
            instance_name=instance_name,
            secret=secret,
        )

        with patch("httpx.Client.post", side_effect=httpx.ConnectError("Network unreachable")):
            res = activate_or_validate_license(key)
            assert res["status"] == "offline_grace"
            assert res["instance_id"] == "inst-offline-01"


def test_lemon_squeezy_activation_rejected(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file), \
         patch("httpx.Client.post") as mock_post:

        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.json.return_value = {
            "activated": False,
            "error": "This license key has reached its maximum activation limit of 3 servers.",
        }
        mock_post.return_value = mock_resp

        with pytest.raises(LicenseValidationError) as exc_info:
            activate_or_validate_license("LK-OVER-LIMIT")

        assert "maximum activation limit" in str(exc_info.value)


def test_enforce_license_on_startup_missing_key():
    with patch("blockhost_backend.services.license_guard.is_test_environment", return_value=False), \
         patch.dict(os.environ, {"BLOCKHOST_LICENSE_KEY": ""}):

        with pytest.raises(LicenseValidationError) as exc_info:
            enforce_license_on_startup()

        assert "BLOCKHOST_LICENSE_KEY environment variable is missing" in str(exc_info.value)


def test_enforce_license_on_startup_dev_bypass():
    with patch("blockhost_backend.services.license_guard.is_test_environment", return_value=True):
        res = enforce_license_on_startup()
        assert res["status"] == "dev_bypass"
        assert res["license_key"] == DEV_BYPASS_TOKEN
