"""Scale-pass hardening tests: per-node agent bearer, RS256/JWKS, DLQ, TTL purge."""

import uuid
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from blockhost_backend.database.schema import Node


# --- per-node agent bearer ------------------------------------------------------


def _node(**kwargs):
    node = MagicMock(spec=Node)
    node.id = uuid.uuid4()
    node.name = "node-a"
    node.agent_token_encrypted = None
    for k, v in kwargs.items():
        setattr(node, k, v)
    return node


def test_agent_bearer_prefers_node_token():
    from blockhost_backend.services.node_auth import agent_bearer

    node = _node(agent_token_encrypted="per-node-secret")
    assert agent_bearer(node) == "per-node-secret"


def test_agent_bearer_falls_back_to_shared_token():
    from blockhost_backend.services.node_auth import agent_bearer

    node = _node(agent_token_encrypted=None)
    with patch("blockhost_backend.services.node_auth.get_settings") as gs:
        gs.return_value.worker_agent_token = "shared-fleet-token"
        assert agent_bearer(node) == "shared-fleet-token"


def test_agent_headers_use_node_token():
    from blockhost_backend.services.agent_client import agent_headers

    node = _node(agent_token_encrypted="per-node-secret", ip_address="10.0.0.5", agent_port=9000)
    headers = agent_headers(node)
    assert headers == {"Authorization": "Bearer per-node-secret"}


def test_agent_base_url_scheme():
    from blockhost_backend.services.agent_client import agent_base_url

    node = _node(ip_address="10.0.0.5", agent_port=9000)
    with patch("blockhost_backend.services.agent_client.get_settings") as gs:
        gs.return_value.agent_scheme = "https"
        assert agent_base_url(node) == "https://10.0.0.5:9000"
        gs.return_value.agent_scheme = "http"
        assert agent_base_url(node) == "http://10.0.0.5:9000"


# --- RS256 signing + JWKS --------------------------------------------------------


@pytest.fixture(scope="module")
def rsa_keys():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return private_pem, public_pem


def _rs256_settings(private_pem, public_pem):
    settings = MagicMock()
    settings.jwt_private_key = private_pem
    settings.jwt_public_key = public_pem
    settings.jwt_key_id = "test-kid"
    settings.jwt_secret_key = "legacy-hs256-secret-legacy-hs256-secret"
    settings.jwt_algorithm = "HS256"
    return settings


def test_rs256_round_trip(rsa_keys):
    from blockhost_backend.core.security import create_access_token, decode_token

    private_pem, public_pem = rsa_keys
    with patch("blockhost_backend.core.security.get_settings", return_value=_rs256_settings(*rsa_keys)):
        token = create_access_token(subject=str(uuid.uuid4()), expires_seconds=300)
        header_alg = token.split(".")[0]
        import base64, json

        assert json.loads(base64.urlsafe_b64decode(header_alg + "=="))["alg"] == "RS256"
        payload = decode_token(token, expected_type="access")
        assert payload["type"] == "access"


def test_hs256_fallback_still_verified(rsa_keys):
    from blockhost_backend.core.security import create_access_token, decode_token

    private_pem, public_pem = rsa_keys
    settings = _rs256_settings(private_pem, public_pem)
    settings.jwt_private_key = ""  # legacy deployment
    with patch("blockhost_backend.core.security.get_settings", return_value=settings):
        token = create_access_token(subject=str(uuid.uuid4()), expires_seconds=300)
        assert decode_token(token, expected_type="access")["type"] == "access"


def test_rs256_token_rejected_without_public_key(rsa_keys):
    from blockhost_backend.core.security import TokenError, create_access_token, decode_token

    private_pem, public_pem = rsa_keys
    settings = _rs256_settings(private_pem, public_pem)
    settings.jwt_public_key = ""  # public key not configured
    with patch("blockhost_backend.core.security.get_settings", return_value=settings):
        token = create_access_token(subject=str(uuid.uuid4()), expires_seconds=300)
        with pytest.raises(TokenError):
            decode_token(token, expected_type="access")


def test_jwks_endpoint_shape(rsa_keys):
    from fastapi.testclient import TestClient

    from blockhost_backend.api.jwks import get_jwks

    private_pem, public_pem = rsa_keys
    with patch("blockhost_backend.api.jwks.get_settings", return_value=_rs256_settings(*rsa_keys)):
        jwks = get_jwks()
    key = jwks["keys"][0]
    assert key["kty"] == "RSA"
    assert key["alg"] == "RS256"
    assert key["kid"] == "test-kid"
    assert len(key["n"]) > 100 and key["e"] == "AQAB"


# --- single_flight --------------------------------------------------------------


def test_single_flight_runs_function_on_sqlite():
    from blockhost_backend.worker.base import single_flight

    calls = []

    @single_flight("test-lock")
    def job():
        calls.append(1)
        return "done"

    assert job() == "done"
    assert calls == [1]


# --- TTL purge -------------------------------------------------------------------


def test_purge_expired_processed_keys():
    import os
    import tempfile

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from blockhost_backend.database.schema import Base, ProcessedSpendKey, ProcessedWebhookEvent

    with tempfile.TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{tmp}/t.db")
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)

        import datetime as dt

        old = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)
        with Session() as db:
            db.add(ProcessedSpendKey(key="old", charged_credits=1, balance_after=0, created_at=old))
            db.add(ProcessedSpendKey(key="new", charged_credits=1, balance_after=0))
            db.add(ProcessedWebhookEvent(event_id="old-evt", provider="paddle", event_type="t", processed_at=old))
            db.add(ProcessedWebhookEvent(event_id="new-evt", provider="paddle", event_type="t"))
            db.commit()

        with patch("blockhost_backend.database.db.SessionLocal", Session):
            from blockhost_backend.worker.tasks import purge_expired_processed_keys

            # the task opens its own SessionLocal; patch it in the tasks module
            import blockhost_backend.worker.tasks as tasks_mod

            with patch.object(tasks_mod, "SessionLocal", Session):
                result = purge_expired_processed_keys.run()

        assert result["processed_spend_keys"] == 1
        assert result["processed_webhook_events"] == 1
        with Session() as db:
            remaining_keys = {k for (k,) in db.execute(select(ProcessedSpendKey.key)).all()}
            assert remaining_keys == {"new"}


# --- dead-letter -----------------------------------------------------------------


def test_failed_task_writes_dead_letter():
    import tempfile

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from blockhost_backend.database.schema import Base, FailedJob

    with tempfile.TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{tmp}/t.db")
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)

        import blockhost_backend.worker.base as base_mod

        task = base_mod.BlockhostTask()
        task.name = "unit_test_task"
        with patch.object(base_mod, "SessionLocal", Session):
            task.on_failure(ValueError("boom"), "task-123", ("arg",), {"k": 1}, None)

        with Session() as db:
            rows = db.execute(select(FailedJob)).scalars().all()
        assert len(rows) == 1
        assert rows[0].task == "unit_test_task"
        assert rows[0].task_id == "task-123"
        assert "boom" in rows[0].error
