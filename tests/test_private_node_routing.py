import base64
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from blockhost_backend.api.nodes import _validate_wireguard_identity
from blockhost_backend.services.agent_client import agent_base_url
from blockhost_backend.services.ingress import node_ingress_address


def test_wireguard_identity_validation_requires_private_address_and_key():
    key = base64.b64encode(bytes(range(32))).decode("ascii")
    assert _validate_wireguard_identity("10.40.0.12", key) == ("10.40.0.12", key)
    with pytest.raises(HTTPException):
        _validate_wireguard_identity("8.8.8.8", key)
    with pytest.raises(HTTPException):
        _validate_wireguard_identity("10.40.0.12", "not-a-key")


def test_private_ingress_fails_closed_without_registered_node_address(monkeypatch):
    node = SimpleNamespace(name="customer-1", ip_address="203.0.113.10", wireguard_address=None, agent_port=9000)
    monkeypatch.setenv("REQUIRE_PRIVATE_NODE_INGRESS", "true")
    assert node_ingress_address(node) is None
    with pytest.raises(RuntimeError, match="WireGuard"):
        agent_base_url(node)


def test_private_ingress_uses_registered_wireguard_address(monkeypatch):
    node = SimpleNamespace(name="customer-1", ip_address="203.0.113.10", wireguard_address="10.40.0.12", agent_port=9000)
    monkeypatch.setenv("REQUIRE_PRIVATE_NODE_INGRESS", "true")
    assert node_ingress_address(node) == "10.40.0.12"
    assert agent_base_url(node) == "http://10.40.0.12:9000"
