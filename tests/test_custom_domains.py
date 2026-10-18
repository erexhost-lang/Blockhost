"""
Unit tests for Custom Domains schema, IngressService, and API validation logic.
"""

import uuid
import pytest
from unittest.mock import AsyncMock, patch

from blockhost_backend.database.schema import AppDeployment, CustomDomain, DeploymentState, DomainStatus
from blockhost_backend.services.ingress import IngressService
from blockhost_backend.api.domains import CreateDomainRequest


def test_domain_name_validation():
    """Verify domain name schema validation logic."""
    # Valid domains
    req1 = CreateDomainRequest(domain="app.example.com")
    assert req1.domain == "app.example.com"

    req2 = CreateDomainRequest(domain="  MY-APP.SUB.DOMAIN.ORG  ")
    assert req2.domain == "my-app.sub.domain.org"

    # Invalid domains
    with pytest.raises(ValueError):
        CreateDomainRequest(domain="invalid_domain")

    with pytest.raises(ValueError):
        CreateDomainRequest(domain="http://app.com")

    with pytest.raises(ValueError):
        CreateDomainRequest(domain="app..com")


def test_ingress_service_cname_verification():
    """Test DNS CNAME verification logic with local fallback."""
    service = IngressService()
    # Test local / test domain
    res = service.verify_dns("myapp.test")
    assert res is True


@pytest.mark.anyio
async def test_ingress_service_route_registration():
    """Test route registration API calls with Caddy mock."""
    service = IngressService(admin_url="http://mock-caddy:2019")
    
    with patch("httpx.AsyncClient.post") as mock_post:
        mock_resp = AsyncMock()
        mock_resp.status_code = 200
        mock_post.return_value = mock_resp

        success = await service.register_route("myapp.example.com", "10.0.0.5", 32768)
        assert success is True


@pytest.mark.anyio
async def test_ingress_service_route_unregistration():
    """Test route unregistration API calls with Caddy mock."""
    service = IngressService(admin_url="http://mock-caddy:2019")
    
    with patch("httpx.AsyncClient.delete") as mock_delete:
        mock_resp = AsyncMock()
        mock_resp.status_code = 204
        mock_delete.return_value = mock_resp

        success = await service.unregister_route("myapp.example.com")
        assert success is True


def test_reserved_and_phishing_domain_rejection():
    """Verify that reserved/brand phishing subdomains on platform domains are blocked."""
    with pytest.raises(ValueError, match="reserved"):
        CreateDomainRequest(domain="admin.blockhost.io")

    with pytest.raises(ValueError, match="reserved"):
        CreateDomainRequest(domain="paypal.blockhost.sryze.cc")

    with pytest.raises(ValueError, match="reserved"):
        CreateDomainRequest(domain="coinbase.blockhost.io")

    # Legitimate non-prohibited subdomain should pass
    req = CreateDomainRequest(domain="mycoolapp.blockhost.io")
    assert req.domain == "mycoolapp.blockhost.io"
