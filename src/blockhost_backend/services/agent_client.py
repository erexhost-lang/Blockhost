"""Single helpers for control-plane -> node-agent HTTP calls.

Every outbound agent request goes through these so that:
  - the bearer is the node's OWN token (node_auth.agent_bearer), not the shared
    fleet token,
  - the URL scheme comes from AGENT_SCHEME (http by default; https when agents
    run TLS behind a CA),
  - TLS verification uses AGENT_TLS_CA when set (self-hosted private CA).

Node may be a Node ORM object, or ip/port supplied directly (call sites that
only hold the node's address, e.g. split-brain halt).
"""

from __future__ import annotations

from typing import Any

import httpx

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.services.node_auth import agent_bearer


def _node_address(node) -> str:
    require_private = __import__("os").getenv("REQUIRE_PRIVATE_NODE_INGRESS", "false").lower() in {"1", "true", "yes"}
    address = getattr(node, "wireguard_address", None)
    if require_private and not address:
        raise RuntimeError(f"Node {getattr(node, 'name', 'unknown')} has no registered WireGuard address")
    return address or node.ip_address


def agent_base_url(node=None, *, ip: str | None = None, port: int | None = None) -> str:
    settings = get_settings()
    scheme = (settings.agent_scheme or "http").strip().lower()
    host = ip if ip is not None else _node_address(node)
    p = port if port is not None else node.agent_port
    return f"{scheme}://{host}:{p}"


def agent_headers(node=None, *, ip: str | None = None, port: int | None = None) -> dict[str, str]:
    if ip is not None:
        # Address-only call sites: no Node row to resolve a per-node token from.
        token = get_settings().worker_agent_token
    else:
        token = agent_bearer(node)
    return {"Authorization": f"Bearer {token}"}


def agent_verify_kwargs() -> dict[str, Any]:
    """httpx `verify=` argument for agent calls (private CA when https)."""
    settings = get_settings()
    if (settings.agent_scheme or "http").strip().lower() == "https" and settings.agent_tls_ca:
        return {"verify": settings.agent_tls_ca}
    return {}


def agent_get(node, path: str, *, timeout: float = 10.0, **kwargs: Any) -> httpx.Response:
    return httpx.get(
        f"{agent_base_url(node)}{path}",
        headers=agent_headers(node),
        timeout=timeout,
        trust_env=False,
        **agent_verify_kwargs(),
        **kwargs,
    )


def agent_post(node, path: str, *, timeout: float = 10.0, **kwargs: Any) -> httpx.Response:
    return httpx.post(
        f"{agent_base_url(node)}{path}",
        headers=agent_headers(node),
        timeout=timeout,
        trust_env=False,
        **agent_verify_kwargs(),
        **kwargs,
    )


def agent_ws_url(node, path: str) -> str:
    """Scheme-aware websocket base for agent WS endpoints."""
    settings = get_settings()
    scheme = "wss" if (settings.agent_scheme or "http").strip().lower() == "https" else "ws"
    return f"{scheme}://{_node_address(node)}:{node.agent_port}{path}"


def dispatch_task(task_name: str, *args, **kwargs):
    """Fire-and-forget Celery dispatch by task name (import-cycle safe).

    Replaces FastAPI BackgroundTasks so a replica restart cannot drop lifecycle
    work (provision, suspend, emails). Routing/queues live in celery_app.conf.
    """
    try:
        from blockhost_backend.worker.celery_app import celery_app

        return celery_app.send_task(task_name, args=list(args), kwargs=kwargs)
    except Exception:
        # Broker down: log loudly; failed_jobs reconciliation will catch gaps.
        import logging

        logging.getLogger(__name__).exception("Could not dispatch task %s", task_name)
        return None
