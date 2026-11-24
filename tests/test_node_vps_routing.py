"""Tests for Node Token Provisioning, VPS Self-Registration, Heartbeat,
Smart Deployment Router (Dedicated VPS + Shared Pool quotas), and AI Credit Metering.
"""

from __future__ import annotations

import hashlib
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from blockhost_backend.api.deployments import resolve_deployment_target
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import (
    AppDeployment,
    DatabaseInstance,
    Node,
    NodeState,
    NodeType,
    PlanTier,
    User,
)
from blockhost_backend.main import app

client = TestClient(app)


# ---------------------------------------------------------------------------
# Fixtures and Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_db():
    session = MagicMock()

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    yield session
    app.dependency_overrides.clear()


def _make_user(
    plan: str = "SANDBOX",
    plan_tier: PlanTier = PlanTier.SANDBOX,
    ai_credits: int = 100,
) -> User:
    u = MagicMock(spec=User)
    u.id = uuid.uuid4()
    u.email = "test@blockhost.dev"
    u.plan_tier = plan_tier
    u.plan = plan
    u.ai_credits_balance = ai_credits
    u.blockcoin_balance = ai_credits
    u.is_admin = False
    return u


def _make_node(
    node_id: str | None = None,
    node_type: NodeType = NodeType.SHARED_POOL,
    owner_user_id: uuid.UUID | None = None,
    status: NodeState = NodeState.online,
    total_ram_mb: int = 8192,
    allocated_ram_mb: int = 1024,
    cpu_cores: int = 4,
    public_ipv4: str = "198.51.100.1",
    api_key_hash: str | None = None,
) -> Node:
    n = MagicMock(spec=Node)
    n.id = node_id or str(uuid.uuid4())
    n.name = f"node-{n.id[:8]}"
    n.node_type = node_type
    n.owner_user_id = owner_user_id
    n.status = status
    n.total_ram_mb = total_ram_mb
    n.allocated_ram_mb = allocated_ram_mb
    n.cpu_cores = cpu_cores
    n.public_ipv4 = public_ipv4
    n.ssh_port = 22
    n.agent_api_key_hash = api_key_hash
    n.registration_token_hash = None
    n.heartbeat_failures = 0
    return n


# ---------------------------------------------------------------------------
# 1. Token-Based Node Provisioning & Self-Registration
# ---------------------------------------------------------------------------

