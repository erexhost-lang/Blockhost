"""Credit metering tests: pricing math, internal spend API, Paddle credit packs."""

import uuid
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from blockhost_backend.main import app
from blockhost_backend.database.schema import User

client = TestClient(app)

USER_ID = uuid.uuid4()


def _price(pattern="gpt-4o", usd_in="2.50", usd_out="10.00"):
    from blockhost_backend.database.schema import ModelPrice

    return ModelPrice(
        model_pattern=pattern,
        usd_per_mtok_input=Decimal(usd_in),
        usd_per_mtok_output=Decimal(usd_out),
        active=True,
    )


def _user(balance=1000):
    from blockhost_backend.database.schema import User

    user = MagicMock(spec=User)
    user.id = USER_ID
    user.blockcoin_balance = balance
    user.paddle_customer_id = None
    return user


@pytest.fixture
def mock_db():
    from blockhost_backend.database.db import get_db

    session = MagicMock(spec=Session)

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    yield session
    app.dependency_overrides.clear()


def _override_internal_auth():
    from blockhost_backend.api.internal import verify_internal_token

    app.dependency_overrides[verify_internal_token] = lambda: None


# --- pure pricing math -------------------------------------------------------


def test_price_spend_math():
    from blockhost_backend.api.credits_internal import price_spend

    price = _price()  # $2.50 in / $10.00 out per Mtok
    # 100k input + 50k output = $0.25 + $0.50 = $0.75 -> 1 credit (1 credit = $1.00)
    assert price_spend(price, 100_000, 50_000) == 1
    # 1M input tokens alone -> $2.50 -> 3 credits
    assert price_spend(price, 1_000_000, 0) == 3
    # tiny usage still meters at 1 credit
    assert price_spend(price, 1, 1) == 1


def test_price_spend_cheap_model():
    from blockhost_backend.api.credits_internal import price_spend

    price = _price(pattern="gpt-4o-mini", usd_in="0.15", usd_out="0.60")
    # $0.75 -> 1 credit
    assert price_spend(price, 1_000_000, 1_000_000) == 1


# --- price lookup ------------------------------------------------------------


def test_find_model_price_exact_beats_wildcard(mock_db):
    from blockhost_backend.api.credits_internal import find_model_price

    exact = _price(pattern="glm-5.3-flash")
    wildcard = _price(pattern="glm-*")
    result = MagicMock()
    result.scalars.return_value.all.return_value = [wildcard, exact]
    mock_db.execute.return_value = result

    assert find_model_price(mock_db, "glm-5.3-flash") is exact
    assert find_model_price(mock_db, "glm-9.0") is wildcard
    assert find_model_price(mock_db, "unknown-model") is None


# --- internal spend API -------------------------------------------------------


def _spend_body(**overrides):
    body = {
        "user_id": str(USER_ID),
        "model": "gpt-4o",
        "prompt_tokens": 100_000,
        "completion_tokens": 50_000,
        "idempotency_key": "msg-" + uuid.uuid4().hex,
    }
    body.update(overrides)
    return body


def test_spend_happy_path(mock_db):
    from blockhost_backend.database.schema import ProcessedSpendKey, User as UserModel

    _override_internal_auth()
    user = _user(balance=1000)
    price = _price()

    def db_get(model, key):
        if model is ProcessedSpendKey:
            return None
        if model is UserModel:
            return user
        return None

    mock_db.get.side_effect = db_get
    result = MagicMock()
    result.scalars.return_value.all.return_value = [price]
    mock_db.execute.return_value = result

    resp = client.post("/api/internal/credits/spend", json=_spend_body())
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["charged_credits"] == 1
    assert data["balance"] == 999
    assert user.blockcoin_balance == 999
    assert mock_db.add.call_count == 2  # ledger row + idempotency key
    mock_db.commit.assert_called()


def test_spend_insufficient_balance(mock_db):
    from blockhost_backend.database.schema import ProcessedSpendKey, User as UserModel

    _override_internal_auth()
    user = _user(balance=0)

    def db_get(model, key):
        if model is ProcessedSpendKey:
            return None
        if model is UserModel:
            return user
        return None

    mock_db.get.side_effect = db_get
    result = MagicMock()
    result.scalars.return_value.all.return_value = [_price()]
    mock_db.execute.return_value = result

    resp = client.post("/api/internal/credits/spend", json=_spend_body())
    assert resp.status_code == 402


