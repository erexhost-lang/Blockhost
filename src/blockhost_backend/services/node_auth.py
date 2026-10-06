"""Node agent token generation, verification, and per-node bearer issuance."""

from __future__ import annotations

import hashlib
import logging
import secrets

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.schema import Node

logger = logging.getLogger(__name__)

_legacy_warned_nodes: set[str] = set()


def hash_agent_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_agent_token() -> str:
    return secrets.token_urlsafe(32)


def agent_bearer(node: Node) -> str:
    """Bearer credential for the control plane calling THIS node's agent.

    Prefers the node's own Fernet-encrypted token (Node.agent_token_encrypted);
    nodes registered before that column exists fall back to the shared
    worker_agent_token with a one-time warning until they are rotated.
    """
    node_token = getattr(node, "agent_token_encrypted", None)
    if node_token:
        return node_token
    key = str(getattr(node, "id", "") or getattr(node, "name", "") or "unknown")
    if key not in _legacy_warned_nodes:
        _legacy_warned_nodes.add(key)
        logger.warning(
            "Node %s has no per-node agent token stored; using shared "
            "WORKER_AGENT_TOKEN. Rotate via POST /api/nodes/{id}/rotate-token.",
            key,
        )
    return get_settings().worker_agent_token


def verify_node_agent_token(*, node: Node, token: str) -> bool:
    if not token:
        return False
    if node.agent_token_hash:
        expected = node.agent_token_hash
        return secrets.compare_digest(hash_agent_token(token), expected)
    # Legacy/manual registration path: approved nodes without a per-node token
    # use the shared control-plane worker token.
    settings = get_settings()
    return bool(node.approved) and secrets.compare_digest(token, settings.worker_agent_token)