def test_provision_token_shared_pool(mock_db):
    with patch("blockhost_backend.api.nodes._verify_admin_or_internal", return_value=None):
        mock_db.execute.return_value.scalars.return_value.first.return_value = None

        resp = client.post(
            "/api/v1/nodes/provision-token",
            json={"node_name": "shared-node-1", "node_type": "SHARED_POOL"},
            headers={"Authorization": "Bearer internal_token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["token"].startswith("bh_node_")
        assert data["node_type"] == "SHARED_POOL"
        assert data["status"] == "offline"

        # Verify token hash was generated and added to db
        mock_db.add.assert_called_once()
        added_node = mock_db.add.call_args[0][0]
        expected_hash = hashlib.sha256(data["token"].encode("utf-8")).hexdigest()
        assert added_node.registration_token_hash == expected_hash
        assert added_node.node_type == NodeType.SHARED_POOL


def test_provision_token_dedicated_vps_requires_owner(mock_db):
    with patch("blockhost_backend.api.nodes._verify_admin_or_internal", return_value=None):
        resp = client.post(
            "/api/v1/nodes/provision-token",
            json={"node_name": "vps-node", "node_type": "DEDICATED_VPS"},
            headers={"Authorization": "Bearer internal_token"},
        )
        assert resp.status_code == 400
        assert "owner_user_id is required" in resp.json()["detail"]


def test_provision_token_dedicated_vps_with_owner(mock_db):
    owner_id = uuid.uuid4()
    owner_user = _make_user()
    owner_user.id = owner_id
    mock_db.get.return_value = owner_user
    mock_db.execute.return_value.scalars.return_value.first.return_value = None

    with patch("blockhost_backend.api.nodes._verify_admin_or_internal", return_value=None):
        resp = client.post(
            "/api/v1/nodes/provision-token",
            json={"node_name": "vps-node", "node_type": "DEDICATED_VPS", "owner_user_id": str(owner_id)},
            headers={"Authorization": "Bearer internal_token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["node_type"] == "DEDICATED_VPS"
        assert data["owner_user_id"] == str(owner_id)


def test_register_node_valid_token(mock_db):
    raw_token = "bh_node_abcd1234ef567890"
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    node = _make_node(status=NodeState.offline)
    node.registration_token_hash = token_hash

    mock_db.execute.return_value.scalars.return_value.first.return_value = node

    resp = client.post(
        "/api/v1/nodes/register",
        json={
            "registration_token": raw_token,
            "total_ram_mb": 8192,
            "cpu_cores": 4,
            "public_ipv4": "203.0.113.10",
            "ssh_port": 2222,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "online"
    assert "agent_api_key" in data
    assert data["agent_api_key"].startswith("bh_agent_")

    # Verify node state updated
    assert node.status == NodeState.online
    assert node.total_ram_mb == 8192
    assert node.cpu_cores == 4
    assert node.public_ipv4 == "203.0.113.10"
    assert node.ssh_port == 2222
    assert node.registration_token_hash is None  # Token consumed


def test_register_node_invalid_token(mock_db):
    mock_db.execute.return_value.scalars.return_value.first.return_value = None

    resp = client.post(
        "/api/v1/nodes/register",
        json={"registration_token": "bh_node_invalid", "total_ram_mb": 4096},
    )
    assert resp.status_code == 401
    assert "Invalid or expired registration token" in resp.json()["detail"]


def test_node_heartbeat_authenticated(mock_db):
    raw_api_key = "bh_agent_supersecretkey123"
    api_key_hash = hashlib.sha256(raw_api_key.encode("utf-8")).hexdigest()
    node_uuid = uuid.uuid4()

    node = _make_node(node_id=str(node_uuid), api_key_hash=api_key_hash)
    mock_db.get.return_value = node

    with patch("blockhost_backend.api.nodes.verify_node_agent_token", return_value=True):
        resp = client.post(
            f"/api/v1/nodes/{str(node_uuid)}/heartbeat",
            json={
                "ram_used_mb": 3000,
                "total_ram_mb": 8192,
                "cpu_usage_percent": 15.5,
            },
            headers={"X-Agent-Key": raw_api_key},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert node.status == NodeState.online
        assert node.total_ram_mb == 8192


def test_node_heartbeat_invalid_key(mock_db):
    raw_api_key = "bh_agent_supersecretkey123"
    api_key_hash = hashlib.sha256(raw_api_key.encode("utf-8")).hexdigest()
    node_uuid = uuid.uuid4()

    node = _make_node(node_id=str(node_uuid), api_key_hash=api_key_hash)
    mock_db.get.return_value = node

    with patch("blockhost_backend.api.nodes.verify_node_agent_token", return_value=False):
        resp = client.post(
            f"/api/v1/nodes/{str(node_uuid)}/heartbeat",
            json={"ram_used_mb": 2000},
            headers={"X-Agent-Key": "wrong_key"},
        )
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# 2. Smart Deployment Router (resolve_deployment_target)
# ---------------------------------------------------------------------------

def test_router_dedicated_vps_success():
    user = _make_user(plan="PRO", plan_tier=PlanTier.PRO_VPS)
    vps = _make_node(
        node_type=NodeType.DEDICATED_VPS,
        owner_user_id=user.id,
        status=NodeState.online,
        total_ram_mb=8192,
        allocated_ram_mb=4096,
    )

    mock_db = MagicMock()
    # Step A query finds user's dedicated VPS
    mock_db.execute.return_value.scalars.return_value.first.return_value = vps

    # Request 2048 MB: 4096 + 2048 = 6144 <= 8192 - 512 (7680)
    target_node = resolve_deployment_target(user, 2048, mock_db)
    assert target_node.id == vps.id
    assert getattr(target_node, "_auto_sleep", False) is False


def test_router_dedicated_vps_insufficient_ram_reserves_512mb():
    user = _make_user(plan="PRO", plan_tier=PlanTier.PRO_VPS)
    vps = _make_node(
        node_type=NodeType.DEDICATED_VPS,
        owner_user_id=user.id,
        status=NodeState.online,
        total_ram_mb=8192,
        allocated_ram_mb=7500,
    )

    mock_db = MagicMock()
    mock_db.execute.return_value.scalars.return_value.first.return_value = vps

    # Requesting 500 MB: 7500 + 500 = 8000 > 8192 - 512 (7680)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 500, mock_db)
    assert exc_info.value.status_code == 400
    assert "reserved for OS" in exc_info.value.detail


def test_router_sandbox_limits():
    user = _make_user(plan="SANDBOX", plan_tier=PlanTier.SANDBOX)
    mock_db = MagicMock()
    # No dedicated VPS
    mock_db.execute.return_value.scalars.return_value.first.return_value = None

    from fastapi import HTTPException

    # 1. Database creation blocked on Sandbox
    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 256, mock_db, is_database=True)
    assert exc_info.value.status_code == 403
    assert "Managed databases require a Hobby or Dedicated plan" in exc_info.value.detail

    # 2. RAM cap > 256 MB blocked
    mock_db.execute.return_value.scalar.return_value = 0
    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 512, mock_db)
    assert exc_info.value.status_code == 400
    assert "maximum 256MB RAM" in exc_info.value.detail

    # 3. Max 1 app limit
    mock_db.execute.return_value.scalar.return_value = 1  # 1 existing app
    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 256, mock_db)
    assert exc_info.value.status_code in (402, 403)
    assert "Sandbox plan limit reached" in exc_info.value.detail

    # 4. Valid Sandbox deployment sets auto_sleep=True
    mock_db.execute.return_value.scalar.return_value = 0
    shared_node = _make_node(node_type=NodeType.SHARED_POOL)
    mock_db.execute.return_value.scalars.return_value.all.return_value = [shared_node]

    target_node = resolve_deployment_target(user, 256, mock_db)
    assert target_node.id == shared_node.id
    assert getattr(target_node, "_auto_sleep", False) is True


def test_router_hobby_limits():
    user = _make_user(plan="HOBBY", plan_tier=PlanTier.HOBBY)
    mock_db = MagicMock()
    # No dedicated VPS
    mock_db.execute.return_value.scalars.return_value.first.return_value = None

    from fastapi import HTTPException

    # 1. App count cap: max 3 apps
    mock_db.execute.return_value.scalar.return_value = 3
    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 256, mock_db)
    assert exc_info.value.status_code in (402, 403)
    assert "Hobby plan limit reached" in exc_info.value.detail

    # 2. Database count cap: max 1 Postgres DB
    mock_db.execute.return_value.scalar.return_value = 1
    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 256, mock_db, is_database=True)
    assert exc_info.value.status_code in (402, 403)
    assert "Hobby plan allows maximum 1 Managed Postgres DB" in exc_info.value.detail

    # 3. RAM pool limit: total sum + requested <= 1536 MB
    # First call app_count=1, second call user_apps_ram=1400
    mock_db.execute.return_value.scalar.side_effect = [1, 1400]
    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 256, mock_db)
    assert exc_info.value.status_code in (400, 402, 403)
    assert "exceeds 1536MB total pool limit" in exc_info.value.detail

    # 4. Success on Hobby routes to least-loaded shared node with auto_sleep=False
    mock_db.execute.return_value.scalar.side_effect = [1, 512]
    node1 = _make_node(node_id="n1", allocated_ram_mb=3000, total_ram_mb=8192)
    node2 = _make_node(node_id="n2", allocated_ram_mb=1000, total_ram_mb=8192)
    mock_db.execute.return_value.scalars.return_value.all.return_value = [node1, node2]

    target_node = resolve_deployment_target(user, 256, mock_db)
    assert target_node.id == node2.id  # least loaded
    assert getattr(target_node, "_auto_sleep", False) is False


def test_deployment_requires_online_shared_worker():
    from fastapi import HTTPException

    user = _make_user(plan="PRO", plan_tier=PlanTier.HOBBY)
    mock_db = MagicMock()
    mock_db.execute.return_value.scalars.return_value.first.return_value = None
    mock_db.execute.return_value.scalars.return_value.all.return_value = []

    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 256, mock_db)

    assert exc_info.value.status_code == 503
    assert "No online shared worker is configured" in exc_info.value.detail