def test_spend_idempotent_replay(mock_db):
    from blockhost_backend.database.schema import ProcessedSpendKey

    _override_internal_auth()
    replay = MagicMock(spec=ProcessedSpendKey)
    replay.charged_credits = 1
    replay.balance_after = 999
    mock_db.get.return_value = replay

    resp = client.post("/api/internal/credits/spend", json=_spend_body())
    assert resp.status_code == 200
    assert resp.json() == {"balance": 999, "charged_credits": 1}
    mock_db.add.assert_not_called()  # no double charge


def test_spend_unknown_model_rejected(mock_db):
    from blockhost_backend.database.schema import ProcessedSpendKey, User as UserModel

    _override_internal_auth()

    def db_get(model, key):
        if model is ProcessedSpendKey:
            return None
        if model is UserModel:
            return _user(balance=1000)
        return None

    mock_db.get.side_effect = db_get
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    mock_db.execute.return_value = result

    resp = client.post("/api/internal/credits/spend", json=_spend_body())
    assert resp.status_code == 422


def test_spend_requires_internal_token(mock_db):
    resp = client.post("/api/internal/credits/spend", json=_spend_body())
    assert resp.status_code in (401, 403)


def test_spend_clamps_to_balance(mock_db):
    """A residual balance settles the in-flight prompt down to exactly zero — never negative, never free."""
    from blockhost_backend.database.schema import ProcessedSpendKey, User as UserModel

    _override_internal_auth()
    user = _user(balance=1)  # spend would cost 3 credits ($2.50)

    def db_get(model, key):
        if model is ProcessedSpendKey:
            return None
        if model is UserModel:
            return user
        return None

    mock_db.get.side_effect = db_get
    result = MagicMock()
    result.scalars.return_value.all.return_value = [_price()]
    mock_db.execute.return_value = result

    resp = client.post("/api/internal/credits/spend", json=_spend_body(prompt_tokens=1_000_000, completion_tokens=0))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["charged_credits"] == 1
    assert data["balance"] == 0
    assert user.blockcoin_balance == 0
    rows = _ledger_rows(mock_db)
    assert len(rows) == 1
    assert rows[0].amount == -1
    assert rows[0].meta["requested_credits"] == 3


# --- internal token split ------------------------------------------------------


def _creds(token: str):
    from fastapi.security import HTTPAuthorizationCredentials

    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _internal_settings(internal: str, fleet: str, production_mode: bool = False):
    settings = MagicMock()
    settings.internal_api_token = internal
    settings.worker_agent_token = fleet
    settings.production_mode = production_mode
    return settings


def test_internal_token_preferred_over_fleet_token():
    from blockhost_backend.api.internal import verify_internal_token
    from fastapi import HTTPException

    with patch("blockhost_backend.api.internal.get_settings", return_value=_internal_settings("new-token", "fleet-token")):
        verify_internal_token(_creds("new-token"))  # accepted
        with pytest.raises(HTTPException):
            verify_internal_token(_creds("fleet-token"))  # fleet token no longer valid here


def test_internal_token_falls_back_to_fleet_token():
    from blockhost_backend.api.internal import verify_internal_token

    with patch("blockhost_backend.api.internal.get_settings", return_value=_internal_settings("", "fleet-token")):
        verify_internal_token(_creds("fleet-token"))  # transitional legacy acceptance (dev only)


def test_internal_token_rejects_fleet_token_in_production():
    """PRODUCTION_MODE must fail closed: the worker token (whose dev default
    is publicly known) must never open /api/internal/*."""
    from blockhost_backend.api.internal import verify_internal_token
    from fastapi import HTTPException

    with patch(
        "blockhost_backend.api.internal.get_settings",
        return_value=_internal_settings("", "fleet-token", production_mode=True),
    ):
        with pytest.raises(HTTPException):
            verify_internal_token(_creds("fleet-token"))


def test_internal_token_rejects_when_nothing_configured():
    from blockhost_backend.api.internal import verify_internal_token
    from fastapi import HTTPException

    with patch("blockhost_backend.api.internal.get_settings", return_value=_internal_settings("", "")):
        with pytest.raises(HTTPException):
            verify_internal_token(_creds("anything"))


# --- Paddle webhook credit packs ----------------------------------------------


def _ledger_rows(mock_db):
    return [
        call.args[0]
        for call in mock_db.add.call_args_list
        if type(call.args[0]).__name__ == "BlockcoinTransaction"
    ]


