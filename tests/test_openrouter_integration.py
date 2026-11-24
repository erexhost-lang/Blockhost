"""End-to-end integration verification for OpenRouter key provisioning, top-up, and sync."""

import uuid
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from blockhost_backend.main import app
from blockhost_backend.database.schema import User
from blockhost_backend.services.openrouter_service import OpenRouterService, decrypt_api_key

client = TestClient(app)
TEST_USER_ID = uuid.uuid4()


@pytest.fixture
def test_user():
    user = MagicMock(spec=User)
    user.id = TEST_USER_ID
    user.blockcoin_balance = 2500  # $25.00 USD (100 credits = $1.00)
    user.paddle_customer_id = None
    user.openrouter_key_hash = None
    user.openrouter_api_key_encrypted = None
    user.openrouter_limit_usd = 0.0
    return user


def test_user_openrouter_key_provisioning_flow(test_user):
    """Verifies that an un-keyed user requesting their key gets a provisioned OpenRouter key."""
    from blockhost_backend.database.db import get_db
    from blockhost_backend.api.deps import get_current_user

    mock_db = MagicMock()
    mock_db.execute.return_value.scalars.return_value.first.return_value = None
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: test_user

    with (
        patch("blockhost_backend.services.openrouter_service.get_settings") as mock_settings,
        patch("httpx.Client.post") as mock_post,
    ):
        mock_settings.return_value.openrouter_management_key = "test_mgmt_key_xyz"
        mock_settings.return_value.openrouter_base_url = "https://openrouter.ai/api/v1"
        mock_settings.return_value.jwt_secret_key = "test-jwt-secret-key-32-bytes!!"

        mock_resp = MagicMock()
        mock_resp.status_code = 201
        mock_resp.json.return_value = {
            "key": "sk-or-v1-real-provisioned-key-12345",
            "data": {
                "hash": "hash_provisioned_abc",
                "limit": 25.0,
                "limit_remaining": 25.0,
            },
        }
        mock_post.return_value = mock_resp

        # 1. Call GET /api/credits/openrouter-key
        resp = client.get("/api/credits/openrouter-key")
        assert resp.status_code == 200
        data = resp.json()

        # Check returned details
        assert data["api_key"] == "sk-or-v1-real-provisioned-key-12345"
        assert data["key_hash"] == "hash_provisioned_abc"
        assert data["limit_usd"] == 25.0
        assert data["created"] is True

        # Check what was stored in the User object
        assert test_user.openrouter_key_hash == "hash_provisioned_abc"
        assert test_user.openrouter_limit_usd == 25.0
        # In DB, the key MUST be encrypted, never plaintext
        assert test_user.openrouter_api_key_encrypted != "sk-or-v1-real-provisioned-key-12345"
        assert decrypt_api_key(test_user.openrouter_api_key_encrypted) == "sk-or-v1-real-provisioned-key-12345"

        # 2. Subsequent call returns existing key without hitting OpenRouter POST again
        mock_post.reset_mock()
        resp2 = client.get("/api/credits/openrouter-key")
        assert resp2.status_code == 200
        assert resp2.json()["api_key"] == "sk-or-v1-real-provisioned-key-12345"
        assert resp2.json()["created"] is False
        mock_post.assert_not_called()

    app.dependency_overrides.clear()


def test_internal_user_key_endpoint_for_studio(test_user):
    """Verifies that Studio can fetch user keys via the internal token endpoint."""
    from blockhost_backend.database.db import get_db
    from blockhost_backend.api.internal import verify_internal_token

    mock_db = MagicMock()
    mock_db.get.return_value = test_user
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[verify_internal_token] = lambda: None

    with (
        patch("blockhost_backend.services.openrouter_service.get_settings") as mock_settings,
        patch("httpx.Client.post") as mock_post,
    ):
        mock_settings.return_value.openrouter_management_key = "test_mgmt_key"
        mock_settings.return_value.openrouter_base_url = "https://openrouter.ai/api/v1"
        mock_settings.return_value.jwt_secret_key = "test-secret"

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "key": "sk-or-v1-internal-key",
            "data": {"hash": "hash_int", "limit": 25.0},
        }
        mock_post.return_value = mock_resp

        resp = client.get(f"/api/internal/credits/user-key/{test_user.id}")
        assert resp.status_code == 200
        assert resp.json()["api_key"] == "sk-or-v1-internal-key"

    app.dependency_overrides.clear()


def test_sync_user_usage_updates_balance(test_user):
    """Verifies that OpenRouter sync endpoint updates user credit balance from limit_remaining."""
    from blockhost_backend.database.db import get_db
    from blockhost_backend.api.deps import get_current_user

    test_user.openrouter_key_hash = "hash_existing"
    test_user.openrouter_limit_usd = 25.0
    test_user.blockcoin_balance = 2500  # $25.00 USD (100 credits = $1.00)

    mock_db = MagicMock()
    mock_db.execute.return_value.scalars.return_value.first.return_value = None
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: test_user

    with (
        patch("blockhost_backend.services.openrouter_service.get_settings") as mock_settings,
        patch("httpx.Client.get") as mock_get,
    ):
        mock_settings.return_value.openrouter_management_key = "test_mgmt_key"
        mock_settings.return_value.openrouter_base_url = "https://openrouter.ai/api/v1"

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        # User spent $8.50, remaining limit is $16.50
        mock_resp.json.return_value = {
            "data": {
                "hash": "hash_existing",
                "limit": 25.0,
                "limit_remaining": 16.50,
                "usage": 8.50,
            }
        }
        mock_get.return_value = mock_resp

        resp = client.post("/api/credits/sync-openrouter")
        assert resp.status_code == 200
        data = resp.json()
        assert data["synced"] is True
        assert data["usage_usd"] == 8.50
        assert data["limit_remaining_usd"] == 16.50

        # Balance must now be $16.50 (2,500 - 850 cent credits for $8.50 usage).
        assert test_user.blockcoin_balance == 1650
        mock_db.commit.assert_called_once()

    app.dependency_overrides.clear()