def test_deployment_does_not_overcommit_full_shared_worker():
    from fastapi import HTTPException

    user = _make_user(plan="PRO", plan_tier=PlanTier.HOBBY)
    mock_db = MagicMock()
    mock_db.execute.return_value.scalars.return_value.first.return_value = None
    full_node = _make_node(total_ram_mb=8192, allocated_ram_mb=7800)
    mock_db.execute.return_value.scalars.return_value.all.return_value = [full_node]

    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 256, mock_db)

    assert exc_info.value.status_code == 503
    assert "safe RAM limit" in exc_info.value.detail


# ---------------------------------------------------------------------------
# 3. AI Credit Metering & Pre-Flight Checks
# ---------------------------------------------------------------------------

def test_api_credits_meter_prompt_byok(mock_db):
    user = _make_user(ai_credits=0)
    from blockhost_backend.api.auth import get_current_user
    app.dependency_overrides[get_current_user] = lambda: user

    resp = client.post(
        "/api/credits/meter-prompt",
        json={"model": "anthropic/claude-3.5-sonnet", "is_byok": True},
        headers={"Authorization": "Bearer token"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "byok"
    assert data["charged_credits"] == 0


def test_api_credits_meter_prompt_managed_fast_model(mock_db):
    user = _make_user(ai_credits=50)
    from blockhost_backend.api.auth import get_current_user
    app.dependency_overrides[get_current_user] = lambda: user

    resp = client.post(
        "/api/credits/meter-prompt",
        json={"model": "google/gemini-2.5-flash", "is_byok": False},
        headers={"Authorization": "Bearer token"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "managed"
    assert data["charged_credits"] == 0
    assert data["estimated_credits"] == 1
    assert data["balance"] == 50


def test_api_credits_meter_prompt_managed_heavy_model(mock_db):
    user = _make_user(ai_credits=50)
    from blockhost_backend.api.auth import get_current_user
    app.dependency_overrides[get_current_user] = lambda: user

    resp = client.post(
        "/api/credits/meter-prompt",
        json={"model": "anthropic/claude-3.5-sonnet", "is_byok": False},
        headers={"Authorization": "Bearer token"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "managed"
    assert data["charged_credits"] == 0
    assert data["estimated_credits"] == 5
    assert data["balance"] == 50


def test_api_credits_meter_prompt_exhausted_returns_402(mock_db):
    user = _make_user(ai_credits=0)
    from blockhost_backend.api.auth import get_current_user
    app.dependency_overrides[get_current_user] = lambda: user

    resp = client.post(
        "/api/credits/meter-prompt",
        json={"model": "deepseek/deepseek-chat", "is_byok": False},
        headers={"Authorization": "Bearer token"},
    )
    assert resp.status_code == 402
    data = resp.json()["detail"]
    assert data["error"] == "insufficient_ai_credits"
    assert "600 credits" in data["message"]
    assert data["topup_pack"] == "$6 (600 credits)"