def test_webhook_credit_pack_credits_balance(mock_db):
    from blockhost_backend.database.schema import ProcessedWebhookEvent

    buyer = _user(balance=0)

    def db_get(model, key):
        if model is ProcessedWebhookEvent:
            return None
        if model is User:
            return buyer
        return None

    mock_db.get.side_effect = db_get

    payload = {
        "event_id": "evt_" + uuid.uuid4().hex,
        "event_type": "transaction.completed",
        "data": {
            "id": "txn_" + uuid.uuid4().hex,
            "currency_code": "USD",
            "details": {"totals": {"grand_total": "1000"}},
            "custom_data": {
                "resource_type": "credit_pack",
                "pack": "starter",
                "user_id": str(USER_ID),
            },
        },
    }

    with (
        patch("blockhost_backend.api.billing.verify_paddle_signature", return_value=True),
        patch("blockhost_backend.api.billing.get_settings") as mock_settings,
    ):
        mock_settings.return_value.paddle_webhook_secret = "test-secret"
        resp = client.post(
            "/api/billing/paddle/webhook",
            json=payload,
            headers={"Paddle-Signature": "sig=whatever"},
        )

    assert resp.status_code == 200, resp.text
    assert buyer.blockcoin_balance == 10  # starter pack credited (1 credit = $1.00)
    rows = _ledger_rows(mock_db)
    assert len(rows) == 1
    assert rows[0].amount == 10


def test_webhook_credit_pack_unknown_user_ignored(mock_db):
    from blockhost_backend.database.schema import ProcessedWebhookEvent

    mock_db.get.return_value = None  # no replay, no user

    payload = {
        "event_id": "evt_" + uuid.uuid4().hex,
        "event_type": "transaction.completed",
        "data": {
            "id": "txn_" + uuid.uuid4().hex,
            "custom_data": {
                "resource_type": "credit_pack",
                "pack": "starter",
                "user_id": str(USER_ID),
            },
        },
    }

    with (
        patch("blockhost_backend.api.billing.verify_paddle_signature", return_value=True),
        patch("blockhost_backend.api.billing.get_settings") as mock_settings,
    ):
        mock_settings.return_value.paddle_webhook_secret = "test-secret"
        resp = client.post(
            "/api/billing/paddle/webhook",
            json=payload,
            headers={"Paddle-Signature": "sig=whatever"},
        )

    assert resp.status_code == 200
    assert _ledger_rows(mock_db) == []  # unknown user: nothing credited


# --- OpenRouter key provisioning and usage sync tests -------------------------

def test_openrouter_service_encrypt_decrypt_roundtrip():
    from blockhost_backend.services.openrouter_service import decrypt_api_key, encrypt_api_key

    raw_key = "sk-or-v1-abcdef1234567890abcdef"
    encrypted = encrypt_api_key(raw_key)
    assert encrypted != raw_key
    decrypted = decrypt_api_key(encrypted)
    assert decrypted == raw_key


def test_openrouter_get_or_create_user_key_existing():
    from blockhost_backend.services.openrouter_service import OpenRouterService, encrypt_api_key

    user = _user(balance=5000)
    user.openrouter_key_hash = "hash_123"
    user.openrouter_api_key_encrypted = encrypt_api_key("sk-or-v1-existing")
    user.openrouter_limit_usd = 50.0

    mock_db = MagicMock()
    result = OpenRouterService.get_or_create_user_key(user, mock_db)
    assert result["api_key"] == "sk-or-v1-existing"
    assert result["key_hash"] == "hash_123"
    assert result["created"] is False


def test_openrouter_top_up_user_limit():
    from blockhost_backend.services.openrouter_service import OpenRouterService

    user = _user(balance=1000)
    user.openrouter_key_hash = "hash_abc"
    user.openrouter_limit_usd = 10.0

    mock_db = MagicMock()
    with (
        patch("blockhost_backend.services.openrouter_service.get_settings") as mock_settings,
        patch("httpx.Client.patch") as mock_patch,
    ):
        mock_settings.return_value.openrouter_management_key = "test_mgmt_key"
        mock_settings.return_value.openrouter_base_url = "https://openrouter.ai/api/v1"
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_patch.return_value = mock_resp

        success = OpenRouterService.top_up_user_limit(user, 15.0, mock_db)
        assert success is True
        assert user.openrouter_limit_usd == 25.0
        mock_db.commit.assert_called_once()
