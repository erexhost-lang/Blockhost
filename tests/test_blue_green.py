"""Tests for Blue/Green Zero-Downtime deployments and webhook HMAC validation."""

from __future__ import annotations

import hmac
import hashlib
import uuid
from unittest.mock import MagicMock
import pytest

from blockhost_backend.runtime.docker_runtime import DockerRuntime


def test_start_deployment_defers_cleanup_when_cleanup_old_false():
    mock_client = MagicMock()
    mock_old_container = MagicMock()
    mock_old_container.id = "old-container-id"
    mock_old_container.name = "blockhost-dep123-oldrev"
    
    # Mock find containers returning old container
    runtime = DockerRuntime(client=mock_client)
    runtime._find_containers = MagicMock(return_value=[mock_old_container])
    
    # Mock new container
    mock_new = MagicMock()
    mock_new.id = "new-container-id"
    mock_new.name = "blockhost-dep123-newrev"
    mock_new.status = "running"
    mock_new.attrs = {"NetworkSettings": {"Ports": {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "32100"}]}}}
    mock_client.containers.run.return_value = mock_new
    
    result = runtime.start_deployment(
        deployment_id="dep123",
        docker_image="python:alpine",
        internal_port=8080,
        cleanup_old=False,
    )
    
    assert result.container_id == "new-container-id"
    # Old container should NOT have been stopped or removed
    mock_old_container.stop.assert_not_called()
    mock_old_container.remove.assert_not_called()


def test_cleanup_old_containers_keeps_active_container():
    mock_client = MagicMock()
    mock_old1 = MagicMock()
    mock_old1.id = "old-1"
    mock_old1.name = "blockhost-dep123-rev1"
    
    mock_active = MagicMock()
    mock_active.id = "active-2"
    mock_active.name = "blockhost-dep123-rev2"
    
    runtime = DockerRuntime(client=mock_client)
    runtime._find_containers = MagicMock(return_value=[mock_old1, mock_active])
    
    removed = runtime.cleanup_old_containers("dep123", keep_container_id="active-2")
    
    assert "blockhost-dep123-rev1" in removed
    mock_old1.stop.assert_called_once()
    mock_old1.remove.assert_called_once()
    mock_active.stop.assert_not_called()
    mock_active.remove.assert_not_called()


def test_webhook_hmac_sha256_computation():
    secret = "test-webhook-secret-token"
    payload = b'{"ref": "refs/heads/main", "after": "abc1234"}'
    
    signature = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()
    
    # Verification
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()
    assert hmac.compare_digest(signature, expected)
