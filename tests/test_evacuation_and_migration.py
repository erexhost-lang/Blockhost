"""Tests for Hetzner Storage Box Evacuation Engine, Non-Renewal Billing Lifecycle,
and Zero-Headache Live Node Migrator.
"""

from __future__ import annotations

import hashlib
import json
import tarfile
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from blockhost_agent.evacuator import (
    create_node_archive,
    restore_node_archive,
    compute_sha256,
)
from blockhost_backend.api.internal import verify_internal_token
from blockhost_backend.database.db import get_db
from blockhost_backend.database.schema import (
    AppDeployment,
    BillingSubscription,
    BillingSubscriptionStatus,
    DatabaseInstance,
    DatabaseState,
    DeploymentState,
    Node,
    NodeState,
    NodeType,
    PlanTier,
    User,
    UserArchive,
    utcnow,
)
from blockhost_backend.main import app
from blockhost_backend.orchestrator.billing_lifecycle import BillingLifecycleOrchestrator
from blockhost_backend.services.node_migrator import migrate_user_between_nodes

client = TestClient(app)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_db():
    session = MagicMock(spec=Session)

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    yield session
    app.dependency_overrides.clear()


def _make_user(user_id: uuid.UUID | None = None) -> User:
    u = MagicMock(spec=User)
    u.id = user_id or uuid.uuid4()
    u.email = f"user_{str(u.id)[:8]}@test.com"
    u.plan_tier = PlanTier.PRO_VPS
    u.plan = "PRO_VPS"
    u.is_admin = False
    return u


def _make_node(node_id: uuid.UUID | None = None, node_type: NodeType = NodeType.DEDICATED_VPS, owner_id: uuid.UUID | None = None) -> Node:
    n = MagicMock(spec=Node)
    n.id = node_id or uuid.uuid4()
    n.name = f"node-{str(n.id)[:8]}"
    n.node_type = node_type
    n.owner_user_id = owner_id
    n.status = NodeState.online
    n.total_ram_mb = 8192
    n.allocated_ram_mb = 2048
    n.public_ipv4 = "198.51.100.50"
    n.ip_address = "198.51.100.50"
    n.agent_port = 9000
    n.servers = []
    return n


def _make_app(app_id: uuid.UUID | None = None, owner_id: uuid.UUID | None = None, node: Node | None = None) -> AppDeployment:
    a = MagicMock(spec=AppDeployment)
    a.id = app_id or uuid.uuid4()
    a.owner_id = owner_id or uuid.uuid4()
    a.node_id = node.id if node else uuid.uuid4()
    a.node = node
    a.project_id = uuid.uuid4()
    a.state = DeploymentState.running
    a.docker_image = "myapp:v1"
    a.internal_port = 3000
    a.host_port = 10050
    a.ram_limit_mb = 512
    a.custom_domain = "app.testdomain.com"
    a.env_vars = {"ENV": "production"}
    return a


# ---------------------------------------------------------------------------
# 1. Agent Evacuator Tests
# ---------------------------------------------------------------------------

def test_evacuator_create_archive_and_restore(tmp_path):
    user_id = f"test_user_{uuid.uuid4().hex[:8]}"
    app_id = f"app_{uuid.uuid4().hex[:8]}"
    db_name = "test_postgres_db"

    # Setup fake volume directory
    fake_vols_dir = tmp_path / "volumes"
    app_vol_dir = fake_vols_dir / app_id
    app_vol_dir.mkdir(parents=True)
    (app_vol_dir / "data.txt").write_text("important user persistent volume data")
    (app_vol_dir / "blockhost.toml").write_text('name = "my-app"\nframework = "nextjs"\n')

    # Mock Hetzner upload/download
    with (
        patch("blockhost_agent.evacuator.upload_to_hetzner", return_value=True),
        patch("blockhost_agent.evacuator.download_from_hetzner", return_value=True),
    ):
        # 1. Create Archive
        archive_res = create_node_archive(
            user_id=user_id,
            app_ids=[app_id],
            include_dbs=True,
            db_configs=[{"name": db_name, "engine": "postgres", "user": "postgres"}],
            custom_volumes_dir=fake_vols_dir,
        )

        assert archive_res["status"] == "success"
        assert archive_res["user_id"] == user_id
        assert archive_res["archive_name"].endswith(".tar.zst")
        assert len(archive_res["checksum_sha256"]) == 64
        assert archive_res["size_bytes"] > 0
        assert db_name in archive_res["dbs_dumped"]
        assert app_id in archive_res["volumes_archived"]
        assert Path(archive_res["archive_path"]).exists()

        # 2. Restore Archive into a new target volume directory
        target_vols_dir = tmp_path / "restored_volumes"
        restore_res = restore_node_archive(
            user_id=user_id,
            archive_url=archive_res["archive_path"],
            custom_volumes_dir=target_vols_dir,
        )

        assert restore_res["status"] == "success"
        assert db_name in restore_res["dbs_restored"]
        assert app_id in restore_res["volumes_restored"]

        # Verify volume contents restored
        restored_file = target_vols_dir / app_id / "data.txt"
        assert restored_file.exists()
        assert restored_file.read_text() == "important user persistent volume data"


