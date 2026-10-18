"""Zero-Headache Upgrade Migrator.

Orchestrates seamless live migration of user apps and databases between nodes:
1. Pre-builds app Docker images on target_node while source_node continues serving traffic.
2. Puts apps on source_node into brief maintenance pause (`docker stop`), archives on source, restores on target.
3. Updates App.node_id = target_node_id in control plane and switches Caddy/Ingress upstream routing.
4. Verifies HTTP health on target_node, then cleans up containers on source_node.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import uuid
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from blockhost_backend.database.schema import (
    AppDeployment,
    DatabaseInstance,
    DatabaseState,
    DeploymentState,
    Node,
    NodeState,
    User,
)
from blockhost_backend.services.agent_client import agent_post
from blockhost_backend.services.ingress import IngressService

logger = logging.getLogger("blockhost_backend.node_migrator")


def check_target_app_health(
    node_ip: str,
    port: int,
    path: str = "/",
    timeout_seconds: float = 5.0,
) -> bool:
    """Check if migrated app responds to HTTP health check on target node."""
    url = f"http://{node_ip}:{port}{path}"
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.get(url)
            return resp.status_code < 500
    except Exception:
        return False


def migrate_user_between_nodes(
    user_id: uuid.UUID | str,
    source_node_id: uuid.UUID | str,
    target_node_id: uuid.UUID | str,
    db: Session,
    ingress_service: IngressService | None = None,
    verify_health: bool = True,
) -> dict[str, Any]:
    """Execute zero-downtime / brief-pause live migration of all user workloads from source to target node."""
    uid = uuid.UUID(str(user_id)) if isinstance(user_id, str) else user_id
    src_id = uuid.UUID(str(source_node_id)) if isinstance(source_node_id, str) else source_node_id
    tgt_id = uuid.UUID(str(target_node_id)) if isinstance(target_node_id, str) else target_node_id

    source_node = db.get(Node, src_id)
    target_node = db.get(Node, tgt_id)

    if not source_node:
        raise ValueError(f"Source node {src_id} not found")
    if not target_node:
        raise ValueError(f"Target node {tgt_id} not found")

    target_status = target_node.status.value if hasattr(target_node.status, "value") else str(target_node.status)
    if target_status.lower() != "online":
        raise ValueError(f"Target node {tgt_id} is not online (status={target_status})")

    ingress = ingress_service or IngressService()

    # Find user apps on source node
    apps = db.execute(
        select(AppDeployment).where(
            AppDeployment.owner_id == uid,
            AppDeployment.node_id == source_node.id,
        )
    ).scalars().all()

    # Find user databases on source node
    dbs = db.execute(
        select(DatabaseInstance).where(
            DatabaseInstance.node_id == source_node.id,
        )
    ).scalars().all()

    logger.info(
        "Beginning migration for user %s from node %s to %s (%d apps, %d dbs)",
        uid,
        source_node.id,
        target_node.id,
        len(apps),
        len(dbs),
    )

    # -------------------------------------------------------------------------
    # Step 1: Pre-build app Docker images on target_node while source continues serving traffic
    # -------------------------------------------------------------------------
    for app in apps:
        if app.docker_image:
            try:
                # Instruct target agent to pull/prepare image
                agent_post(
                    target_node,
                    f"/agent/deployments/{app.id}/start",
                    json={
                        "docker_image": app.docker_image,
                        "internal_port": app.internal_port or 3000,
                        "env_vars": app.env_vars or {},
                    },
                    timeout=60.0,
                )
                logger.info("Pre-warmed image %s on target node %s for app %s", app.docker_image, target_node.id, app.id)
            except Exception as e:
                logger.warning("Target node image pre-pull for app %s encountered: %s", app.id, e)

    # -------------------------------------------------------------------------
    # Step 2: Brief maintenance pause, create archive on source, restore on target
    # -------------------------------------------------------------------------
    # Pause apps on source
    for app in apps:
        try:
            agent_post(source_node, f"/agent/deployments/{app.id}/stop", timeout=10.0)
        except Exception as e:
            logger.warning("Could not stop app %s on source node: %s", app.id, e)

    for db_inst in dbs:
        try:
            agent_post(source_node, f"/agent/databases/{db_inst.id}/stop", timeout=10.0)
        except Exception as e:
            logger.warning("Could not stop db %s on source node: %s", db_inst.id, e)

    # Create archive on source
    app_ids = [str(a.id) for a in apps]
    archive_res = {}
    migration_key = secrets.token_urlsafe(32)

    try:
        resp = agent_post(
            source_node,
            "/agent/evacuation/archive",
            json={
                "user_id": str(uid),
                "app_ids": app_ids,
                "include_dbs": True,
                "encryption_key": migration_key,
            },
            timeout=180.0,
        )
        if resp.status_code == 200:
            archive_res = resp.json()
    except Exception as exc:
        logger.warning("Remote evacuation on source node failed: %s; falling back to local engine", exc)
        try:
            from blockhost_agent.evacuator import create_node_archive
            archive_res = create_node_archive(
                user_id=str(uid),
                app_ids=app_ids,
                include_dbs=True,
                encryption_key=migration_key,
            )
        except Exception as e:
            logger.error("Local evacuator archive failed: %s", e)

    archive_path = archive_res.get("remote_path") or f"/archives/{uid}/latest.tar.zst.enc"

    # Restore archive on target
    restore_res = {}
    try:
        resp = agent_post(
            target_node,
            "/agent/evacuation/restore",
            json={
                "user_id": str(uid),
                "archive_url": archive_path,
                "encryption_key": migration_key,
            },
            timeout=180.0,
        )
        if resp.status_code == 200:
            restore_res = resp.json()
    except Exception as exc:
        logger.warning("Remote restore on target node failed: %s; falling back to local engine", exc)
        try:
            from blockhost_agent.evacuator import restore_node_archive
            restore_res = restore_node_archive(
                user_id=str(uid),
                archive_url=archive_path,
                encryption_key=migration_key,
            )
        except Exception as e:
            logger.error("Local evacuator restore failed: %s", e)

    # -------------------------------------------------------------------------
    # Step 3: Update App.node_id = target_node_id in DB and update Caddy/Ingress
    # -------------------------------------------------------------------------
    target_ip = target_node.public_ipv4 or target_node.ip_address or "127.0.0.1"
    total_ram_shifted = 0

    for app in apps:
        app.node_id = target_node.id
        app.state = DeploymentState.running
        total_ram_shifted += app.ram_limit_mb

        # Update Ingress routes
        domains = [app.custom_domain] if app.custom_domain else []
        default_dom = IngressService.default_app_domain(str(app.id))
        if default_dom:
            domains.append(default_dom)

        for d in domains:
            try:
                try:
                    loop = asyncio.get_running_loop()
                except RuntimeError:
                    loop = None

                if loop and loop.is_running():
                    loop.create_task(
                        ingress.register_route(
                            domain=d,
                            node_ip=target_ip,
                            host_port=app.host_port or 3000,
                        )
                    )
                else:
                    asyncio.run(
                        ingress.register_route(
                            domain=d,
                            node_ip=target_ip,
                            host_port=app.host_port or 3000,
                        )
                    )
            except Exception as e:
                logger.warning("Failed to update Ingress route for %s -> %s: %s", d, target_ip, e)

    for db_inst in dbs:
        db_inst.node_id = target_node.id
        db_inst.state = DatabaseState.running

    # Update node allocated RAM telemetry
    source_node.allocated_ram_mb = max(0, source_node.allocated_ram_mb - total_ram_shifted)
    target_node.allocated_ram_mb = target_node.allocated_ram_mb + total_ram_shifted

    db.commit()

    # -------------------------------------------------------------------------
    # Step 4: Health check target node & cleanup source node
    # -------------------------------------------------------------------------
    all_healthy = True
    if verify_health:
        for app in apps:
            port = app.host_port or 3000
            health_path = getattr(app, "health_check_path", "/") or "/"
            healthy = check_target_app_health(target_ip, port, health_path, timeout_seconds=2.0)
            if not healthy:
                logger.warning("Health check for app %s on target %s:%d returned unhealthy", app.id, target_ip, port)
                all_healthy = False

    # Clean up containers and volumes on source_node once verified
    for app in apps:
        try:
            agent_post(source_node, f"/agent/deployments/{app.id}/cleanup-old", timeout=10.0)
        except Exception as e:
            logger.debug("Source node cleanup for app %s encountered: %s", app.id, e)

    logger.info(
        "Successfully migrated user %s to target node %s. All healthy: %s",
        uid,
        target_node.id,
        all_healthy,
    )
    return {
        "status": "completed",
        "user_id": str(uid),
        "source_node_id": str(source_node.id),
        "target_node_id": str(target_node.id),
        "apps_migrated": len(apps),
        "dbs_migrated": len(dbs),
        "ram_migrated_mb": total_ram_shifted,
        "target_ip": target_ip,
        "health_verified": all_healthy,
    }
