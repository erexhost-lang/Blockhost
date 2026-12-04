"""Tests for merged Contabo Cloud VPS client, SSH bootstrapper, and billing reinstall lifecycle."""

import hashlib
import base64
import io
import tarfile
import uuid
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from blockhost_backend.database.schema import (
    Base,
    BillingSubscription,
    BillingSubscriptionStatus,
    Node,
    NodeState,
    NodeType,
    PlanTier,
    User,
    utcnow,
)
from blockhost_backend.services.contabo_client import (
    ContaboError,
    ContaboInstance,
    ContaboProvider,
    _normalize,
)
from blockhost_backend.services.vps_bootstrapper import (
    PLAN_TO_CONTABO_PRODUCT,
    pack_agent_payload,
    provision_and_bootstrap_vps,
    render_vps_bootstrap_command,
    ssh_bootstrap_node,
    validate_ssh_public_key,
)


@pytest.fixture
def mock_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_contabo_normalize():
    raw_dict = {
        "data": [
            {
                "instanceId": 12345,
                "status": "ok",
                "ipConfig": {
                    "v4": {"ip": "198.51.100.10"},
                    "v6": {"ip": "2001:db8::1"},
                },
                "region": "EU",
                "productId": "V45",
            }
        ]
    }
    inst = _normalize(raw_dict)
    assert inst.id == "12345"
    assert inst.status == "ok"
    assert inst.ipv4 == "198.51.100.10"
    assert inst.ipv6 == "2001:db8::1"
    assert inst.region == "EU"
    assert inst.product_id == "V45"


def test_contabo_provider_token_and_crud():
    mock_settings = MagicMock()
    mock_settings.contabo_client_id = "test-client-id"
    mock_settings.contabo_client_secret = "test-client-secret"
    mock_settings.contabo_api_user = "test-user"
    mock_settings.contabo_api_password = "test-password"

    provider = ContaboProvider(settings=mock_settings)

    # 1. Test Auth Token retrieval and caching
    with patch("httpx.post") as mock_post:
        mock_auth_resp = MagicMock()
        mock_auth_resp.status_code = 200
        mock_auth_resp.json.return_value = {
            "access_token": "mock-contabo-jwt-token",
            "expires_in": 3600,
        }
        mock_post.return_value = mock_auth_resp

        token = provider._get_token()
        assert token == "mock-contabo-jwt-token"
        assert provider._token == "mock-contabo-jwt-token"

        # Calling again should use cache without hitting httpx.post
        mock_post.reset_mock()
        assert provider._get_token() == "mock-contabo-jwt-token"
        mock_post.assert_not_called()

    # 2. Test create_instance
    with patch.object(provider, "_request") as mock_req:
        mock_create_resp = MagicMock()
        mock_create_resp.json.return_value = {
            "data": [{"instanceId": 99901, "status": "provisioning"}]
        }
        mock_req.return_value = mock_create_resp

        instance_id = provider.create_instance(
            region="EU",
            product_id="V45",
            image_id="ubuntu-24.04",
            root_password="secret-root-pwd",
        )
        assert instance_id == "99901"
        mock_req.assert_called_once()
        args, kwargs = mock_req.call_args
        assert args == ("POST", "/compute/instances")
        assert kwargs["json"]["productId"] == "V45"
        assert kwargs["json"]["password"] == "secret-root-pwd"

    # 3. Test get_instance and get_instance_ip
    with patch.object(provider, "_request") as mock_req:
        mock_get_resp = MagicMock()
        mock_get_resp.json.return_value = {
            "data": [
                {
                    "instanceId": 99901,
                    "status": "running",
                    "ipConfig": {"v4": {"ip": "203.0.113.55"}},
                }
            ]
        }
        mock_req.return_value = mock_get_resp

        inst = provider.get_instance("99901")
        assert inst.id == "99901"
        assert inst.ipv4 == "203.0.113.55"

        ip = provider.get_instance_ip("99901")
        assert ip == "203.0.113.55"

    # 4. Test reinstall_instance
    with patch.object(provider, "_request") as mock_req:
        provider.reinstall_instance("99901", image_id="ubuntu-24.04")
        mock_req.assert_called_once_with(
            "PUT",
            "/compute/instances/99901",
            json={"imageId": "ubuntu-24.04"},
        )

    # 5. Test delete_instance
    with patch.object(provider, "_request") as mock_req:
        provider.delete_instance("99901")
        mock_req.assert_called_once_with("DELETE", "/compute/instances/99901")