# ---------------------------------------------------------------------------
# 2. Automated Non-Renewal State Machine Tests
# ---------------------------------------------------------------------------

def test_billing_lifecycle_grace_day_0_suspends_and_locks_ssh(mock_db):
    user = _make_user()
    node = _make_node(owner_id=user.id)
    app = _make_app(owner_id=user.id, node=node)

    now = datetime(2026, 10, 18, 12, 0, tzinfo=timezone.utc)
    expired_at = now - timedelta(hours=2)  # Expired 2 hours ago (Grace Day 0)

    sub = MagicMock(spec=BillingSubscription)
    sub.id = uuid.uuid4()
    sub.user_id = user.id
    sub.expires_at = expired_at
    sub.status = BillingSubscriptionStatus.active

    mock_db.execute.return_value.scalars.return_value.all.side_effect = [
        [sub],   # process_subscription_grace_periods query
        [app],   # user's apps
        [],      # databases
    ]
    mock_db.get.return_value = user
    mock_db.execute.return_value.scalars.return_value.first.return_value = node

    ingress_mock = MagicMock()
    ingress_mock.register_paused_route = AsyncMock(return_value=True)

    orchestrator = BillingLifecycleOrchestrator(ingress_service=ingress_mock)

    with patch("blockhost_backend.orchestrator.billing_lifecycle.agent_post") as mock_agent_post:
        result = orchestrator.process_subscription_grace_periods(mock_db, now=now)

        assert result["suspended"] == 1
        assert result["evacuated"] == 0
        assert sub.status == BillingSubscriptionStatus.suspended
        assert app.state == DeploymentState.stopped

        # Verify agent docker stop was called
        calls = [c[0][1] for c in mock_agent_post.call_args_list]
        assert any(f"/agent/deployments/{app.id}/stop" in call for call in calls)
        assert any("lock-ssh" in call for call in calls)


def test_billing_lifecycle_grace_day_plus_3_evacuates_and_reclaims_node(mock_db):
    user = _make_user()
    node = _make_node(owner_id=user.id)
    app = _make_app(owner_id=user.id, node=node)

    now = datetime(2026, 10, 18, 12, 0, tzinfo=timezone.utc)
    expired_at = now - timedelta(hours=75)  # 75 hours unpaid (> 72 hours, Grace Day +3)

    sub = MagicMock(spec=BillingSubscription)
    sub.id = uuid.uuid4()
    sub.user_id = user.id
    sub.expires_at = expired_at
    sub.status = BillingSubscriptionStatus.suspended

    mock_db.execute.return_value.scalars.return_value.all.side_effect = [
        [sub],   # process_subscription_grace_periods query
        [app],   # apps
    ]
    mock_db.get.return_value = user
    mock_db.execute.return_value.scalars.return_value.first.return_value = node

    orchestrator = BillingLifecycleOrchestrator()

    with (
        patch("blockhost_backend.orchestrator.billing_lifecycle.agent_post") as mock_agent_post,
        patch("blockhost_agent.evacuator.create_node_archive") as mock_evac,
    ):
        mock_evac.return_value = {
            "status": "success",
            "archive_name": f"{user.id}_latest.tar.zst",
            "remote_path": f"/archives/{user.id}/latest.tar.zst",
            "checksum_sha256": "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
            "size_bytes": 1048576,
        }

        result = orchestrator.process_subscription_grace_periods(mock_db, now=now)

        assert result["evacuated"] == 1
        assert sub.status == BillingSubscriptionStatus.cancelled
        assert node.status == NodeState.reclaimable
        assert node.owner_user_id is None

        # Verify UserArchive row created in db
        mock_db.add.assert_called_once()
        added_archive = mock_db.add.call_args[0][0]
        assert isinstance(added_archive, UserArchive)
        assert added_archive.user_id == user.id
        assert added_archive.size_bytes == 1048576


