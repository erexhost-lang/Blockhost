import uuid
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from blockhost_backend.main import app
from blockhost_backend.database.schema import AppDeployment, CustomDomain, DeploymentState, DomainStatus, Node, User

client = TestClient(app)

@pytest.fixture
def mock_db(monkeypatch):
    from sqlalchemy.orm import Session
    mock_session = MagicMock(spec=Session)
    
    # Mock get_db dependency
    def override_get_db():
        yield mock_session
        
    from blockhost_backend.database.db import get_db
    app.dependency_overrides[get_db] = override_get_db
    
    yield mock_session
    app.dependency_overrides.clear()


def test_wake_proxy_not_found(mock_db):
    mock_db.execute.return_value.scalar_one_or_none.return_value = None
    response = client.get("/api/public/wake-proxy/unknown.com")
    assert response.status_code == 404
    assert "Domain not found" in response.text


def test_wake_proxy_triggers_wake(mock_db):
    dep_id = uuid.uuid4()
    
    mock_custom_domain = CustomDomain(
        id=uuid.uuid4(),
        deployment_id=dep_id,
        domain="app.example.com",
        status=DomainStatus.active
    )
    
    mock_deployment = AppDeployment(
        id=dep_id,
        state=DeploymentState.suspended,
        owner_id=uuid.uuid4(),
        name="test",
        docker_image="nginx",
        internal_port=80,
        volume_path="/tmp"
    )
    
    mock_db.execute.return_value.scalar_one_or_none.return_value = mock_custom_domain
    mock_db.get.return_value = mock_deployment
    
    with patch("blockhost_backend.api.wake_proxy.dispatch_task") as mock_prov:
        response = client.get("/api/public/wake-proxy/app.example.com")
        assert response.status_code == 503
        assert "Waking Up" in response.text
        # Assert background task was queued
        assert mock_prov.called