def test_render_bootstrap_command_and_pack_agent():
    cmd = render_vps_bootstrap_command(
        token="bh_node_abcdef123456",
        control_plane_url="https://api.blockhost.io",
        script_path="/tmp/install_user_vps.sh",
    )
    assert cmd == "bash /tmp/install_user_vps.sh --token bh_node_abcdef123456 --control-plane-url https://api.blockhost.io"
    keyed_cmd = render_vps_bootstrap_command(
        token="bh_node_abcdef123456",
        control_plane_url="https://api.blockhost.io",
        ssh_public_key_path="/tmp/blockhost_customer_ssh.pub",
    )
    assert keyed_cmd.endswith("--customer-ssh-public-key-file /tmp/blockhost_customer_ssh.pub")

    # Test packing agent payload
    tar_bytes = pack_agent_payload()
    assert isinstance(tar_bytes, bytes)
    assert len(tar_bytes) > 0
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tar:
        names = tar.getnames()
        assert any("agent.py" in n for n in names)
        assert not any("__pycache__" in n for n in names)


def test_ssh_public_key_validation_checks_encoded_key_type():
    encoded = base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519" + b"\x02" * 32).decode("ascii")
    line = f"ssh-ed25519 {encoded} laptop"
    assert validate_ssh_public_key(line) == f"ssh-ed25519 {encoded} laptop"
    with pytest.raises(ValueError):
        validate_ssh_public_key("ssh-rsa " + encoded)


def test_ssh_bootstrap_node_with_mock_paramiko(tmp_path):
    mock_script = tmp_path / "install_user_vps.sh"
    mock_script.write_text("#!/bin/bash\necho BOOTSTRAP_OK\n", encoding="utf-8")

    with patch("paramiko.SSHClient") as mock_ssh_cls:
        mock_client = MagicMock()
        mock_ssh_cls.return_value = mock_client

        # Mock SFTP
        mock_sftp = MagicMock()
        mock_remote_file = MagicMock()
        mock_sftp.file.return_value.__enter__.return_value = mock_remote_file
        mock_client.open_sftp.return_value = mock_sftp

        # Mock Command Execution
        mock_channel = MagicMock()
        mock_channel.recv_exit_status.return_value = 0
        mock_stdout = MagicMock()
        mock_stdout.channel = mock_channel
        mock_stdout.read.return_value = b"Starting installation...\nBOOTSTRAP_OK\n"
        mock_stderr = MagicMock()
        mock_stderr.read.return_value = b""
        mock_client.exec_command.return_value = (MagicMock(), mock_stdout, mock_stderr)

        output = ssh_bootstrap_node(
            host="203.0.113.10",
            root_password="sample-root-password",
            token="bh_node_token_123",
            control_plane_url="https://api.blockhost.io",
            ssh_port=22,
            script_file_path=mock_script,
        )

        assert "BOOTSTRAP_OK" in output
        mock_client.connect.assert_called_once()
        assert mock_client.connect.call_args[1]["hostname"] == "203.0.113.10"
        assert mock_client.connect.call_args[1]["username"] == "root"