def test_billing_reactivate_resurrection_flow(mock_db):
    user = _make_user()
    from blockhost_backend.api.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: user

    target_node = _make_node(node_type=NodeType.DEDICATED_VPS)
    user_app = _make_app(owner_id=user.id)

    mock_db.get.return_value = user
    mock_db.execute.return_value.scalars.return_value.first.side_effect = [
        None,  # subscription lookup
        None,  # archive lookup
    ]
    mock_db.execute.return_value.scalars.return_value.all.return_value = [user_app]

    with (
        patch("blockhost_backend.orchestrator.billing_lifecycle.resolve_deployment_target", return_value=target_node),
        patch("blockhost_backend.orchestrator.billing_lifecycle.agent_post") as mock_agent_post,
        patch("blockhost_agent.evacuator.restore_node_archive", return_value={"status": "success"}),
    ):
        mock_agent_post.return_value.status_code = 200
        mock_agent_post.return_value.json.return_value = {"status": "success"}

        resp = client.post(
            "/api/v1/billing/reactivate",
            json={"plan_tier": "PRO_VPS"},
            headers={"Authorization": "Bearer token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "reactivated"
        assert data["node_id"] == str(target_node.id)
        assert data["apps_restored"] == 1


# ---------------------------------------------------------------------------
# 3. Zero-Headache Live Node Migrator Tests
# ---------------------------------------------------------------------------

def test_node_migrator_full_workflow(mock_db):
    user = _make_user()
    source_node = _make_node(node_id=uuid.uuid4(), owner_id=user.id)
    target_node = _make_node(node_id=uuid.uuid4(), owner_id=None)

    app_instance = _make_app(owner_id=user.id, node=source_node)
    db_instance = MagicMock(spec=DatabaseInstance)
    db_instance.id = uuid.uuid4()
    db_instance.node_id = source_node.id
    db_instance.state = DatabaseState.running

    mock_db.get.side_effect = lambda model, obj_id: source_node if obj_id == source_node.id else target_node
    mock_db.execute.return_value.scalars.return_value.all.side_effect = [
        [app_instance],  # apps
        [db_instance],   # databases
    ]

    ingress_mock = MagicMock()
    ingress_mock.register_route = AsyncMock(return_value=True)

    with (
        patch("blockhost_backend.services.node_migrator.agent_post") as mock_agent_post,
        patch("blockhost_backend.services.node_migrator.check_target_app_health", return_value=True),
        patch("blockhost_agent.evacuator.create_node_archive") as mock_create_archive,
        patch("blockhost_agent.evacuator.restore_node_archive") as mock_restore_archive,
    ):
        mock_agent_post.return_value.status_code = 200
        mock_agent_post.return_value.json.return_value = {"status": "success"}
        mock_create_archive.return_value = {"status": "success", "remote_path": "/archives/user/latest.tar.zst"}
        mock_restore_archive.return_value = {"status": "success"}

        result = migrate_user_between_nodes(
            user_id=user.id,
            source_node_id=source_node.id,
            target_node_id=target_node.id,
            db=mock_db,
            ingress_service=ingress_mock,
            verify_health=True,
        )

        assert result["status"] == "completed"
        assert result["apps_migrated"] == 1
        assert result["dbs_migrated"] == 1
        assert result["health_verified"] is True

        # Verify app and DB were reassigned to target node
        assert app_instance.node_id == target_node.id
        assert db_instance.node_id == target_node.id

        # Verify Caddy routing was switched
        ingress_mock.register_route.assert_called()


def test_api_migrate_user_endpoint(mock_db):
    user_id = uuid.uuid4()
    src_node_id = uuid.uuid4()
    tgt_node_id = uuid.uuid4()

    with (
        patch("blockhost_backend.api.nodes._verify_admin_or_internal", return_value=None),
        patch("blockhost_backend.services.node_migrator.migrate_user_between_nodes") as mock_migrate,
    ):
        mock_migrate.return_value = {
            "status": "completed",
            "user_id": str(user_id),
            "source_node_id": str(src_node_id),
            "target_node_id": str(tgt_node_id),
            "apps_migrated": 2,
        }

        resp = client.post(
            "/api/v1/nodes/migrate-user",
            json={
                "user_id": str(user_id),
                "source_node_id": str(src_node_id),
                "target_node_id": str(tgt_node_id),
            },
            headers={"Authorization": "Bearer internal_token"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "completed"
        assert data["apps_migrated"] == 2


# ---------------------------------------------------------------------------
# 4. Security Hardening Tests
# ---------------------------------------------------------------------------

def test_harden_ssh_lock_and_unlock():
    from blockhost_agent.agent import app as agent_app, verify_token
    agent_app.dependency_overrides[verify_token] = lambda: "valid_token"
    agent_client = TestClient(agent_app)

    with patch("subprocess.run") as mock_subproc:
        mock_subproc.return_value = MagicMock(returncode=0, stdout="ok")

        # 1. Lock SSH
        resp = agent_client.post("/agent/users/testuser123/lock-ssh")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["locked"] is True

        # Verify exact hardening commands executed
        calls = [c[0][0] for c in mock_subproc.call_args_list]
        assert ["usermod", "-L", "-e", "1", "testuser123"] in calls
        assert ["usermod", "-s", "/usr/sbin/nologin", "testuser123"] in calls
        assert ["pkill", "-KILL", "-u", "testuser123"] in calls

        mock_subproc.reset_mock()

        # 2. Unlock SSH
        resp2 = agent_client.post("/agent/users/testuser123/unlock-ssh")
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["status"] == "ok"
        assert data2["unlocked"] is True

        calls2 = [c[0][0] for c in mock_subproc.call_args_list]
        assert ["usermod", "-U", "-e", "", "-s", "/bin/bash", "testuser123"] in calls2

        # 3. Invalid username rejected
        resp_bad = agent_client.post("/agent/users/bad;user$/lock-ssh")
        assert resp_bad.status_code == 400


def test_encrypted_archive_creation_and_restoration(tmp_path):
    user_id = f"test_enc_{uuid.uuid4().hex[:8]}"
    app_id = f"app_enc_{uuid.uuid4().hex[:8]}"
    enc_key = "super_secret_per_archive_key_123"

    fake_vols_dir = tmp_path / "volumes"
    app_vol = fake_vols_dir / app_id
    app_vol.mkdir(parents=True)
    (app_vol / "secret.env").write_text("DATABASE_URL=postgres://secret")

    with (
        patch("blockhost_agent.evacuator.upload_to_hetzner", return_value=True),
        patch("blockhost_agent.evacuator.download_from_hetzner", return_value=True),
    ):
        # 1. Create encrypted archive
        archive_res = create_node_archive(
            user_id=user_id,
            app_ids=[app_id],
            include_dbs=False,
            custom_volumes_dir=fake_vols_dir,
            encryption_key=enc_key,
        )

        assert archive_res["status"] == "success"
        assert archive_res["encrypted"] is True
        assert archive_res["archive_name"].endswith(".tar.zst.enc")
        enc_file_path = Path(archive_res["archive_path"])
        assert enc_file_path.exists()

        # Intermediate unencrypted archive must NOT exist
        raw_path = enc_file_path.with_suffix("")
        assert not raw_path.exists()

        # 2. Restore with correct key
        target_vols = tmp_path / "restored_enc_volumes"
        restore_res = restore_node_archive(
            user_id=user_id,
            archive_url=str(enc_file_path),
            custom_volumes_dir=target_vols,
            encryption_key=enc_key,
        )
        assert restore_res["status"] == "success"
        restored_secret = target_vols / app_id / "secret.env"
        assert restored_secret.exists()
        assert restored_secret.read_text() == "DATABASE_URL=postgres://secret"

        # 3. Restore with missing key must fail
        with pytest.raises((Exception, ValueError)):
            restore_node_archive(
                user_id=user_id,
                archive_url=str(enc_file_path),
                custom_volumes_dir=tmp_path / "fail_vols",
                encryption_key=None,
            )


def test_prevent_reclaimable_node_reassignment(mock_db):
    user = _make_user()
    vps_node = _make_node(node_type=NodeType.DEDICATED_VPS, owner_id=user.id)
    vps_node.status = NodeState.reclaimable

    mock_db.execute.return_value.scalars.return_value.first.return_value = vps_node

    from blockhost_backend.api.deployments import resolve_deployment_target
    from fastapi import HTTPException

    # Dedicated VPS in reclaimable state must NOT be assigned to user
    with pytest.raises(HTTPException) as exc_info:
        resolve_deployment_target(user, 512, mock_db)
    assert exc_info.value.status_code == 400
    assert "reclaimable state" in exc_info.value.detail
