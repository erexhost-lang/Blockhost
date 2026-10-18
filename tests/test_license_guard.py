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
    deactivate_license,
    enforce_license_on_startup,
    get_machine_fingerprint,
    load_valid_license_cache,
    mask_license_key,
    save_license_cache,
)


def test_mask_license_key():
    assert mask_license_key("12345678-abcd-ef01-2345-6789abcdef01") == "1234...ef01"
    assert mask_license_key("short") == "****"
    assert mask_license_key(None) == "<none>"
    assert mask_license_key("") == "<none>"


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
            "meta": {
                "store_id": 100,
                "product_id": 200,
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
        # Fast-forward cache timestamp so age is > 24 hours (triggering online validate)
        raw_json = json.loads(cache_file.read_text(encoding="utf-8"))
        raw_json["data"]["cached_at"] = time.time() - (25 * 3600)
        from blockhost_backend.services.license_guard import _sign_payload
        raw_json["signature"] = _sign_payload(json.dumps(raw_json["data"], sort_keys=True), secret)
        cache_file.write_text(json.dumps(raw_json), encoding="utf-8")

        with patch("httpx.Client.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "valid": True,
                "license_key": {"status": "active"},
                "meta": {"store_id": 100, "product_id": 200},
            }
            mock_post.return_value = mock_resp

            res = activate_or_validate_license(key)
            assert res["status"] == "valid"
            assert res["instance_id"] == "inst-cached-99"


def test_lemon_squeezy_fresh_cache_avoids_network(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"
    instance_name, secret = get_machine_fingerprint()
    key = "LK-FRESH-KEY"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file):
        save_license_cache(
            license_key=key,
            instance_id="inst-fresh-01",
            instance_name=instance_name,
            secret=secret,
        )

        with patch("httpx.Client.post") as mock_post:
            # Should NOT make any network call because cache is fresh (< 24h)
            res = activate_or_validate_license(key)
            assert res["status"] == "valid_cached"
            mock_post.assert_not_called()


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
        # Advance age > 24 hours to trigger online attempt
        raw_json = json.loads(cache_file.read_text(encoding="utf-8"))
        raw_json["data"]["cached_at"] = time.time() - (30 * 3600)
        from blockhost_backend.services.license_guard import _sign_payload
        raw_json["signature"] = _sign_payload(json.dumps(raw_json["data"], sort_keys=True), secret)
        cache_file.write_text(json.dumps(raw_json), encoding="utf-8")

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

        assert "maximum 3 servers" in str(exc_info.value)
        assert "deactivate" in str(exc_info.value)


def test_lemon_squeezy_reject_wrong_store_id(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file), \
         patch("blockhost_backend.services.license_guard.get_expected_store_and_product", return_value=(9999, 1234, None)), \
         patch("httpx.Client.post") as mock_post:

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "activated": True,
            "license_key": {"status": "active"},
            "instance": {"id": "inst-1"},
            "meta": {"store_id": 8888, "product_id": 1234},  # wrong store
        }
        mock_post.return_value = mock_resp

        with pytest.raises(LicenseValidationError) as exc_info:
            activate_or_validate_license("LK-WRONG-STORE")

        assert "store ID 8888" in str(exc_info.value)


def test_lemon_squeezy_reject_wrong_product_id(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file), \
         patch("blockhost_backend.services.license_guard.get_expected_store_and_product", return_value=(9999, 1234, None)), \
         patch("httpx.Client.post") as mock_post:

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "activated": True,
            "license_key": {"status": "active"},
            "instance": {"id": "inst-1"},
            "meta": {"store_id": 9999, "product_id": 5555},  # wrong product
        }
        mock_post.return_value = mock_resp

        with pytest.raises(LicenseValidationError) as exc_info:
            activate_or_validate_license("LK-WRONG-PRODUCT")

        assert "product ID 5555" in str(exc_info.value)


def test_lemon_squeezy_reject_disabled_or_refunded(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"

    for bad_status in ("refunded", "disabled", "expired"):
        with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file), \
             patch("httpx.Client.post") as mock_post:

            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "activated": True,
                "license_key": {"status": bad_status},
                "instance": {"id": "inst-1"},
                "meta": {},
            }
            mock_post.return_value = mock_resp

            with pytest.raises(LicenseValidationError) as exc_info:
                activate_or_validate_license("LK-BAD-STATUS")

            assert bad_status in str(exc_info.value).lower()


def test_lemon_squeezy_deactivation_flow(tmp_path: Path):
    cache_file = tmp_path / "license_cache.json"
    instance_name, secret = get_machine_fingerprint()
    key = "LK-DEACTIVATE-KEY"
    instance_id = "inst-to-deact"

    with patch("blockhost_backend.services.license_guard.get_license_cache_path", return_value=cache_file):
        save_license_cache(key, instance_id, instance_name, secret)
        assert cache_file.is_file()

        with patch("httpx.Client.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"deactivated": True}
            mock_post.return_value = mock_resp

            res = deactivate_license(license_key=key, instance_id=instance_id)
            assert res["deactivated"] is True
            assert not cache_file.is_file()  # Cache must be wiped


def test_enforce_license_on_startup_missing_key(monkeypatch):
    monkeypatch.setenv("BLOCKHOST_LICENSE_KEY", "")
    with pytest.raises(LicenseValidationError) as exc_info:
        enforce_license_on_startup()
    assert "BLOCKHOST_LICENSE_KEY environment variable is missing" in str(exc_info.value)


def test_enforce_license_on_startup_success(monkeypatch):
    monkeypatch.setenv("BLOCKHOST_LICENSE_KEY", "BH-TEST-KEY")
    monkeypatch.setattr(
        "blockhost_backend.services.license_guard.activate_or_validate_license",
        lambda key: {"status": "valid", "instance_id": "inst_123"},
    )
    res = enforce_license_on_startup()
    assert res["status"] == "valid"
    assert res["instance_id"] == "inst_123"


def test_enforce_license_pytest_env_var_ignored(monkeypatch):
    """Verify that setting PYTEST_CURRENT_TEST has no effect and cannot bypass license verification."""
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "tests/fake_test.py::test_fake")
    monkeypatch.setenv("BLOCKHOST_LICENSE_KEY", "DEV_BYPASS_TOKEN")
    monkeypatch.setattr(
        "blockhost_backend.services.license_guard.activate_or_validate_license",
        MagicMock(side_effect=LicenseValidationError("Invalid license key")),
    )
    with pytest.raises(LicenseValidationError) as exc_info:
        enforce_license_on_startup()
    assert "Invalid license key" in str(exc_info.value)