def test_provision_and_bootstrap_vps_workflow(mock_db: Session):
    user = User(
        id=uuid.uuid4(),
        email="vpsbuyer@example.com",
        nickname="vpsbuyer",
        referrer_code="vps1",
        auth_hash="fake",
    )
    mock_db.add(user)

    node = Node(
        id=uuid.uuid4(),
        name="user-vps-node-1",
        ip_address="0.0.0.0",
        agent_port=9000,
        ssh_port=22,
        node_type=NodeType.DEDICATED_VPS,
        owner_user_id=user.id,
        status=NodeState.offline,
    )
    mock_db.add(node)
    mock_db.commit()

    mock_provider = MagicMock(spec=ContaboProvider)
    mock_provider.create_instance.return_value = "contabo-vps-8812"
    mock_provider.get_instance.return_value = ContaboInstance(
        id="contabo-vps-8812",
        status="running",
        ipv4="198.51.100.99",
        ipv6="2001:db8::99",
        region="EU",
        product_id="V45",
    )

    with patch("blockhost_backend.services.vps_bootstrapper.ssh_bootstrap_node") as mock_ssh_boot:
        mock_ssh_boot.return_value = "Setup Complete! Service running."

        res = provision_and_bootstrap_vps(
            node_id=node.id,
            plan_tier="PRO_VPS",
            db=mock_db,
            provider=mock_provider,
            poll_interval=0.01,
            max_wait_seconds=1.0,
            control_plane_url="https://api.blockhost.io",
            customer_ssh_public_key=(
                "ssh-ed25519 "
                + base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519" + b"\x01" * 32).decode("ascii")
            ),
        )

        assert res["status"] == "bootstrapped"
        assert res["instance_id"] == "contabo-vps-8812"
        assert res["ipv4"] == "198.51.100.99"
        assert res["registration_token"].startswith("bh_node_")

        # Verify DB updates
        mock_db.refresh(node)
        assert node.provider == "contabo"
        assert node.provider_instance_id == "contabo-vps-8812"
        assert node.ip_address == "198.51.100.99"
        assert node.public_ipv4 == "198.51.100.99"
        assert node.registration_token_hash is not None
        assert node.ssh_public_key.startswith("ssh-ed25519 ")
        assert mock_ssh_boot.call_args.kwargs["customer_ssh_public_key"] == node.ssh_public_key

        # Verify token hash matches
        token_hash = hashlib.sha256(res["registration_token"].encode("utf-8")).hexdigest()
        assert node.registration_token_hash == token_hash

        # Verify Contabo product was V45 for PRO_VPS
        mock_provider.create_instance.assert_called_once()
        assert mock_provider.create_instance.call_args[1]["product_id"] == "V45"


def test_billing_lifecycle_reinstall_hook_on_grace_day_3(mock_db: Session):
    from blockhost_backend.orchestrator.billing_lifecycle import BillingLifecycleOrchestrator

    user = User(
        id=uuid.uuid4(),
        email="expireduser@example.com",
        nickname="expireduser",
        referrer_code="exp1",
        auth_hash="fake",
    )
    mock_db.add(user)

    node = Node(
        id=uuid.uuid4(),
        name="expired-vps-node",
        ip_address="198.51.100.77",
        agent_port=9000,
        node_type=NodeType.DEDICATED_VPS,
        owner_user_id=user.id,
        provider="contabo",
        provider_instance_id="contabo-inst-777",
        status=NodeState.online,
    )
    mock_db.add(node)

    sub = BillingSubscription(
        id=uuid.uuid4(),
        user_id=user.id,
        plan_tier=PlanTier.PRO_VPS,
        status=BillingSubscriptionStatus.active,
        starts_at=utcnow(),
        current_period_end=utcnow(),
    )
    mock_db.add(sub)
    mock_db.commit()

    orchestrator = BillingLifecycleOrchestrator()

    with patch("blockhost_backend.services.contabo_client.ContaboProvider.reinstall_instance") as mock_reinstall, \
         patch("blockhost_backend.orchestrator.billing_lifecycle.agent_post") as mock_agent_post:
        
        mock_agent_post.return_value.status_code = 200
        mock_agent_post.return_value.json.return_value = {
            "archive_name": f"{user.id}_archive.tar.zst.enc",
            "remote_path": f"/archives/{user.id}/latest.tar.zst.enc",
            "checksum_sha256": "fake_sha256",
            "size_bytes": 2048,
        }

        orchestrator.evacuate_and_reclaim_user(user, sub, mock_db)

        mock_reinstall.assert_called_once_with("contabo-inst-777")
        mock_db.refresh(node)
        assert node.status == NodeState.reclaimable
        assert node.owner_user_id is None
